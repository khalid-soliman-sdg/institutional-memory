"""Turn one conversation (a chat message, pasted notes or an email) into proposed memory changes.

One Messages API call with a JSON schema. Nothing is written here: the UI shows the
proposal, and memory.Memory.apply() writes it after the user clicks Save.
"""

from __future__ import annotations

import json
import time

from . import config
from .memory import FACT_FILES, Change

SYSTEM = """\
You maintain the shared memory of a consulting team working for one client. Team members
tell you what they learn (chat messages, meeting notes, emails). You propose changes to the
memory; a human approves them.

Memory files:
- overview.md: engagement, scope, milestones, budget, KPI definitions, governance (steering)
- people.md: client and team contacts, their roles and how they like to work
- decisions.md: decisions (platform, tooling, scope, commercial)
- open-items.md: actions with owner and due date
- risks.md: risks with owner and status

Rules:
1. Propose one change per fact. Write each fact as one short, self-contained English sentence
   with absolute dates (YYYY-MM-DD or "16 February 2027"). Give it a short topic (1-3 words).
2. If the fact changes an ACTIVE memory line on the same subject, use kind "updated" and set
   replaces_id to that line's id. Never add a second active line on a subject that already has one.
3. If an action is done or a risk is resolved, use kind "closed" with replaces_id; new_text says
   how it was resolved. Closed lines leave the active memory, so if the resolution is itself a
   lasting fact (a result, a new status, a number), also add or update that fact separately.
4. If the message contradicts an active line but the source is weak (hearsay, rumour,
   "I heard", unnamed source, not confirmed), use kind "conflict" with replaces_id = the line it
   contradicts and a reason. Do not update memory from weak sources.
5. If the author corrects themselves inside the message, keep only the corrected value.
6. Never propose: health, family or other personal information about anyone; small talk;
   one-off help unrelated to the client (e.g. coding questions). List what you left out in
   not_kept as a category only (e.g. "personal health detail"), never the detail itself.
7. If the message is only a question or has nothing new, return no changes.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "is_question": {"type": "boolean", "description": "The user is asking something the team memory should answer."},
        "ack": {"type": "string", "description": "One short sentence to the user about what you would remember, or empty."},
        "changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["added", "updated", "closed", "conflict"]},
                    "file": {"type": "string", "enum": FACT_FILES},
                    "topic": {"type": "string"},
                    "new_text": {"type": "string"},
                    "replaces_id": {"type": ["string", "null"]},
                    "old_text": {"type": ["string", "null"], "description": "Text of the replaced line, if any."},
                    "reason": {"type": ["string", "null"], "description": "For conflicts: why it is not trusted."},
                },
                "required": ["kind", "file", "topic", "new_text", "replaces_id", "old_text", "reason"],
                "additionalProperties": False,
            },
        },
        "not_kept": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["is_question", "ack", "changes", "not_kept"],
    "additionalProperties": False,
}


def propose(memory_context: str, *, text: str, author: str, role: str, date: str, channel: str) -> dict:
    """Return {is_question, ack, changes: [Change...], not_kept, usage}."""
    c = config.client()
    out_cfg = {"format": {"type": "json_schema", "schema": SCHEMA}}
    if "haiku" not in config.EXTRACT_MODEL and config.EXTRACT_EFFORT:
        out_cfg["effort"] = config.EXTRACT_EFFORT
    t0 = time.perf_counter()
    resp = c.messages.create(
        model=config.EXTRACT_MODEL,
        max_tokens=4000,
        system=[{"type": "text", "text": SYSTEM},
                {"type": "text", "text": f"Client: {config.CLIENT_NAME}\n\nCurrent ACTIVE memory:\n\n{memory_context}",
                 "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content":
                   f"From: {author} ({role}), {date}, via {channel}\n\n{text}"}],
        output_config=out_cfg,
    )
    elapsed = time.perf_counter() - t0
    data = json.loads(next(b.text for b in resp.content if b.type == "text"))
    data["changes"] = [Change(**ch) for ch in data["changes"]]
    u = resp.usage
    data["usage"] = {
        "model": config.EXTRACT_MODEL, "seconds": round(elapsed, 2),
        "input": u.input_tokens, "output": u.output_tokens,
        "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
        "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
    }
    return data
