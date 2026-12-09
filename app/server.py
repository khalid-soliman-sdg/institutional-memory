"""Team memory web app.

    .venv/Scripts/python -m uvicorn app.server:app --reload --port 8000
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from . import agent, config, extract
from .memory import Change, Memory, left_out, record_left_out

app = FastAPI(title="Team memory")
CONV_DIR = config.RUNTIME_DIR / "conversations"


def store_id() -> str:
    ids = config.load_ids()
    if "memory_store_id" not in ids:
        raise HTTPException(503, "Run `python -m app.agent setup` first.")
    return ids["memory_store_id"]


def member(name: str) -> dict:
    for m in config.team()["team"]:
        if m["name"] == name:
            return m
    raise HTTPException(404, f"Unknown team member {name}")


def load_conversation(conv_id: str) -> dict | None:
    for path in [*config.SEED_DIR.glob(f"round*/{conv_id}.json"), CONV_DIR / f"{conv_id}.json"]:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return None


@app.get("/")
def index():
    return FileResponse(config.ROOT / "ui" / "app.html")


@app.get("/api/state")
def state():
    t = config.team()
    return {"client": t["client_name"], "today": config.today(), "team": t["team"],
            "memory": Memory(store_id()).load().as_dict(), "left_out": left_out()}


class ProposeIn(BaseModel):
    author: str
    text: str
    channel: str = "chat"   # chat | meeting-notes | email


@app.post("/api/propose")
def propose(body: ProposeIn):
    who = member(body.author)
    conv_id = "chat-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    date = config.today()
    mem = Memory(store_id()).load()
    # Private until Save: nothing about this message is stored here.
    result = extract.propose(mem.context_text(), text=body.text, author=who["name"], role=who["role"],
                             date=date, channel=body.channel)
    # Show the text of the line each change replaces, from memory rather than from the model.
    changes = []
    for ch in result["changes"]:
        found = mem.find(ch.replaces_id) if ch.replaces_id else None
        d = ch.__dict__.copy()
        d["old_text"] = found[1].text if found else None
        if ch.kind in ("updated", "closed") and not found:
            d["kind"], d["replaces_id"] = "added", None
        changes.append(d)
    return {"conv": conv_id, "date": date, "author": who["name"], "is_question": result["is_question"],
            "ack": result["ack"], "changes": changes, "not_kept": result["not_kept"], "usage": result["usage"]}


class SaveIn(BaseModel):
    conv: str
    author: str
    date: str
    changes: list[dict]
    text: str                 # the message the changes came from: kept as their source
    channel: str = "chat"
    not_kept: list[str] = []


@app.post("/api/save")
def save(body: SaveIn):
    """Only a saved message becomes shared: its changes, its text as their source, and what was left out."""
    who = member(body.author)
    mem = Memory(store_id()).load()
    keys = Change.__dataclass_fields__.keys()
    written = mem.apply([Change(**{k: v for k, v in ch.items() if k in keys}) for ch in body.changes],
                        date=body.date, conv=body.conv, author=who["name"])
    mem.save()
    CONV_DIR.mkdir(parents=True, exist_ok=True)
    (CONV_DIR / f"{body.conv}.json").write_text(json.dumps({
        "conversation_id": body.conv, "client_id": config.CLIENT_ID,
        "author": {"name": who["name"], "role": who["role"]}, "date": body.date, "channel": body.channel,
        "title": body.text[:60], "messages": [{"speaker": "user", "text": body.text}],
    }, indent=2), encoding="utf-8")
    record_left_out(body.conv, who["name"], body.date, body.not_kept)
    return {"written": written}


class ResolveIn(BaseModel):
    id: str
    accept: bool
    by: str


@app.post("/api/resolve")
def resolve(body: ResolveIn):
    mem = Memory(store_id()).load()
    mem.resolve_conflict(body.id, accept=body.accept, by=member(body.by)["name"], date=config.today())
    mem.save()
    return {"ok": True}


@app.get("/api/ask")
def ask(q: str, viewer: str):
    who = member(viewer)

    def events():
        try:
            for ev in agent.ask(q, who):
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as e:  # surface the reason in the chat instead of a dead stream
            yield f"data: {json.dumps({'type': 'error', 'text': f'{type(e).__name__}: {e}'})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


@app.get("/api/conversation/{conv_id}")
def conversation(conv_id: str):
    conv = load_conversation(conv_id)
    if not conv:
        raise HTTPException(404, "Unknown conversation")
    return conv
