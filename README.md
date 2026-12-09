# Option 2 — Institutional Memory Agent

**Concept landed:** Memory & context engineering
**Tech:** [Claude Managed Agents](https://platform.claude.com/docs/en/managed-agents/overview) + the [Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)
**Time:** 60 minutes
**Output:** An agent that visibly gets sharper across multiple sessions on the same domain.

## The pitch

Memory is the concept enterprise clients ask about most and understand least. Most people think it means "a vector database for documents." It doesn't — it means **the agent decides what to remember, what to forget, and what to update when it learns something new.**

You'll build an agent that runs two sessions on the same domain. Between the two sessions, the agent's memory persists. New information in session 2 contradicts session 1. The agent should reconcile, update, and answer better than it did the first time.

That's the demo: same question, two sessions, visibly sharper answer.

## Setup (5 min)

You need a workspace API key on the Console (your hackathon team workspace).

From the repo root:

```bash
uv venv --python 3.12            # or: python -m venv .venv
uv pip install -r requirements.txt   # or: .venv/bin/pip install -r requirements.txt
cp .env.example .env             # then put your key in .env
```

Run the scripts with the venv's Python: `.venv/bin/python create_agent.py` (Windows: `.venv\Scripts\python create_agent.py`), or activate the venv first.

The scripts load `ANTHROPIC_API_KEY` from `.env`. Git ignores that file, so your key never gets committed. Setting `ANTHROPIC_API_KEY` in your shell instead also works.

That's it. No infrastructure to spin up. Managed Agents handles the runtime.

## Pick a scenario card

Four cards in [`scenario-cards.md`](./scenario-cards.md). Each is a persona that benefits from memory across sessions. Pick one.

## Core build (25 min)

1. **Create the agent.** Run `python create_agent.py`. This creates a Managed Agent with the Memory tool enabled, a system prompt tuned to your scenario, and saves the agent ID to `.agent_id`.

2. **Run session 1.** Run `python run_session_1.py`. This:
   - Uploads the docs from `synthetic-data/round1/` via the Files API
   - Starts a session that asks the agent to read them and answer a baseline question
   - Captures the answer in `outputs/session1.txt`

3. **Run session 2.** Run `python run_session_2.py`. This:
   - Uploads `synthetic-data/round2/` (which contradicts or updates round 1)
   - Starts a *new* session against the *same* agent
   - Asks the same question
   - Captures the answer in `outputs/session2.txt`

4. **Compare.** Open both outputs. The session 2 answer should:
   - Acknowledge the conflict
   - Reflect the newer information
   - Reference what it learned in session 1 via its memory store

By minute 30 you have two sessions to compare and a clear "the agent learned something" moment.

## Stretch goals (20 min — pick at least one)

See [`stretch-goals.md`](./stretch-goals.md).

**Tier 1 — Make memory deliberate:**
- Add explicit memory instructions to the system prompt. Tell the agent what kinds of things to remember and what to ignore.
- Add a sub-agent that curates the memory store (the "memory curator" pattern).

**Tier 2 — Make memory resilient:**
- Adversarial test: feed it deliberately wrong information in session 2 and see if it spots the contradiction.
- Add a third session where you ask: "What have you learned?" and see what the agent says.

**Tier 3 — Make memory production-shaped:**
- Tie memory to a customer ID via metadata so the agent has per-tenant memory.
- Use Files API to attach growing document sets across multiple sessions and watch context grow.

## Two-minute demo

Side-by-side terminal windows:
- Left: session 1 answer
- Right: session 2 answer (same question, after memory + new context)

Read both out loud. Let the room see the agent's answer sharpen. Then open the memory store on the third terminal — show what the agent chose to remember.

## Customer Fingerprint app (Streamlit UI)

A one-page UI where colleagues share notes about a customer and the agent keeps a shared "fingerprint" in memory. Spec and plan: [`specs/`](./specs/).

Keep the venv **outside** any Google Drive / OneDrive synced folder, or installs crawl:

```powershell
uv venv $HOME\.venvs\institutional-memory
uv pip install -r requirements.txt --python $HOME\.venvs\institutional-memory\Scripts\python.exe
$py = "$HOME\.venvs\institutional-memory\Scripts\python.exe"
& $py create_agent.py --fingerprint     # once per team; writes .agent_id / .environment_id / .memory_store_id
& $py -m streamlit run app.py           # opens http://localhost:8501
```

### Demo script (2 min)

Each click is a full agent session and uses API credit. Tested timings: round1 about 80 s, round2 about 60 s, brief about 20 s.

**Before the audience arrives:** click **Reset memory**, then **Load round1**, and wait for it to finish.

1. **"Four colleagues each know part of Harbor Logistics."** Point at the fingerprint: who decides, priorities, opportunities, projects, watch-outs. Every line names who said it.
2. **"Two new notes arrive, and one contradicts an old one."** Click **Load round2** and talk while it runs: "Jon told us the CFO signs budgets. Ana just heard from the CIO directly that she owns it now."
3. **"The agent resolved it, and says why."** Read the green summary: newer, first-hand note wins, and lock-in is merged (x2), not duplicated.
4. **"It keeps history."** Point at the timeline: S1 → S2, old line struck through, new line in green.
5. **"Ten minutes before my call…"** Click **Brief me before a call** and read the 5 cited lines aloud.

Optional live test: in **Your note**, type a contradiction (e.g. "Tomás left; the new contact is Maria") and click **Add to memory**.

The "Conflicting notes resolved" card shows only the last 3 changelog updates, so it can miss the CFO → CIO switch. Point at the green summary and the timeline instead.

## What's in this folder

```
02-institutional-memory-agent/
├── README.md                      (you are here)
├── scenario-cards.md
├── stretch-goals.md
├── requirements.txt
├── create_agent.py                (creates the Managed Agent with Memory tool)
├── run_session_1.py               (session 1 — uses round1 docs)
├── run_session_2.py               (session 2 — adds round2 docs, asks same question)
├── stretch_memory_curator.py      (stretch: curator sub-agent)
├── app.py                         (Customer Fingerprint Streamlit UI)
├── agent_core.py                  (session loop + memory read/reset used by app.py)
├── snapshot.py                    (memory snapshots and diffs for the timeline)
├── specs/                         (Customer Fingerprint spec and build plan)
└── synthetic-data/
    ├── round1/                    (initial context — onboarding handbook, policies, customer cases)
    ├── round2/                    (updates and contradictions)
    └── customer/                  (colleague notes for the fingerprint app, round1/round2)
```
