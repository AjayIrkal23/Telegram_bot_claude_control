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
          "stop, restart": {"op": ["stop", "restart"]}, "source, on mercy": {"kind": "source", "pc": "mercy"}}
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


def actions() -> dict[str, dict]:
    out: dict[str, dict] = {}
    previous_args: dict = {}
    for ids_cell, args_cell, level_cell, guard_cell, text in table("### 10.3 Actions", 5):
        ids = expand(ids_cell)
        pairs = [re.match(r"([LURD])/([AR])(?: \(`level_shared` ([LURD])\))?", p.strip()).groups()
                 for p in level_cell.split(",")]
        pairs = pairs * len(ids) if len(pairs) == 1 else pairs
        assert len(pairs) == len(ids), ids
        for position, (action_id, (level, by, shared)) in enumerate(zip(ids, pairs)):
            own = text      # "Install/Remove {list}?" gives each of the two ids of its row its own word
            if two := re.search(r'"(\w+)/(\w+) ', text):
                own = text.replace(two[0], f'"{two[position + 1]} ')
            row = {"level": level, "by": by, "level_shared": shared, "text": own, "cell": guard_cell}
            mirror = None
            if args_cell.startswith("as "):
                mirror = out[action_id.replace("rfiles.", "files.").replace("term.root.", "term.")]
                row.update(args=mirror["args"], cell=mirror["cell"], text=mirror["text"], mirrored=True)
            elif args_cell == "same":
                row["args"] = previous_args
            else:
                row["args"] = args_of(args_cell)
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


def test_level_by_and_shared_level(doc):
    wrong = {i: (e["level"], e["by"], e.get("level_shared")) for i, e in registry.load().items()
             if (e["level"], e["by"], e.get("level_shared")) != (doc[i]["level"], doc[i]["by"], doc[i]["level_shared"])
             and not (doc[i]["level_shared"] is None and e.get("level_shared") == "D" and i.startswith("net."))}
    assert wrong == {}


def test_every_network_change_that_is_r_is_d_on_a_shared_pc(doc):
    looks = silent()
    changes = {i for i, row in doc.items() if i.startswith("net.") and row["level"] == "R" and i not in looks}
    have = registry.load()
    assert changes and {i for i, e in have.items() if i.startswith("net.") and e.get("level_shared") == "D"} == changes


def test_guard_ask_and_ask_if(doc):
    for action_id, entry in registry.load().items():
        cell = doc[action_id]["cell"]
        if action_id == "settings.set":          # each row says itself whether it has a way back or asks
            assert (entry["guard"], entry["ask"], entry["ask_if"]) == ("rev-a", "", {})
            continue
        guard = next((g for g in ("rev-a", "count", "timed", "rev") if re.search(rf"\b{g}\b(?!-)", cell)), "")
        ask = "hold" if "hold" in cell else "tap" if "tap" in cell else ""
        condition = re.search(r"tap \(([^)]*)\)", cell)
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
            if kind is None:
                continue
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


def test_topics_and_their_levels():
    rows = table("### 10.4 Topics", 4)
    assert registry.TOPICS == {re.findall(r"`([^`]+)`", r[0])[0]: r[1] for r in rows}


def test_pages():
    block = part("## 17. Inside the web app")
    rows = [line for line in block[block.index("**The pages**"):].splitlines() if line.startswith("| ")]
    ids = [token for line in rows[1:] for token in re.findall(r"`([^`]+)`", line.split("|")[2])]
    assert len(ids) == len(set(ids)) and set(registry.PAGES) == set(ids)
    assert {e["panel"] for e in registry.load().values()} <= set(registry.PAGES)
