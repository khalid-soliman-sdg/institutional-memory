# Team memory app

A web app over one shared memory store. A consulting team works for one client, and every
member can do two things:

- **Tell it what they learned.** This can be a chat message, pasted meeting notes or an email. The
  app proposes memory changes as a "Memory update" card, and nothing is written until someone
  clicks **Save**. A contradiction from an unconfirmed source is not saved as a change. It goes
  to **Needs review**.
- **Ask it anything about the client.** A Managed Agent reads the memory store (read-only) and
  answers with sources.

The home screen shows each person what changed since their last visit.

## How it works

| Piece | What | Where |
|---|---|---|
| Memory | Markdown files in a Managed Agents memory store, under `/clients/<client>/`, in the format of `synthetic-data/northwind/README.md` | `memory.py` |
| Proposing changes | One Messages API call with a JSON schema. It only *proposes* changes | `extract.py` |
| Applying changes | Deterministic code: ids, superseding, closing, conflicts and the changelog. The model never edits files | `memory.py` |
| Answering | A Managed Agent session with the store attached `read_only` | `agent.py` |
| Web | FastAPI and one HTML page | `server.py`, `ui/app.html` |
| Seed and eval | Replays the 13 seed conversations and scores memory against `gold.json` after each round | `seed.py` |

## Run it

1. Put the team workspace key in `.env` (copy `.env.example`). If your shell sets
   `ANTHROPIC_BASE_URL` to another gateway, also put `ANTHROPIC_BASE_URL=https://api.anthropic.com`
   in `.env`. The app's `.env` takes precedence over the shell.
2. Install and set up. The setup reuses `.environment_id` and `.memory_store_id` from
   `create_agent.py` if they exist, so the app and the session scripts share one store.
   ```
   .venv\Scripts\python -m pip install -r requirements.txt
   .venv\Scripts\python -m app.agent setup
   ```
3. Build the memory from the seed conversations. This scores it against the gold file and prints the cost per conversation:
   ```
   .venv\Scripts\python -m app.seed --reset
   ```
4. Start the app and open http://localhost:8000:
   ```
   .venv\Scripts\python -m uvicorn app.server:app --port 8000
   ```

## Settings (`.env`)

| Variable | Default | Use |
|---|---|---|
| `IM_EXTRACT_MODEL` | `claude-sonnet-5-5` | Model that proposes memory changes. This is the main lever for cost and latency |
| `IM_EXTRACT_EFFORT` | `low` | Effort for that model (ignored for Haiku) |
| `IM_AGENT_MODEL` | `claude-sonnet-5-5` | Model of the answering agent (set at `setup`) |
| `IM_TODAY` | `demo_date` in `team.json` | The app's "today", so the seed dates line up |
