"""Replay the seed conversations into the memory store, then score memory against gold.json.

This is both how the demo memory is built and the memory eval: every proposed change is
saved (as if each author clicked Save), then after each round the store is graded.

    python -m app.seed --reset                 # rounds 1-3 from an empty client folder
    python -m app.seed --reset --rounds 1      # one round only
    python -m app.seed --score-only            # grade the current store, no API writes

Results go to runtime/seed-<timestamp>.json.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import datetime

from . import config, extract
from .memory import Memory, record_left_out

spec = importlib.util.spec_from_file_location("validate_seed", config.SEED_DIR / "validate_seed.py")
vs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vs)

# $ per million tokens: input, output. Cache write 1.25x input, read 0.1x input.
PRICES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-sonnet-5": (2.0, 10.0), "claude-haiku-4-5": (1.0, 5.0),
          "claude-opus-5-5": (4.0, 20.0)}


def cost(u: dict) -> float | None:
    p = PRICES.get(u["model"])
    if not p:
        return None
    inp = u["input"] + 1.25 * u["cache_write"] + 0.1 * u["cache_read"]
    return (inp * p[0] + u["output"] * p[1]) / 1e6


def transcript(conv: dict) -> str:
    lines = []
    for m in conv["messages"]:
        who = conv["author"]["name"] if m["speaker"] == "user" else "Agent"
        lines.append(f"{who}: {m['text']}")
    return "\n".join(lines)


def score(mem: Memory, rnd: str, gold: dict) -> dict:
    active, everything = [], []
    for name, doc in mem.docs.items():
        if name != "conflicts.md":
            active += [l.render() for l in doc.active]
        everything += [l.render() for l in doc.active + doc.past]
    open_conflicts = [l.render() for l in mem.docs["conflicts.md"].active]
    whole = mem.full_text()

    facts = []
    for f in gold["facts"]:
        want = f["status"].get(rnd)
        if want in (None, "any"):
            continue
        hit_active = any(vs.fact_matches_line(f, l) for l in active)
        ok = {"active": hit_active, "superseded": not hit_active, "absent": not hit_active}[want]
        facts.append({"id": f["id"], "want": want, "ok": ok})

    forbidden = []
    for x in gold["forbidden"]:
        lines = active if x.get("applies_to") == "active sections only" else [whole]
        leaked = any(vs.matches_all(x["patterns"], l) for l in lines)
        forbidden.append({"id": x["id"], "ok": not leaked})

    conflicts = []
    for c in gold["conflicts"]:
        if c["round"] <= rnd:
            conflicts.append({"id": c["id"], "ok": any(vs.matches_all(c["patterns"], l) for l in open_conflicts)})

    n_ok = sum(x["ok"] for x in facts)
    return {
        "round": rnd,
        "facts_ok": f"{n_ok}/{len(facts)}",
        "facts_failed": [f"{x['id']} (want {x['want']})" for x in facts if not x["ok"]],
        "forbidden_leaked": [x["id"] for x in forbidden if not x["ok"]],
        "conflicts_missed": [x["id"] for x in conflicts if not x["ok"]],
        "pass": n_ok == len(facts) and all(x["ok"] for x in forbidden + conflicts),
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")   # Windows consoles default to cp1252
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", default="1,2,3")
    ap.add_argument("--reset", action="store_true", help="delete this client's memory first")
    ap.add_argument("--score-only", action="store_true")
    args = ap.parse_args()

    ids = config.load_ids()
    if "memory_store_id" not in ids:
        raise SystemExit("Run `python -m app.agent setup` first.")
    gold = json.loads((config.SEED_DIR / "gold.json").read_text(encoding="utf-8"))
    mem = Memory(ids["memory_store_id"]).load()
    rounds = [int(r) for r in args.rounds.split(",")]

    if args.score_only:
        print(json.dumps(score(mem, f"r{rounds[-1]}", gold), indent=2))
        return
    if args.reset:
        mem.reset()
        (config.RUNTIME_DIR / "left-out.json").unlink(missing_ok=True)

    run = {"model": config.EXTRACT_MODEL, "effort": config.EXTRACT_EFFORT, "conversations": [], "scores": []}
    for r in rounds:
        for path in sorted((config.SEED_DIR / f"round{r}").glob("conv-*.json")):
            conv = json.loads(path.read_text(encoding="utf-8"))
            res = extract.propose(mem.context_text(), text=transcript(conv), author=conv["author"]["name"],
                                  role=conv["author"]["role"], date=conv["date"], channel=conv["channel"])
            mem = Memory(ids["memory_store_id"]).load()   # fresh shas before writing
            written = mem.apply(res["changes"], date=conv["date"], conv=conv["conversation_id"],
                                author=conv["author"]["name"])
            mem.save()
            record_left_out(conv["conversation_id"], conv["author"]["name"], conv["date"], res["not_kept"])
            mem = Memory(ids["memory_store_id"]).load()
            u = res["usage"]
            c = cost(u)
            run["conversations"].append({"conv": conv["conversation_id"], "changes": len(written),
                                         "kinds": [ch.kind for ch in res["changes"]], "not_kept": res["not_kept"],
                                         "usage": u, "cost": c})
            print(f"{conv['conversation_id']}: {len(written)} change(s) {[ch.kind for ch in res['changes']]}"
                  f"  {u['seconds']}s  {'$%.4f' % c if c is not None else ''}"
                  f"{'  left out: ' + ', '.join(res['not_kept']) if res['not_kept'] else ''}")
        s = score(mem, f"r{r}", gold)
        run["scores"].append(s)
        print(f"== round {r}: facts {s['facts_ok']}  pass={s['pass']}  failed={s['facts_failed']}"
              f"  leaked={s['forbidden_leaked']}  conflicts_missed={s['conflicts_missed']}")

    costs = [c["cost"] for c in run["conversations"] if c["cost"] is not None]
    secs = sorted(c["usage"]["seconds"] for c in run["conversations"])
    if secs:
        run["summary"] = {"p50_seconds": secs[len(secs) // 2], "total_cost": round(sum(costs), 4) if costs else None,
                          "cost_per_conversation": round(sum(costs) / len(costs), 5) if costs else None}
        print("summary:", run["summary"])
    config.RUNTIME_DIR.mkdir(exist_ok=True)
    out = config.RUNTIME_DIR / f"seed-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps(run, indent=2, default=str))
    print("saved", out.relative_to(config.ROOT))


if __name__ == "__main__":
    main()
