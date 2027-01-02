"""out/table.json and out/table.html from the files of the columns: the rows by area, a colour and a word for every
cell, a tap on a cell opens its reason and its evidence. Readable on a phone."""
import html
import json
from pathlib import Path
from urllib.parse import quote

from vpc.tests.machines import names

WORDS = {"works": "works", "fails": "fails", "not here": "not here", None: "not tried"}
STYLE = """
body{font:15px/1.4 system-ui,sans-serif;margin:0;padding:12px;background:#fff;color:#111}
h1{font-size:20px}h2{font-size:16px;margin:20px 0 6px}
.wide{overflow-x:auto}table{border-collapse:collapse;min-width:100%}
th,td{border:1px solid #ccc;padding:4px 8px;text-align:left;vertical-align:top;white-space:nowrap}
th:first-child,td:first-child{position:sticky;left:0;background:#fff;white-space:normal;overflow-wrap:anywhere;max-width:42vw}
.works{background:#d7f0d7}.fails{background:#f8cccc;font-weight:600}.here{background:#e8e8e8}.tried{background:#fff1c9}
.none{color:#888}summary{cursor:pointer;min-height:28px}details p{white-space:normal;max-width:16rem;margin:4px 0}
@media(prefers-color-scheme:dark){body,th:first-child,td:first-child{background:#111;color:#eee}
.works{background:#153d1c}.fails{background:#5a1a1a}.here{background:#2b2b2b}.tried{background:#4a3b0a}
th,td{border-color:#444}a{color:#9cc3ff}}
"""


def gather(out: Path, table_rows: dict) -> list[dict]:
    """Each row with its cells; a column that the row is no part of has none."""
    columns = {}
    for column in names.COLUMNS:
        try:
            columns[column] = json.loads((out / f"{column}.json").read_text())
        except (FileNotFoundError, ValueError):
            columns[column] = {}
    made = []
    for row in table_rows.values():
        cells = {}
        for column in names.COLUMNS:
            if column in row.columns or column in names.REAL:
                cell = dict(columns[column].get(row.id) or {"result": None})
                folder = out / column / row.id
                cell["evidence"] = [f"{column}/{row.id}/{p.name}" for p in sorted(folder.glob("*")) if p.is_file()]
                cells[column] = cell
        made.append({"id": row.id, "area": row.area, "cells": cells})
    return made


def minutes(made: list[dict]) -> dict:
    """column -> area -> minutes that its cells took."""
    total: dict = {}
    for row in made:
        for column, cell in row["cells"].items():
            if cell.get("seconds"):
                areas = total.setdefault(column, {})
                areas[row["area"]] = areas.get(row["area"], 0) + cell["seconds"] / 60
    return {column: {area: round(value, 1) for area, value in areas.items()} for column, areas in total.items()}


def _cell(cell: dict | None) -> str:
    if cell is None:
        return '<td class="none">&ndash;</td>'
    result = cell.get("result")
    kind = {"works": "works", "fails": "fails", "not here": "here"}.get(result, "tried")
    inside = f"<p>{html.escape(cell['why'])}</p>" if cell.get("why") else ""
    inside += "".join(f'<p><a href="{quote(name)}">{html.escape(name.rsplit("/", 1)[1])}</a></p>'
                      for name in cell.get("evidence", []))
    word = WORDS.get(result, "not tried")
    if not inside:
        return f'<td class="{kind}">{word}</td>'
    return f'<td class="{kind}"><details><summary>{word}</summary>{inside}</details></td>'


def page(made: list[dict], took: dict) -> str:
    head = "".join(f"<th>{html.escape(column)}</th>" for column in names.COLUMNS)
    body = []
    for area in dict.fromkeys(row["area"] for row in made):
        rows = "".join(f"<tr><td>{html.escape(row['id'])}</td>"
                       + "".join(_cell(row["cells"].get(column)) for column in names.COLUMNS) + "</tr>"
                       for row in made if row["area"] == area)
        body.append(f'<h2>{html.escape(area)}</h2><div class="wide"><table><tr><th>row</th>{head}</tr>{rows}'
                    "</table></div>")
    counts = {}
    for row in made:
        for column, cell in row["cells"].items():
            word = WORDS.get(cell.get("result"), "not tried")
            counts.setdefault(column, {}).setdefault(word, 0)
            counts[column][word] += 1
    top = "".join(
        f"<tr><td>{html.escape(column)}</td><td>{', '.join(f'{n} {w}' for w, n in counts[column].items())}</td><td>"
        + html.escape(", ".join(f"{a} {m}" for a, m in took.get(column, {}).items())) + "</td></tr>"
        for column in names.COLUMNS if column in counts)
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>What works</title><style>{STYLE}</style><h1>What works</h1><div class=\"wide\"><table>"
            f"<tr><th>column</th><th>cells</th><th>minutes by area</th></tr>{top}</table></div>{''.join(body)}</html>")


def write(out: Path, table_rows: dict, ran: dict | None = None) -> None:
    """`ran`: column -> minutes of this run, by the clock."""
    out.mkdir(parents=True, exist_ok=True)
    made = gather(out, table_rows)
    took = minutes(made)
    for column, value in (ran or {}).items():
        took.setdefault(column, {})["this run"] = value
    (out / "table.json").write_text(json.dumps({"columns": list(names.COLUMNS), "minutes": took, "rows": made},
                                               indent=1))
    (out / "table.html").write_text(page(made, took))
