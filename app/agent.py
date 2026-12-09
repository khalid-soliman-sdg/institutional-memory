"""The answering agent: a Managed Agent that reads the client's memory store (read-only).

    python -m app.agent setup    # create the agent; reuse the repo's environment and store if present
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterator

from . import config

SYSTEM = f"""\
You answer a consulting team's questions about their client, {config.CLIENT_NAME}, from the
team's shared memory. The memory store is mounted under /mnt/memory/. This client's files are
in the clients/{config.CLIENT_ID}/ folder inside it.

Before answering, read the files you need (overview.md, people.md, decisions.md,
open-items.md, risks.md, conflicts.md, changelog.md). Only the "Active" / "Open" sections are
current; "Superseded", "Closed" and "Resolved" are history.

Each memory line ends with "src: <conversation> (<author>)". When you state a fact, cite who
said it and when, in parentheses, e.g. (Karim, 18 Nov).

Rules:
- Lead with what changed recently when the question is about preparing or catching up.
- Anything in conflicts.md under "Open" is unverified: mention it as such, never as the plan.
- Never mention health or other personal information about anyone.
- Be concise: short paragraphs or a short list. No headings.
- You cannot change memory. If the user tells you something new, say the team memory panel
  will propose it for saving.
"""


def setup() -> dict:
    c = config.client()
    ids = config.load_ids()
    root = config.ROOT

    if "environment_id" not in ids:
        existing = root / ".environment_id"
        ids["environment_id"] = existing.read_text().strip() if existing.exists() else c.beta.environments.create(
            name="team-memory-env", config={"type": "cloud", "networking": {"type": "unrestricted"}}).id
    if "memory_store_id" not in ids:
        existing = root / ".memory_store_id"
        ids["memory_store_id"] = existing.read_text().strip() if existing.exists() else c.beta.memory_stores.create(
            name="Institutional Memory",
            description=("Shared memory of a consulting team. clients/<client>/ holds one folder per client with "
                         "overview, people, decisions, open items, risks, conflicts and a changelog."),
        ).id
    agent = c.beta.agents.create(
        name=f"Team Memory - {config.CLIENT_NAME}",
        model=config.AGENT_MODEL,
        system=SYSTEM,
        tools=[{"type": "agent_toolset_20260401"}],
        metadata={"hackathon": "partner-basecamp-2026", "track": "memory-agent", "role": "answerer"},
    )
    ids["agent_id"] = agent.id
    config.save_ids(ids)
    return ids


def ask(question: str, viewer: dict) -> Iterator[dict]:
    """Run one read-only session and yield UI events: {'type': 'read'|'text'|'done', ...}."""
    c = config.client()
    ids = config.load_ids()
    if "agent_id" not in ids:
        raise RuntimeError("Run `python -m app.agent setup` first.")
    session = c.beta.sessions.create(
        agent=ids["agent_id"],
        environment_id=ids["environment_id"],
        title=f"Ask: {question[:60]}",
        resources=[{
            "type": "memory_store",
            "memory_store_id": ids["memory_store_id"],
            "access": "read_only",
            "instructions": f"Team memory. {config.CLIENT_NAME} is in clients/{config.CLIENT_ID}/.",
        }],
    )
    prompt = (f"I'm {viewer['name']} ({viewer['role']}). Today is {config.today()}. "
              f"My last visit was {viewer.get('last_seen', 'unknown')}.\n\n{question}")
    with c.beta.sessions.events.stream(session.id) as stream:
        c.beta.sessions.events.send(session.id, events=[
            {"type": "user.message", "content": [{"type": "text", "text": prompt}]}])
        for event in stream:
            if event.type == "agent.message":
                for block in event.content:
                    if getattr(block, "type", None) == "text":
                        yield {"type": "text", "text": block.text}
            elif event.type == "agent.tool_use":
                inp = getattr(event, "input", {}) or {}
                target = str(inp.get("path") or inp.get("file_path") or inp.get("pattern") or inp.get("command") or "")
                if "/mnt/memory" in target or config.CLIENT_ID in target:
                    yield {"type": "read", "name": getattr(event, "name", "?"), "target": Path(target.split()[-1]).name or target}
            elif event.type == "session.status_idle":
                break
    yield {"type": "done", "session_id": session.id}


if __name__ == "__main__":
    if sys.argv[1:] == ["setup"]:
        print(setup())
    else:
        print(__doc__)
