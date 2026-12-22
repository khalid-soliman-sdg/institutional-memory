"""
Memory snapshots and diffs (specs/plan.md, step 4).

A snapshot is the memory store as {path: content}, saved after each session to
outputs/snapshots/s<N>.json. diff() says what was added, updated or removed.

Self-test:  python snapshot.py
"""

import difflib
import json
from pathlib import Path

SNAP_DIR = Path("outputs/snapshots")


def save(memory: dict[str, str]) -> int:
    """Save memory as the next snapshot; return its number (1, 2, ...)."""
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    n = len(list_all()) + 1
    (SNAP_DIR / f"s{n}.json").write_text(json.dumps(memory, indent=2, ensure_ascii=False), encoding="utf-8")
    return n


def load(n: int) -> dict[str, str]:
    return json.loads((SNAP_DIR / f"s{n}.json").read_text(encoding="utf-8"))


def list_all() -> list[int]:
    return sorted(int(p.stem[1:]) for p in SNAP_DIR.glob("s*.json")) if SNAP_DIR.exists() else []


def clear() -> None:
    for p in SNAP_DIR.glob("s*.json"):
        p.unlink()


def diff(old: dict[str, str], new: dict[str, str]) -> dict:
    """{'added': {path: text}, 'removed': {path: text}, 'updated': {path: [diff lines]}}"""
    return {
        "added": {p: new[p] for p in new.keys() - old.keys()},
        "removed": {p: old[p] for p in old.keys() - new.keys()},
        "updated": {
            p: [l for l in difflib.unified_diff(old[p].splitlines(), new[p].splitlines(), lineterm="", n=0)
                if l[:1] in "+-" and l[:3] not in ("+++", "---")]
            for p in old.keys() & new.keys() if old[p] != new[p]
        },
    }


def counts(d: dict) -> str:
    """Timeline label, e.g. '+1 ~2 -0'."""
    return f"+{len(d['added'])} ~{len(d['updated'])} -{len(d['removed'])}"


if __name__ == "__main__":
    a = {"/c/who.md": "- CFO approves (Jon, 2026-10-08, x1)\n", "/c/old.md": "x"}
    b = {"/c/who.md": "- CIO approves (Ana, 2026-12-02, x1)\n", "/c/new.md": "y"}
    d = diff(a, b)
    assert d["added"] == {"/c/new.md": "y"}
    assert d["removed"] == {"/c/old.md": "x"}
    assert d["updated"]["/c/who.md"] == ["-- CFO approves (Jon, 2026-10-08, x1)", "+- CIO approves (Ana, 2026-12-02, x1)"]
    assert counts(d) == "+1 ~1 -1"
    assert diff(a, a) == {"added": {}, "removed": {}, "updated": {}}
    print("snapshot self-test ok")
