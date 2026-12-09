"""
Customer Fingerprint UI (specs/spec-ui.txt, mockup B).

    pip install -r requirements.txt
    python create_agent.py --fingerprint
    streamlit run app.py
"""

from datetime import date
from pathlib import Path

import streamlit as st

import agent_core
import snapshot

CUSTOMER = {"id": "harbor-logistics", "name": "Harbor Logistics", "sector": "Logistics", "lead": "Ana Ruiz"}
DATA = Path("synthetic-data/customer")
SECTIONS = [
    ("who-decides.md", "Who decides"),
    ("priorities.md", "What they care about"),
    ("opportunities.md", "Opportunities"),
    ("projects.md", "Projects"),
    ("watch-outs.md", "Watch-outs and promises"),
]
BRIEF_Q = (
    f"I have a call with {CUSTOMER['name']} in 10 minutes. Read your memory and give me the "
    "5-line call brief. Cite the colleague on every line. Do NOT change memory in this session."
)

st.set_page_config(page_title=f"{CUSTOMER['name']} · Fingerprint", layout="wide")
ss = st.session_state
ss.setdefault("feed", [])          # [{"author", "type", "date", "text"}]
ss.setdefault("summary", "")       # agent's reply from the last ingest
ss.setdefault("brief", "")


def note_meta(text: str) -> dict:
    """Read the 'Author: / Type: / Date:' header of a note."""
    meta = {"author": "?", "type": "Note", "date": ""}
    for line in text.splitlines()[:6]:
        key, _, val = line.partition(":")
        if key.strip().lower() in meta:
            meta[key.strip().lower()] = val.strip()
    body = "\n".join(l for l in text.splitlines()[5:] if l.strip())
    return {**meta, "text": body[:140]}


def run(title: str, message: str) -> str:
    """Run one agent session, streaming its reply into the page. Returns '' on error."""
    box = st.empty()
    parts: list[str] = []

    def on_text(t: str) -> None:
        parts.append(t)
        box.markdown("".join(parts))

    try:
        with st.spinner("Agent working (30–90 s)..."):
            return agent_core.run_session(message, title, on_text=on_text)
    except Exception as e:  # show, don't crash the demo
        st.error(f"Agent call failed: {e}")
        return ""


def ingest(notes: list[str], title: str) -> bool:
    """Send colleague notes to the agent, then snapshot memory. False if the agent call failed."""
    msg = (
        f"New colleague notes about {CUSTOMER['name']} (customer id `{CUSTOMER['id']}`).\n"
        "1. Read /mnt/memory/customers/ first.\n"
        "2. Integrate the notes per your rules (conflicts, merges, changelog).\n"
        "3. Reply in max 4 lines: what changed and any conflict you resolved.\n\n"
        + "\n\n".join(f"=====  NOTE  =====\n{n}" for n in notes)
    )
    reply = run(title, msg)
    if not reply:
        return False
    ss.summary = reply
    ss.feed = [note_meta(n) for n in notes] + ss.feed
    try:
        snapshot.save(agent_core.read_memory("/"))
    except Exception as e:
        st.error(f"Could not read memory for the snapshot: {e}")
        return False
    return True


def section(memory: dict[str, str], filename: str) -> str:
    # shortcut: match by file name, since the store's path prefix isn't verified; fine for one customer
    for path, content in memory.items():
        if path.endswith(f"/{filename}") and CUSTOMER["id"] in path:
            return content
    return "- nobody has shared this yet"


# ---------- header ----------
head, actions = st.columns([3, 2])
with head:
    st.title(f"{CUSTOMER['name']} · Fingerprint")
    st.caption(f"{CUSTOMER['sector']} · Account lead {CUSTOMER['lead']} · {len(ss.feed)} contributions this session")
with actions:
    st.selectbox("Customer", [CUSTOMER["name"]], disabled=True, help="Multi-customer is a non-goal for the demo")
    b1, b2 = st.columns(2)
    if b1.button("Brief me before a call", type="primary", use_container_width=True):
        ss.brief = run("Call brief", BRIEF_Q)
    with b2.popover("Reset memory", use_container_width=True):
        st.write("Starts a new empty memory store and clears snapshots.")
        if st.button("Yes, reset"):
            try:
                agent_core.reset_memory()
                snapshot.clear()
                ss.feed, ss.summary, ss.brief = [], "", ""
                st.rerun()
            except Exception as e:
                st.error(f"Reset failed: {e}")

if ss.brief:
    st.info(ss.brief)

snaps = snapshot.list_all()
left, mid, right = st.columns([1, 2, 1], gap="large")

# ---------- left: share ----------
with left:
    st.subheader("Share what you know")
    kind = st.radio("Type", ["Observation", "Opportunity", "Project"], horizontal=True)
    author = st.text_input("Your name", value="Ana Ruiz")
    text = st.text_area("Your note", height=120)
    if st.button("Add to memory", type="primary", use_container_width=True, disabled=not text.strip()):
        note = f"Customer: {CUSTOMER['name']}\nAuthor: {author}\nDate: {date.today()}\nType: {kind}\n\n{text}"
        if ingest([note], f"Note from {author}"):  # rerun on success only; a rerun would wipe st.error
            st.rerun()

    r1, r2 = st.columns(2)
    for col, rnd in ((r1, "round1"), (r2, "round2")):
        if col.button(f"Load {rnd}", use_container_width=True):
            files = sorted((DATA / rnd).glob("*.md"))
            if ingest([f.read_text(encoding="utf-8") for f in files], f"Load {rnd}"):
                st.rerun()

    st.subheader("Recent contributions")
    for c in ss.feed[:8]:
        st.markdown(f"**{c['author']}** · {c['type']} · {c['date']}  \n{c['text']}")
    if not ss.feed:
        st.caption("Nothing shared yet.")

# ---------- right: timeline (picks the snapshot the middle shows) ----------
with right:
    st.subheader("How the fingerprint changed")
    if not snaps:
        st.caption("No snapshots yet. Load round1 to start.")
        current, prev = {}, {}
    else:
        n = st.select_slider("Snapshot", options=snaps, value=snaps[-1], format_func=lambda i: f"S{i}") if len(snaps) > 1 else snaps[0]
        for i in snaps:
            d = snapshot.diff(snapshot.load(i - 1) if i > 1 else {}, snapshot.load(i))
            st.markdown(f"{'**' if i == n else ''}S{i} · {snapshot.counts(d)}{'**' if i == n else ''}")
        current = snapshot.load(n)
        prev = snapshot.load(n - 1) if n > 1 else {}
        d = snapshot.diff(prev, current)
        st.divider()
        for path in sorted(d["added"]):
            st.markdown(f":green[**ADDED**] `{path.rsplit('/', 1)[-1]}`")
        for path, lines in sorted(d["updated"].items()):
            st.markdown(f":orange[**UPDATED**] `{path.rsplit('/', 1)[-1]}`")
            for l in lines:
                st.markdown(f"~~{l[1:]}~~" if l.startswith("-") else f":green[{l[1:]}]")
        for path in sorted(d["removed"]):
            st.markdown(f":red[**REMOVED**] ~~`{path.rsplit('/', 1)[-1]}`~~")

# ---------- middle: fingerprint ----------
with mid:
    st.subheader("What we know, together")
    if ss.summary:
        st.success(ss.summary)
    conflicts = [l for l in section(current, "changelog.md").splitlines() if "UPDATED" in l]
    if conflicts:
        with st.container(border=True):
            st.markdown("**Conflicting notes resolved**")
            for l in conflicts[-3:]:
                st.markdown(f"- {l}")
    a, b = st.columns(2)
    for i, (fname, label) in enumerate(SECTIONS):
        with (a if i % 2 == 0 else b).container(border=True):
            st.markdown(f"**{label}**")
            st.markdown(section(current, fname))
