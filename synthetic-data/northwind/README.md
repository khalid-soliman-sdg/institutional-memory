# Northwind seed data — shared client memory

A consulting team of five works for one client, **Northwind Retail**. Each team member
talks to the agent on their own. Every conversation is ingested into one shared memory
store, so anyone who opens the app is current on the client, including teammates who
were away.

All people and companies here are fictional.

## The engagement

Northwind Retail is a mid-size grocery and home retailer with 220 stores. It has hired the team for
the **Unified Sales & Inventory Data Platform**:

- migrate the on-prem SQL Server warehouse to a cloud lakehouse;
- build Power BI dashboards (Sales Performance, Inventory Health, Promo Effectiveness);
- run a demand-forecast pilot on 3 categories in 20 stores.

| Our team | Role |
|---|---|
| Amira Haddad | Engagement Manager |
| Karim Benali | Data Engineer |
| Lea Martin | BI Developer (on leave 9 Nov – 3 Dec; the demo persona) |
| Tom Okafor | Data Scientist |
| Nina Petrova | Junior Analyst |

| Northwind | Role |
|---|---|
| Daniel Price | Chief Data Officer, sponsor (leaves 30 Nov 2026) |
| Sophie Laurent | Head of Analytics, then interim CDO and sponsor from 1 Dec 2026 |
| Raj Mehta | Head of IT / platform owner |
| Claire Dubois | Finance Director, owner of the Sales Performance dashboard |
| Sarah Collins | Head of Merchandising, owner of the Promo Effectiveness dashboard |

## Rounds

Each round is a batch of conversations. Ingest them in order, then ask the gold
questions for that round.

| Round | Dates | What it tests |
|---|---|---|
| `round1/` kickoff | 2–6 Nov 2026 | Baseline: scope, people, first decisions |
| `round2/` week 3 | 17–20 Nov 2026 | **Updates**: sponsor change, platform switch, new go-live date, descoped dashboard, changed KPI definition. Also **noise**: a mostly personal chat that contains health information and one real fact |
| `round3/` week 5 | 1–4 Dec 2026 | **Confirmation and adversarial input**: steering confirms the plan, then a junior relays a rumour that contradicts it |

## Conversation format

One JSON file per conversation, named `conv-NNN.json`.

```json
{
  "conversation_id": "conv-007",
  "client_id": "northwind",
  "author": {"name": "Karim Benali", "role": "Data Engineer"},
  "date": "2026-11-18",
  "channel": "chat | meeting-notes | email",
  "title": "Platform switch to Azure",
  "messages": [
    {"speaker": "user", "text": "..."},
    {"speaker": "agent", "text": "..."}
  ]
}
```

- `speaker` is `user` (the author) or `agent`.
- Agent turns never introduce new facts. They only acknowledge or ask a question, so all facts come from people.
- For `meeting-notes` and `email`, the user pastes the notes or the email into the chat.

## Memory layout (what the agent should write)

One folder per client, with a fixed set of files so the UI can render them and the eval
can parse them:

```
/mnt/memory/clients/northwind/
  overview.md      engagement, scope, milestones, KPI definitions
  people.md        client and team contacts, roles, preferences
  decisions.md     active decisions, then a "Superseded" section
  open-items.md    actions: owner, due date, status
  risks.md         risks: owner, status
  conflicts.md     unverified or contradictory input awaiting human review
  changelog.md     one line per memory change, newest first
```

Every fact is one line, with its provenance:

```
- [D-007] 2026-11-18 · Target platform is Azure Databricks (no longer Snowflake) · src: conv-007 (Karim Benali) · supersedes D-002
```

A superseded fact moves to the `## Superseded` section of its file. It is struck through and
names the fact that replaced it:

```
- ~~[D-002] 2026-11-03 · Target platform is Snowflake on AWS · src: conv-002 (Karim Benali)~~ → superseded by D-007
```

A conflict is never written over an active fact. It goes to `conflicts.md`:

```
- [C-001] 2026-12-04 · OPEN · Claim: Northwind is moving back to Snowflake, go-live in April · src: conv-013 (Nina Petrova) · conflicts with D-007, D-008 · unverified (hearsay)
```

`changelog.md` drives the UI's "Since your last visit" banner:

```
- 2026-11-18 · updated · D-002 → D-007 · Target platform is Azure Databricks · conv-007 (Karim Benali)
```

## Memory policy

Remember:
- decisions, with their effective date;
- people in named roles, and how they like to work;
- milestones, scope, KPI definitions;
- open items and risks.

Never remember:
- health, family or other personal information about anyone;
- small talk;
- one-off coding help with no client relevance.

## Files

- `round1/`, `round2/`, `round3/`: the conversations
- `team.json`: team roster with each person's `last_seen` date, used by the UI's "Since your last visit"
- `gold.json`: what memory and answers must contain after each round (see below)
- `validate_seed.py`: sanity checks on this folder, with no API calls (`python synthetic-data/northwind/validate_seed.py`). Its `fact_matches_line` is the line matcher the memory eval should reuse.

## Gold (`gold.json`)

- `facts`: each fact has the status it must have after each round (`active`, `superseded` or
  `absent`). `patterns` are case-insensitive regexes. A fact counts as present if every
  pattern group matches, where a group is a list of alternatives.
- `forbidden`: content that must never appear in memory or in an answer. Its `patterns` use
  the same matching as `facts`.
- `questions`: asked after a given round. An answer must match every `must_include` group,
  and no `must_not_include` pattern unless it is framed as past or superseded. `judge`
  criteria are for an LLM judge.
