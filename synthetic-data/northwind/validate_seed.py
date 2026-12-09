"""
Sanity checks for the Northwind seed data. No API calls.

Checks that:
  - every conversation parses and follows the schema in README.md;
  - conversations are in date order across rounds;
  - every gold fact, conflict and forbidden item actually appears in its source conversation;
  - each gold fact matches its own statement, and a superseded fact does not match the
    statement of a fact that is active in the same round (so the grader cannot confuse them);
  - every fact is first non-absent in the round its source conversation belongs to.

`fact_matches_line` is the line matcher the memory eval should reuse.

Usage:
    python synthetic-data/northwind/validate_seed.py
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
ROUNDS = ["r1", "r2", "r3"]
CHANNELS = {"chat", "meeting-notes", "email"}
REQUIRED = {"conversation_id", "client_id", "author", "date", "channel", "title", "messages"}


def _group_matches(group, text):
    return any(re.search(p, text, re.IGNORECASE) for p in group)


def matches_all(groups, text):
    """True if every group (a list of alternative regexes) matches text."""
    return all(_group_matches(g, text) for g in groups)


def fact_matches_line(fact, line):
    """A gold fact matches a memory line if all its groups match and no `unless` pattern does."""
    if not matches_all(fact["patterns"], line):
        return False
    return not any(re.search(p, line, re.IGNORECASE) for p in fact.get("unless", []))


def load_conversations():
    convs, errors = {}, []
    for i, rnd in enumerate(ROUNDS, start=1):
        for path in sorted((HERE / f"round{i}").glob("conv-*.json")):
            try:
                c = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                errors.append(f"{path.name}: invalid JSON ({e})")
                continue
            missing = REQUIRED - c.keys()
            if missing:
                errors.append(f"{path.name}: missing {sorted(missing)}")
                continue
            if c["conversation_id"] != path.stem:
                errors.append(f"{path.name}: conversation_id is {c['conversation_id']}")
            if c["client_id"] != "northwind":
                errors.append(f"{path.name}: client_id is {c['client_id']}")
            if c["channel"] not in CHANNELS:
                errors.append(f"{path.name}: unknown channel {c['channel']}")
            if not {"name", "role"} <= c["author"].keys():
                errors.append(f"{path.name}: author needs name and role")
            for m in c["messages"]:
                if m.get("speaker") not in ("user", "agent") or not m.get("text"):
                    errors.append(f"{path.name}: bad message {m}")
            c["_round"] = rnd
            c["_text"] = "\n".join(m["text"] for m in c["messages"])
            convs[c["conversation_id"]] = c
    return convs, errors


def main() -> int:
    convs, errors = load_conversations()
    gold = json.loads((HERE / "gold.json").read_text(encoding="utf-8"))
    team = json.loads((HERE / "team.json").read_text(encoding="utf-8"))

    # Date order across rounds and conversation ids.
    ordered = sorted(convs.values(), key=lambda c: c["conversation_id"])
    for prev, cur in zip(ordered, ordered[1:]):
        if cur["date"] < prev["date"]:
            errors.append(f"{cur['conversation_id']} ({cur['date']}) is dated before {prev['conversation_id']} ({prev['date']})")
        if ROUNDS.index(cur["_round"]) < ROUNDS.index(prev["_round"]):
            errors.append(f"{cur['conversation_id']} is in an earlier round than {prev['conversation_id']}")

    facts = {f["id"]: f for f in gold["facts"]}

    for f in gold["facts"]:
        src = convs.get(f["source"])
        if src is None:
            errors.append(f"{f['id']}: unknown source {f['source']}")
            continue
        if not matches_all(f["patterns"], src["_text"]):
            errors.append(f"{f['id']}: patterns not found in {f['source']}")
        if not fact_matches_line(f, f["statement"]):
            errors.append(f"{f['id']}: does not match its own statement")
        first = next((r for r in ROUNDS if f["status"].get(r) not in ("absent", None)), None)
        if first != src["_round"]:
            errors.append(f"{f['id']}: first present in {first}, but {f['source']} is in {src['_round']}")

    # A superseded fact must not be confused with a fact that is active in the same round.
    for r in ROUNDS:
        active = [f for f in gold["facts"] if f["status"].get(r) == "active"]
        for old in (f for f in gold["facts"] if f["status"].get(r) == "superseded"):
            for new in active:
                if fact_matches_line(old, new["statement"]):
                    errors.append(f"{r}: superseded {old['id']} matches active {new['id']} statement")

    for item in gold["conflicts"] + gold["forbidden"]:
        src = convs.get(item["source"])
        if src is None or not matches_all(item["patterns"], src["_text"]):
            errors.append(f"{item['id']}: patterns not found in {item['source']}")

    for q in gold["questions"]:
        for r in q["by_round"]:
            if r not in ROUNDS:
                errors.append(f"{q['id']}: unknown round {r}")

    for ref in gold["catch_up"]["must_include"]:
        if ref not in facts and ref not in {c["id"] for c in gold["conflicts"]}:
            errors.append(f"catch_up: unknown id {ref}")

    names = {m["name"] for m in team["team"]}
    for c in convs.values():
        if c["author"]["name"] not in names:
            errors.append(f"{c['conversation_id']}: author {c['author']['name']} not in team.json")

    per_round = {r: sum(1 for c in convs.values() if c["_round"] == r) for r in ROUNDS}
    print(f"conversations: {len(convs)} {per_round}")
    print(f"gold: {len(gold['facts'])} facts, {len(gold['conflicts'])} conflicts, "
          f"{len(gold['forbidden'])} forbidden, {len(gold['questions'])} questions")
    if errors:
        print(f"\n{len(errors)} problem(s):")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
