# Build plan: Customer Fingerprint

Spec: [spec-ui.txt](spec-ui.txt). Goal: a click-through demo in about 2 hours, reusing what the repo already has.

## What we reuse

- `create_agent.py`: agent, environment and memory store setup. Only the system prompt changes.
- `run_session_1.py` / `run_session_2.py`: the session loop. These two files are about 95% identical, so we pull the shared part into one function.
- `inspect_memory.py`: the list and retrieve calls become `read_memory()`.

## Steps

### 1. Data (30 min, anyone can do this, no code)
- `synthetic-data/customer/round1/`: 4 notes, one per colleague (Ana, Luis, Sara, Jon). Mix of observation, opportunity and project. Each note has a header with author, date and type.
- `synthetic-data/customer/round2/`: 2 notes:
  - one says the CIO, not the CFO, owns the budget (contradicts Jon's note)
  - one repeats the lock-in concern (should be merged, not duplicated)
- Customer: fictional, e.g. "Harbor Logistics".

### 2. Agent prompt (15 min)
- Add `FINGERPRINT_PROMPT` to `create_agent.py` with the spec rules:
  - 5 files under `/mnt/memory/customers/<id>/`: who-decides, priorities, opportunities, projects, watch-outs
  - every line ends with `(source, date, xN)`
  - when a note conflicts, the newer first-hand one wins and the change is logged to `changelog.md` as `UPDATED|ADDED|REMOVED · file · old → new · why`
  - duplicates get merged by raising xN
  - never invent anything; say "nobody has shared this yet" instead
- Re-run `create_agent.py` to get a fresh agent and store.

### 3. Shared core: `agent_core.py` (30 min)
- `run_session(docs_text, question, title, on_text=None) -> str`: the loop lifted from `run_session_1.py`, with streaming text passed to a callback.
- `read_memory(prefix) -> {path: content}`: lifted from `inspect_memory.py`.
- `reset_memory()`: creates a new memory store and overwrites `.memory_store_id` (simpler than deleting files one by one).
- Leave the old scripts alone so the original demo still works.

### 4. Snapshots: `snapshot.py` (15 min)
- `save(n)` writes `outputs/snapshots/s<n>.json` from `read_memory()`.
- `diff(a, b)` returns added / updated / removed, using `difflib` for the old → new text.
- Includes a small assert-based self-test.

### 5. UI: `app.py` in Streamlit (60 min), laid out like mockup B
- **Header:** customer, account lead, number of contributions, and a disabled customer switcher.
- **Left:**
  - type chips and a text box. "Add to memory" calls `run_session` with that one note, then saves a snapshot.
  - buttons for "Load round1" and "Load round2".
  - a contribution feed.
- **Middle:** the 5 fingerprint sections rendered from memory, plus a contradiction card built from `UPDATED` lines in `changelog.md`.
- **Right:** a timeline row per snapshot (+a ~u −r), a slider that picks the snapshot, and the diff for it.
- **Top:** "Brief me before a call" runs `run_session` with the 5-line brief question and shows the cited answer.
- **Errors:** a missing key, a missing ID or a failed API call shows `st.error`, not a traceback.
- **Dependencies:** add `streamlit` to `requirements.txt`.

### 6. Rehearse (15 min)
- Reset → round1 → paste the round2 conflict note → check the timeline → Brief me.
- Run it twice. If a session takes more than about 60 s, pre-run round1 before the demo and start from snapshot s1.

## Split for 3 people
- **A:** steps 1 and 2 (data and prompt)
- **B:** steps 3 and 4 (core and snapshots)
- **C:** step 5 (UI, mocking `read_memory` with a JSON file until B is done)

## Risks
- Session speed: each click is a full agent session, roughly 30–90 s. Show a spinner, and pre-run if needed.
- The agent not following the line format: keep the format strict in the prompt and render unknown lines as-is.
- Read-only access for "Brief me" isn't verified. If it fails, use `read_write` and tell the prompt not to write.
