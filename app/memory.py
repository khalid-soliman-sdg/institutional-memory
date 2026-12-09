"""The client's memory: markdown files in a Managed Agents memory store.

Layout and line format are specified in synthetic-data/northwind/README.md.
The LLM only *proposes* changes (see extract.py). This module applies them
deterministically: ids, superseding, the changelog and conflicts are code, not prompt.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from . import config

LEFT_OUT = config.RUNTIME_DIR / "left-out.json"


def record_left_out(conv: str, author: str, date: str, items: list[str]) -> None:
    """Keep a local log of what extraction deliberately did not remember (categories only)."""
    if not items:
        return
    config.RUNTIME_DIR.mkdir(exist_ok=True)
    log = json.loads(LEFT_OUT.read_text()) if LEFT_OUT.exists() else []
    log.append({"conv": conv, "author": author, "date": date, "items": items})
    LEFT_OUT.write_text(json.dumps(log, indent=2))


def left_out() -> list[dict]:
    return json.loads(LEFT_OUT.read_text()) if LEFT_OUT.exists() else []

SEP = " · "

# file -> (id prefix, title, active section, past section)
FILES = {
    "overview.md": ("O", "Overview", "Active", "Superseded"),
    "people.md": ("P", "People", "Active", "Superseded"),
    "decisions.md": ("D", "Decisions", "Active", "Superseded"),
    "open-items.md": ("A", "Open items", "Active", "Closed"),
    "risks.md": ("R", "Risks", "Active", "Closed"),
    "conflicts.md": ("C", "Conflicts", "Open", "Resolved"),
}
FACT_FILES = [f for f in FILES if f != "conflicts.md"]
CHANGELOG = "changelog.md"

LINE_RE = re.compile(
    r"^- \[(?P<id>[A-Z]-\d+)\] (?P<date>\d{4}-\d{2}-\d{2}) · (?P<topic>.*?) · (?P<text>.*?)"
    r" · src: (?P<conv>\S+) \((?P<author>[^)]*)\)(?: · (?P<extra>.*))?$"
)
PAST_RE = re.compile(r"^- ~~(?P<inner>.*)~~ → (?P<note>.*)$")


def clean(text: str | None) -> str:
    """One line, no separator inside a field."""
    return re.sub(r"\s+", " ", (text or "").replace(" · ", ", ").replace("~~", "")).strip()


@dataclass
class Line:
    id: str
    date: str
    topic: str
    text: str
    conv: str
    author: str
    extra: str = ""   # e.g. "supersedes D-1" or, in conflicts.md, "conflicts with D-3 · reason"
    note: str = ""    # past lines only: "superseded by D-3 on 2026-11-18"

    def render(self) -> str:
        s = f"- [{self.id}] {self.date}{SEP}{clean(self.topic)}{SEP}{clean(self.text)}{SEP}src: {self.conv} ({self.author})"
        return s + (f"{SEP}{self.extra}" if self.extra else "")

    def render_past(self) -> str:
        return f"- ~~{self.render()[2:]}~~ → {self.note}"

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class Doc:
    name: str
    active: list[Line] = field(default_factory=list)
    past: list[Line] = field(default_factory=list)
    mem_id: str | None = None
    sha: str | None = None
    dirty: bool = False

    def render(self) -> str:
        _, title, act, past = FILES[self.name]
        out = [f"# {title} — {config.CLIENT_NAME}", "", f"## {act}"]
        out += [l.render() for l in self.active] or ["(none)"]
        out += ["", f"## {past}"]
        out += [l.render_past() for l in self.past] or ["(none)"]
        return "\n".join(out) + "\n"


def parse_doc(name: str, content: str) -> Doc:
    doc, section = Doc(name), None
    for raw in content.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            section = "active" if line[3:].strip() == FILES[name][2] else "past"
            continue
        past = PAST_RE.match(line)
        if past:
            m = LINE_RE.match("- " + past["inner"])
            if m:
                doc.past.append(Line(**{k: v or "" for k, v in m.groupdict().items()}, note=past["note"]))
            continue
        m = LINE_RE.match(line)
        if m and section:
            item = Line(**{k: v or "" for k, v in m.groupdict().items()})
            (doc.active if section == "active" else doc.past).append(item)
    return doc


@dataclass
class Change:
    """One proposed change (from extract.py, possibly edited in the UI)."""
    kind: str            # added | updated | closed | conflict
    file: str
    topic: str
    new_text: str
    replaces_id: str | None = None
    old_text: str | None = None
    reason: str | None = None


class Memory:
    """Load, change and save the client's memory files in the store."""

    def __init__(self, store_id: str):
        self.store_id = store_id
        self.docs: dict[str, Doc] = {}
        self.changelog: list[str] = []
        self.changelog_meta: tuple[str | None, str | None] = (None, None)
        self.changelog_dirty = False

    # ---- store I/O ----
    def load(self) -> "Memory":
        c = config.client()
        found = {}
        for m in c.beta.memory_stores.memories.list(self.store_id, path_prefix=config.MEMORY_PREFIX, view="full"):
            if m.type == "memory":
                content = m.content
                if content is None:
                    content = c.beta.memory_stores.memories.retrieve(m.id, memory_store_id=self.store_id).content
                found[m.path.rsplit("/", 1)[-1]] = (m.id, m.content_sha256, content or "")
        for name in FILES:
            mem_id, sha, content = found.get(name, (None, None, ""))
            doc = parse_doc(name, content)
            doc.mem_id, doc.sha = mem_id, sha
            self.docs[name] = doc
        mem_id, sha, content = found.get(CHANGELOG, (None, None, ""))
        self.changelog = [l for l in content.splitlines() if l.startswith("- ")]
        self.changelog_meta = (mem_id, sha)
        return self

    def save(self) -> None:
        c = config.client()
        writes = [(d.name, d.render(), d.mem_id, d.sha) for d in self.docs.values() if d.dirty]
        if self.changelog_dirty:
            body = f"# Changelog — {config.CLIENT_NAME}\n\nNewest first.\n\n" + "\n".join(self.changelog) + "\n"
            writes.append((CHANGELOG, body, *self.changelog_meta))
        for name, content, mem_id, sha in writes:
            path = config.MEMORY_PREFIX + name
            if mem_id:
                c.beta.memory_stores.memories.update(
                    mem_id, memory_store_id=self.store_id, content=content,
                    precondition={"type": "content_sha256", "content_sha256": sha},
                )
            else:
                c.beta.memory_stores.memories.create(self.store_id, path=path, content=content)

    def reset(self) -> None:
        """Delete every memory under this client's prefix (used before replaying the seed)."""
        c = config.client()
        for m in c.beta.memory_stores.memories.list(self.store_id, path_prefix=config.MEMORY_PREFIX):
            if m.type == "memory":
                c.beta.memory_stores.memories.delete(m.id, memory_store_id=self.store_id)
        self.docs = {name: Doc(name) for name in FILES}
        self.changelog, self.changelog_meta = [], (None, None)

    # ---- reading ----
    def find(self, line_id: str) -> tuple[Doc, Line] | None:
        for doc in self.docs.values():
            for line in doc.active:
                if line.id == line_id:
                    return doc, line
        return None

    def context_text(self) -> str:
        """Active memory (with ids) for the extraction prompt."""
        parts = []
        for name in FILES:
            doc = self.docs[name]
            lines = [l.render() for l in doc.active]
            parts.append(f"## {name}\n" + ("\n".join(lines) if lines else "(empty)"))
        return "\n\n".join(parts)

    def full_text(self) -> str:
        return "\n".join(d.render() for d in self.docs.values()) + "\n".join(self.changelog)

    # ---- writing ----
    def _next_id(self, name: str) -> str:
        prefix = FILES[name][0]
        nums = [int(l.id.split("-")[1]) for l in self.docs[name].active + self.docs[name].past]
        return f"{prefix}-{max(nums, default=0) + 1}"

    def _log(self, date, kind, topic, old, new, conv, author) -> None:
        entry = SEP.join([date, kind, clean(topic), clean(old) or "—", clean(new) or "—", f"{conv} ({author})"])
        self.changelog.insert(0, "- " + entry)
        self.changelog_dirty = True

    def apply(self, changes: list[Change], *, date: str, conv: str, author: str) -> list[str]:
        """Apply proposed changes. Returns the ids written. Unknown replaces_id degrades to 'added'."""
        written = []
        for ch in changes:
            name = ch.file if ch.file in FACT_FILES else "overview.md"
            target = self.find(ch.replaces_id) if ch.replaces_id else None

            if ch.kind == "conflict":
                doc = self.docs["conflicts.md"]
                extra = SEP.join(x for x in [f"conflicts with {ch.replaces_id}" if ch.replaces_id else "", clean(ch.reason)] if x)
                line = Line(self._next_id("conflicts.md"), date, ch.topic, ch.new_text, conv, author, extra)
                doc.active.append(line)
                doc.dirty = True
                self._log(date, "conflict", ch.topic, target[1].text if target else "", ch.new_text, conv, author)
                written.append(line.id)
                continue

            if ch.kind in ("updated", "closed") and target:
                old_doc, old = target
                # Take the new id before moving the old line, so its number is never reused.
                new_id = self._next_id(name)
                old_doc.active.remove(old)
                old_doc.dirty = True
                if ch.kind == "closed":
                    old.note = f"closed on {date} ({conv}): {clean(ch.new_text)}"
                    old_doc.past.insert(0, old)
                    self._log(date, "closed", ch.topic or old.topic, old.text, ch.new_text, conv, author)
                    written.append(old.id)
                    continue
                new = Line(new_id, date, ch.topic or old.topic, ch.new_text, conv, author, f"supersedes {old.id}")
                old.note = f"superseded by {new.id} on {date}"
                old_doc.past.insert(0, old)
                self.docs[name].active.append(new)
                self.docs[name].dirty = True
                self._log(date, "updated", new.topic, old.text, new.text, conv, author)
                written.append(new.id)
                continue

            new = Line(self._next_id(name), date, ch.topic, ch.new_text, conv, author)
            self.docs[name].active.append(new)
            self.docs[name].dirty = True
            self._log(date, "added", ch.topic, "", ch.new_text, conv, author)
            written.append(new.id)
        return written

    def resolve_conflict(self, conflict_id: str, *, accept: bool, by: str, date: str) -> None:
        doc = self.docs["conflicts.md"]
        line = next(l for l in doc.active if l.id == conflict_id)
        doc.active.remove(line)
        line.note = f"{'confirmed' if accept else 'dismissed'} by {by} on {date}"
        doc.past.insert(0, line)
        doc.dirty = True
        if accept:
            m = re.search(r"conflicts with ([A-Z]-\d+)", line.extra)
            target = self.find(m.group(1)) if m else None
            self.apply([Change("updated", target[0].name if target else "decisions.md", line.topic, line.text,
                               replaces_id=m.group(1) if m else None)], date=date, conv=line.conv, author=line.author)
        self._log(date, "resolved", line.topic, line.text, line.note, line.conv, line.author)

    # ---- for the UI ----
    def as_dict(self) -> dict:
        changes = []
        for raw in self.changelog:
            parts = raw[2:].split(SEP)
            if len(parts) == 6:
                date, kind, topic, old, new, src = parts
                m = re.match(r"(\S+) \((.*)\)", src)
                changes.append({"date": date, "kind": kind, "topic": topic,
                                "old": "" if old == "—" else old, "new": "" if new == "—" else new,
                                "conv": m.group(1) if m else src, "author": m.group(2) if m else ""})
        return {
            "files": {n: {"active": [l.as_dict() for l in d.active], "past": [l.as_dict() for l in d.past]}
                      for n, d in self.docs.items()},
            "changes": changes,
        }
