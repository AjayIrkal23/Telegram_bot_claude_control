"""The registry against contracts.md itself (10.3 actions, 10.4 topics, 16 silent ids, 17 pages), read out of
the document, so that nothing can be missing or different. VPC_CONTRACTS points to another copy."""
import os
import re
from pathlib import Path

import pytest

from vpc.common import registry

RUN = Path.home() / ".claude/runs/20261223-virtual-pc"
DOC = Path(os.environ.get("VPC_CONTRACTS", RUN / "spec/contracts.md"))
pytestmark = pytest.mark.skipif(not DOC.exists(), reason=f"no contracts on this PC: {DOC}")
ASK_IF = {"off": {"on": False}, "on": {"on": True}, "shared": {"shared": True}, "rev if active": {},
          "stop": {"op": ["stop"]}, "stop, disable": {"op": ["stop", "disable"]},
          "stop, restart": {"op": ["stop", "restart"]}, "source": {"kind": "source"}}
MORE = "### 27.6 Actions, topic, page, ops"        # rows and a page that belong to the tables of 10.3, 10.4 and 17
TYPE = r"(bool|int(?:\([^)]*\))?|num(?:\([^)]*\))?|str(?:\(\d+\))?|enum\([^)]*\)|list\([^)]*\)|path)(\?)?"


def part(start: str) -> str:
    text = DOC.read_text()
    begin = text.index(start)
    end = re.search(r"^##+ ", text[begin + len(start):], re.M)
    return text[begin: begin + len(start) + end.start() if end else len(text)]


def table(start: str, width: int) -> list[list[str]]:
    rows = []
    for line in part(start).splitlines():
        if line.startswith("|") and not line.startswith("|---"):
            cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)[1:-1]]
            if len(cells) == width and cells[0] not in ("id", "topic (args)", "Where"):
                rows.append(cells)
    return rows


def expand(cell: str) -> list[str]:
    """`files.copy` / `.move` -> files.copy, files.move"""
    ids: list[str] = []
    for token in re.findall(r"`([^`]+)`", cell):
        ids.append(ids[-1].rsplit(".", 1)[0] + token if token.startswith(".") else token)
    return ids


def split_args(cell: str) -> list[str]:
    parts, depth, current = [], 0, ""
    for char in re.sub(r"\(entries `[^`]*`\)|\(JSON[^)]*?(\)$|\): `[^`]*`\))|, one of `[^`]*`", "", cell):
        depth += char in "([{"
        depth -= char in ")]}"
        if char == "," and depth == 0:
            parts, current = parts + [current], ""
        else:
            current += char
    return [p.strip() for p in parts + [current] if p.strip()]


def args_of(cell: str) -> dict:
    """name -> (type or None, optional or None) as far as the row states it."""
    found = {}
    for text in split_args(cell):
        match = re.match(rf"(\w+)(?: {TYPE})?", text)
        found[match[1]] = (match[2], bool(match[3]) if match[2] else None)
    return found


def as_stated_before(args: dict, action_id: str, known: dict) -> dict:
    """A row that only names an argument means the type that a row above gave it."""
    full = {name: stated if stated[0] else known.get(name, stated) for name, stated in args.items()}
    if action_id != "files.to_chat":                  # its smaller limit is for itself alone
        known.update(full)
    return full


def actions() -> dict[str, dict]:
    out: dict[str, dict] = {}
    known: dict = {"path": ("path", False)}
    previous_args: dict = {}
    for ids_cell, args_cell, level_cell, guard_cell, text in table("### 10.3 Actions", 5) + table(MORE, 5):
        ids = expand(ids_cell)
        pairs = [re.match(r"([LURD])/([AR])(?: \(`level_shared` ([LURD])\))?", p.strip()).groups()
                 for p in level_cell.split(",")]
        pairs = pairs * len(ids) if len(pairs) == 1 else pairs
        assert len(pairs) == len(ids), ids
        for action_id, (level, by, shared) in zip(ids, pairs):
            row = {"level": level, "by": by, "level_shared": shared, "text": text, "cell": guard_cell}
            mirror = None
            if args_cell.startswith("as "):
                mirror = out[action_id.replace("rfiles.", "files.").replace("term.root.", "term.")]
                row.update(args=mirror["args"], cell=mirror["cell"], text=mirror["text"], mirrored=True)
            elif args_cell == "same":
                row["args"] = previous_args
            else:
                row["args"] = as_stated_before(args_of(args_cell), action_id, known)
            assert action_id not in out, f"{action_id} stands twice in the contracts"
            out[action_id] = row
        previous_args = out[ids[-1]]["args"]
    return out


def silent() -> set[str]:
    block = part("## 16. Notices and audit")
    block = block[block.index("**`log: false`**"):block.index("- `listen`")]
    ids: list[str] = []
    for token in re.findall(r"`([^`]+)`", block):
        if token == "log: false":
            continue
        ids.append(ids[-1].rsplit(".", 1)[0] + token if token.startswith(".") else token)
    return set(ids)


@pytest.fixture(scope="module")
def doc():
    return actions()


def test_the_document_was_read(doc):
    assert len(doc) > 200 and {"net.wifi.radio", "rfiles.chown", "term.root.close", "screen.open"} <= set(doc)


def test_every_id_exists_exactly_once_and_no_other(doc):
    have = registry.load()
    assert sorted(set(doc) - set(have)) == [] and sorted(set(have) - set(doc)) == []


def network_changes(doc) -> set[str]:
    """`D` on a shared PC by the sentence above their table, not by their rows."""
    return {i for i, row in doc.items() if i.startswith("net.") and row["level"] == "R"} - silent()


def test_level_by_and_shared_level(doc):
    network = network_changes(doc)
    for action_id, entry in registry.load().items():
        row = doc[action_id]
        stated = (row["level"], row["by"], "D" if action_id in network else row["level_shared"])
        assert (entry["level"], entry["by"], entry.get("level_shared")) == stated, action_id


def test_every_network_change_that_is_r_is_d_on_a_shared_pc(doc):
    changes = network_changes(doc)
    have = registry.load()
    assert changes and {i for i, e in have.items() if i.startswith("net.") and e.get("level_shared") == "D"} == changes


def test_guard_ask_and_ask_if(doc):
    for action_id, entry in registry.load().items():
        cell = doc[action_id]["cell"]
        if action_id == "settings.set":          # each row says itself whether it has a way back or asks
            assert (entry["guard"], entry["ask"], entry["ask_if"]) == ("rev-a", "", {})
            continue
        guard = next((g for g in ("rev-a", "count", "timed", "rev") if re.search(rf"\b{g}\b(?!-)", cell)), "")
        danger = doc[action_id]["level"] == "D"       # 10.1: held and always asked, also where a row says "as above"
        ask = "hold" if danger or "hold" in cell else "tap" if "tap" in cell else ""
        condition = None if danger else re.search(r"tap \(([^)]*)\)", cell)
        expected = (guard, ask, ASK_IF[condition[1]] if condition else {})
        assert (entry["guard"], entry["ask"], entry["ask_if"]) == expected, action_id
        if entry["level"] == "D":
            assert entry["ask"] == "hold" and entry["ask_if"] == {}, action_id


def test_argument_names_and_stated_types(doc):
    for action_id, entry in registry.load().items():
        stated = doc[action_id]["args"]
        assert set(entry["args"]) == set(stated), action_id
        for name, (kind, optional) in stated.items():
            have = entry["args"][name]
            assert kind, (action_id, name, "no row gives its type")
            assert have.endswith("?") == optional, (action_id, name, have)
            base = have.rstrip("?")
            assert base == kind or (kind == "str" and base.startswith("str(")), (action_id, name, have)


def texts_of(entry: dict, key: str) -> list[str]:
    value = entry[key]
    return list(value.values()) if isinstance(value, dict) else [value]


def test_the_texts_of_the_tables(doc):
    for action_id, entry in registry.load().items():
        row = doc[action_id]
        if row.get("mirrored"):
            continue
        after = re.findall(r'→ "([^"]*)"', row["text"])
        for text in re.findall(r'"([^"]*\?[^"]*)"', row["text"]):
            assert any(text in have for have in texts_of(entry, "before")), (action_id, text)
        for text in after:
            assert text in texts_of(entry, "after"), (action_id, text)


def test_what_is_said_afterwards_is_done_or_a_text_of_the_tables(doc):
    as_proc_signal = {"proc.signal_any", "proc.protected"}
    for action_id, entry in registry.load().items():
        if not entry["job"] and action_id not in as_proc_signal:
            assert entry["after"] == "Done." or entry["after"] in doc[action_id]["text"], action_id
    assert {registry.load()[i]["after"] for i in as_proc_signal} == {registry.load()["proc.signal"]["after"]}


def test_jobs_are_marked_and_have_no_after(doc):
    for action_id, entry in registry.load().items():
        expected = bool(re.search(r"\bjob\b", doc[action_id]["text"]))
        assert entry["job"] is expected, action_id
        if expected:
            assert entry["after"] == "", action_id


def test_log_false_stands_on_exactly_the_ids_of_contracts_16():
    looks = silent()
    assert len(looks) > 40
    assert {i for i, e in registry.load().items() if e["log"] is False} == looks


def test_needs_are_capabilities_that_a_pc_reports(doc):
    block = part("### 5.1 Handshake")
    block = block[block.index("`caps`: booleans"):block.index("Each area names its own")]
    later = next(line for line in part("## 29. Additions").splitlines() if line.startswith("- **5.1, 24"))
    caps = {name for token in re.findall(r"`([^`]+)`", block + later) for name in re.findall(r"\w+", token)} - {"caps"}
    have = registry.load()
    assert {cap for e in have.values() for cap in e["needs"]} <= caps      # a misspelt one greys its button for good
    stated = {i: found[1] for i, row in doc.items() if (found := re.search(r"Needs `(\w+)`", row["text"]))}
    assert stated and all(cap in have[i]["needs"] for i, cap in stated.items()), stated
    assert all("claude" in e["needs"] for i, e in have.items() if i.startswith(("claude.", "github.")))


def test_topics_and_their_levels():
    rows = table("### 10.4 Topics", 4) + table(MORE, 4)
    assert registry.TOPICS == {re.findall(r"`([^`]+)`", r[0])[0]: r[1] for r in rows}


def test_pages():
    block = part("## 17. Inside the web app")
    rows = [line for line in block[block.index("**The pages**"):].splitlines() if line.startswith("| ")]
    ids = [token for line in rows[1:] for token in re.findall(r"`([^`]+)`", line.split("|")[2])]
    assert len(ids) == len(set(ids)) and set(registry.PAGES) == set(ids)
    assert {e["panel"] for e in registry.load().values()} <= set(registry.PAGES)
