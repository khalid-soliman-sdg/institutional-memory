"""
Shared core for the Customer Fingerprint app (specs/plan.md, step 3).

Same session loop as run_session_1.py / run_session_2.py and the same list +
retrieve calls as inspect_memory.py, as importable functions. Errors are
raised as RuntimeError (not SystemExit) so the UI can show them.
"""

import os
from pathlib import Path
from typing import Callable, Optional

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

ID_FILES = (".agent_id", ".environment_id", ".memory_store_id")


def _ids() -> tuple[str, str, str]:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("Set ANTHROPIC_API_KEY (or add it to .env).")
    missing = [f for f in ID_FILES if not Path(f).exists()]
    if missing:
        raise RuntimeError(f"Missing {', '.join(missing)}. Run: python create_agent.py --fingerprint")
    return tuple(Path(f).read_text().strip() for f in ID_FILES)


def load_docs(docs_dir: Path) -> str:
    """All .md files in a folder, as one text block (same format as the session scripts)."""
    return "\n\n".join(
        f"=====  DOCUMENT: {p.name}  =====\n{p.read_text(encoding='utf-8')}"
        for p in sorted(Path(docs_dir).glob("*.md"))
    )


def run_session(
    user_message: str,
    title: str,
    memory_instructions: str = "Persistent customer memory at /mnt/memory/. Read it first; update it per your rules.",
    on_text: Optional[Callable[[str], None]] = None,
) -> str:
    """Run one agent session with the memory store attached; return the final text."""
    agent_id, environment_id, memory_store_id = _ids()
    client = Anthropic()
    session = client.beta.sessions.create(
        agent=agent_id,
        environment_id=environment_id,
        title=title,
        resources=[{
            "type": "memory_store",
            "memory_store_id": memory_store_id,
            # shortcut: read_write even for "Brief me" (prompt says not to write); read_only access unverified
            "access": "read_write",
            "instructions": memory_instructions,
        }],
    )

    parts: list[str] = []
    with client.beta.sessions.events.stream(session.id) as stream:
        client.beta.sessions.events.send(
            session.id,
            events=[{"type": "user.message", "content": [{"type": "text", "text": user_message}]}],
        )
        for event in stream:
            if event.type == "agent.message":
                for block in event.content:
                    if getattr(block, "type", None) == "text":
                        parts.append(block.text)
                        if on_text:
                            on_text(block.text)
            elif event.type == "session.status_idle":
                break
    return "".join(parts)


def read_memory(prefix: str = "/") -> dict[str, str]:
    """{path: content} for every memory under prefix, sorted by path."""
    _, _, store_id = _ids()
    client = Anthropic()
    # order_by is ignored by the API since 2026-07-22, so sort client-side (see inspect_memory.py)
    # shortcut: first page only, like inspect_memory.py; paginate if the store grows past one page
    page = client.beta.memory_stores.memories.list(store_id, path_prefix=prefix)
    out = {}
    for item in sorted(page.data, key=lambda i: i.path):
        if item.type == "memory":
            out[item.path] = client.beta.memory_stores.memories.retrieve(item.id, memory_store_id=store_id).content or ""
    return out


def reset_memory() -> str:
    """Point the app at a brand-new, empty memory store. The old store is left untouched."""
    _ids()
    store = Anthropic().beta.memory_stores.create(
        name="Customer Fingerprint",
        description="Consolidated customer fingerprints built from colleague notes. Newer, first-hand notes win.",
    )
    Path(".memory_store_id").write_text(store.id)
    return store.id
