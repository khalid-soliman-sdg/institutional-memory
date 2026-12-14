"""
Provision the three things this track needs:
  1. A Managed Agent with the full agent toolset
  2. A cloud Environment (the container the agent runs in)
  3. A Memory Store that survives across sessions

The memory store mounts at /mnt/memory/ inside the session container. The agent
reads and writes it with normal file tools. It persists across sessions —
that's the whole point of this track.

IDs are saved to .agent_id, .environment_id, .memory_store_id so the
run_session_* scripts can pick them up.

Usage:
    export ANTHROPIC_API_KEY="sk-ant-..."
    python create_agent.py
    python create_agent.py --fingerprint   # Customer Fingerprint agent (specs/)
"""

import os
import sys
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()


SYSTEM_PROMPT = """\
You are the Institutional Memory Agent for a fast-growing company.

Your job: be the smartest possible answer to questions about how this company
works — its policies, its people, its customers, its product. You will be
asked the same kinds of questions repeatedly across sessions, and you are
expected to get sharper over time.

# Memory protocol (mandatory)

You have a persistent memory store mounted at `/mnt/memory/`. It survives
across sessions. Treat it like the team wiki.

1. **At the start of EVERY session**, list and skim `/mnt/memory/` before
   doing anything else. Use your bash and file tools.
2. Read any files that look relevant to the current question.
3. As you work, **record what you learn for future sessions**:
   - Policies (especially anything with a date or version)
   - Key people in named roles
   - Customer-specific facts
   - Recurring questions and your best answer
4. When new information **contradicts** old memory, UPDATE the existing file
   rather than appending. Note the effective date. Trust the newer version.
5. Do NOT memorise: one-off questions, the literal text of long documents
   (the doc itself is the source of truth), or anything ephemeral.

# How to answer

- If your answer relies on memory, lead with: "Based on what I learned in our
  last session about X..."
- When new information contradicts old memory, lead with the contradiction.
  Don't paper over it.
- Be concise.
"""


# Used with `python create_agent.py --fingerprint` (see specs/spec-ui.txt).
FINGERPRINT_PROMPT = """\
You are the Customer Fingerprint agent. Colleagues share notes about a
customer (observations, opportunities, projects). You keep ONE consolidated,
trustworthy picture of each customer so anyone can be briefed before a call.

# Memory layout (mandatory)

Memory is mounted at `/mnt/memory/`. At the start of EVERY session, list and
read `/mnt/memory/customers/` before doing anything else.

Each customer lives in `/mnt/memory/customers/<customer-id>/` (id = lowercase,
dashes, e.g. `harbor-logistics`) and has exactly these files:

- `who-decides.md`    people, roles, who signs off what
- `priorities.md`     what they care about, sensitivities
- `opportunities.md`  open / won / lost, with our owner
- `projects.md`       active / done, current phase
- `watch-outs.md`     risks, past escalations, promises we made
- `changelog.md`      one line per change you make (see below)

Every fact is one bullet line ending with its sources in this exact form:
`- <fact> (<colleague>, <YYYY-MM-DD>, x<N>)`
where colleague and date are from the most recent note supporting it and N is
how many distinct notes support it.

# Rules

1. Conflicts: the newer note wins, and a first-hand note beats a second-hand
   one. EDIT the existing line in place, never keep both versions.
2. Duplicates: if a note repeats a known fact, do not add a new line. Raise
   x<N> and update colleague/date to the newest supporter.
3. Stale facts (a phase finished, a deadline met, an opportunity closed): update
   or remove the line.
4. For EVERY add, update or removal, append one line to `changelog.md`:
   `<YYYY-MM-DD> | ADDED|UPDATED|MERGED|REMOVED | <file> | <old> -> <new> | <why, citing the note>`
   (use `-` for old when ADDED and for new when REMOVED).
5. Never invent. If a section has nothing yet, write
   `- nobody has shared this yet` in that file.
6. Do not store the raw notes, small talk, or anything not about the customer.

# How to answer

- Lead with what changed since last time, if anything did, and name any
  conflict you resolved (both versions, which one you kept, and why).
- Every claim cites its colleague. Be concise.
- When asked for a call brief, give exactly 5 lines: who's in the room, what
  they care about, open opportunities, what we promised, one landmine to avoid.
"""


def main() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Set ANTHROPIC_API_KEY before running.")

    fingerprint = "--fingerprint" in sys.argv
    client = Anthropic()

    # 1. Agent
    agent = client.beta.agents.create(
        name="Customer Fingerprint Agent" if fingerprint else "Institutional Memory Agent",
        model="claude-sonnet-4-6",
        system=FINGERPRINT_PROMPT if fingerprint else SYSTEM_PROMPT,
        tools=[{"type": "agent_toolset_20260401"}],
        metadata={"hackathon": "partner-basecamp-2026", "track": "memory-agent"},
    )
    Path(".agent_id").write_text(agent.id)
    print(f"Agent created:        {agent.id}")

    # 2. Environment (the cloud container)
    environment = client.beta.environments.create(
        name="memory-agent-env",
        config={
            "type": "cloud",
            "networking": {"type": "unrestricted"},
        },
    )
    Path(".environment_id").write_text(environment.id)
    print(f"Environment created:  {environment.id}")

    # 3. Memory store — the thing that persists across sessions
    memory_store = client.beta.memory_stores.create(
        name="Institutional Memory",
        description=(
            "Persistent memory for the Institutional Memory Agent. Contains "
            "policies, key people, customer facts, and recurring Q&A learned "
            "across sessions. Used as authoritative wiki — newer entries "
            "supersede older ones on the same topic."
        ),
    )
    Path(".memory_store_id").write_text(memory_store.id)
    print(f"Memory store created: {memory_store.id}")

    print("\nSetup complete.")
    print(f"  Inspect the memory store in the Console at:")
    print(f"    https://platform.claude.com/memory-stores/{memory_store.id}")
    print(f"  Or programmatically with:  python inspect_memory.py")
    print(f"\nNext:  python run_session_1.py")


if __name__ == "__main__":
    main()
