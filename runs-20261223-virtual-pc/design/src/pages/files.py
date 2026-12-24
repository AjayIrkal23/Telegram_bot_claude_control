"""Files, here on girni, so that the square shapes are seen at work: a folder, and four files on their way into it."""
from kit import PCS, button, head, icon, lamps, lock_chip, other, page, round_button, scope, sidebar, system_bar, tabbar

PLACES = [("home", "Home"), ("video", "NVR-Exports"), ("download", "Downloads"), ("database", "Drives"), ("trash", "Trash"), ("shield", "As root")]
ROWS = [("folder", "Cam_1", "14 files", "today 09:12"), ("folder", "Cam_2", "14 files", "today 09:12"), ("video", "9AM - 10AM.mp4", "1.4 GB", "today 10:01"),
        ("video", "10AM - 11AM.mp4", "1.5 GB", "today 11:01"), ("video", "11AM - 12PM.mp4", "1.3 GB", "today 12:02"), ("table", "gate5-counts.csv", "212 KB", "today 12:40"),
        ("file-text", "camera positions and the angle of each.pdf", "2.1 MB", "yesterday 18:22"), ("photo", "gate5-overview.jpg", "3.8 MB", "19 Dec, 16:05"),
        ("file-code", "count_rules.py", "9 KB", "17 Dec, 11:30"), ("file-zip", "november.zip", "18.2 GB", "1 Dec, 08:14"), ("file-text", "handover-notes.txt", "4 KB", "28 Nov, 17:55"),
        ("file-zip", "october.zip", "17.6 GB", "1 Nov, 08:10"), ("photo", "gate5-map.png", "1.1 MB", "14 Oct, 10:20")]
GOING = [("done", "site-plan-v3.pdf", "48 MB", 100), ("done", "gate5-counts-dec.xlsx", "2 MB", 100), ("now", "training-clip-014.mp4", "744 MB of 1.2 GB", 62), ("next", "training-clip-015.mp4", "980 MB", 0)]


def going(state: str, name: str, size: str, value: int) -> str:
    sign = {"done": icon("check", 18, stroke=3), "now": icon("arrow-up", 18, stroke=2.8), "next": icon("clock", 18)}[state]
    says = {"done": "done", "now": f"{value} %", "next": "waits"}[state]
    return f'<li data-state="{state}"><i>{sign}</i><span>{name}</span><small>{size}</small><b>{says}</b>{lamps(value, name) if state == "now" else ""}</li>'


def build() -> dict[str, str]:
    places = "".join(f'<button type="button"{" aria-current=true" if name == "NVR-Exports" else ""}{" data-root" if name == "As root" else ""}>{icon(sign, 20)}{name}</button>' for sign, name in PLACES)
    rows = "".join(f'<li><button type="button" class="open" data-kind="{sign}">{icon(sign, 24)}<span>{name}</span><small>{size}</small><time>{at}</time></button>{round_button("dots-vertical", f"Actions for {name}")}</li>'
                   for sign, name, size, at in ROWS)
    tray = f"""<section class="tray" aria-label="Files on their way"><header><h2>2 of 4 files are on girni</h2>{round_button("player-pause", "Pause")}{round_button("x", "Cancel the rest")}</header>
<p><b>36 %</b><span>6.2 MB/s</span><span>4 min left</span></p>{lamps(36, "All four files")}<ul>{"".join(going(*g) for g in GOING)}</ul>
<p class="calm desk-only">Goes on by itself after a lost connection.</p></section>"""
    head_right = lock_chip() + f'<span class="phone-only">{other("girni")}</span>'
    body = f"""<div class="app">{sidebar("girni", "files")}
<main class="main" {scope("girni")}>
<div class="band">{system_bar()}{head("girni", "girni", PCS["girni"]["place"], head_right)}</div>
<nav class="places phone-only" aria-label="Places">{places}</nav>
<div class="files"><nav class="places desk-only" aria-label="Places">{places}</nav>
<div class="folder"><header class="path"><h2><small>~/NVR-Exports/</small>Gate_5</h2>{round_button("search", "Search in this folder")}{round_button("folder-plus", "New folder")}{button("Upload", "upload", "primary", 'aria-label="Upload"')}</header>
<p class="columns desk-only"><span>Name</span><span>Size</span><span>Changed</span></p><ul class="entries">{rows}</ul></div>
{tray}</div>
{tabbar("girni", "files")}
</main></div>"""
    return {"files": page("Files, girni, Docketrun Assist", body, "files")}
