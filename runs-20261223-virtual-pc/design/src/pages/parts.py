"""Every part and every state on one page: the reference for whoever builds a screen that is not among the six."""
from kit import PCS, button, icon, lamps, mark, page, round_button, scope
from screen import toggle


def head(pc: str, title: str, note: str, right: str = "") -> str:
    return f'<header class="head">{mark(pc, 40, True)}<div class="names"><h3>{title}</h3><p>{note}</p></div>{right}</header>'


def block(title: str, body: str, area: str = "") -> str:
    return f'<section class="block {area}"><h2>{title}</h2>{body}</section>'


def shapes(pc: str) -> str:
    return f"""<div class="shape" {scope(pc)}>{head(pc, pc, PCS[pc]["place"])}<div class="in">
<div class="line-up">{button("Open", "", "primary")}{button("Files", "folder", "own")}{button("Later")}</div>
<div class="line-up">{button("Remove", "trash", "danger")}{button("More", "", "plain")}<button type="button" class="button" disabled>Not now</button></div>
<div class="line-up">{round_button("search", "Search", cls="round soft")}<label class="field"><span class="vh">Name</span><input value="Ajay’s phone"></label></div>
<div class="meters"><p><b>12 %</b>{lamps(12, "CPU")}</p><p><b>64 %</b>{lamps(64, "Memory")}</p><p><b>96 %</b>{lamps(96, "Disk")}</p></div>
{toggle("Night light", "until 06:00", True)}{toggle("Do not disturb", "off", False)}</div></div>"""


HOLD = f"""<div class="shape lifted" {scope("girni")}>{head("girni", "Restart girni?", "The shared office server", round_button("x", "Cancel", cls="onhead"))}<div class="stripes"></div><div class="in">
<p class="say">These programs stop. The last one does not start again by itself.</p>
<ul class="stops"><li>{icon("player-stop", 18)}pm2-docketrun<small>counting, uploads</small></li><li>{icon("player-stop", 18)}CVAT<small>6 containers</small></li><li>{icon("player-stop", 18)}licence app<small>in a window</small></li></ul>
<button type="button" class="hold" style="--held:58%">{icon("alert-triangle", 22)}<span>Keep holding</span></button>{button("Cancel", "", "", "data-wide")}</div></div>"""

KEEP = f"""<div class="shape lifted" {scope("mercy")}><div class="in keep"><h3>Wi-Fi is now Home 5G</h3><p>It goes back in <b>31 s</b>, if you do not keep it.</p>{lamps(52, "Time left")}
<div class="line-up">{button("Go back now")}{button("Keep on mercy", "", "primary")}</div></div></div>"""

OFF = f"""<div class="shape away" {scope("girni")}>{head("girni", "girni", "Offline since 01:40")}<div class="in"><p class="say">Last seen with 71 of 125 GB memory in use.</p>
{button("Switch on", "power", "primary", "data-wide")}</div></div>
<div class="shape away" {scope("mercy")}>{head("mercy", "mercy", "Offline since 01:40")}<div class="in"><p class="say">It cannot be started from here. It waits for its disk password.</p></div></div>"""

LOADING = f"""<div class="shape waits" {scope("mercy")}>{head("mercy", "mercy", "Connecting").replace("data-painted=" + chr(34) + "true", "data-painted=" + chr(34) + "false")}<div class="in bones" aria-label="Loading"><i style="width:62%"></i><i></i><i style="width:84%"></i></div></div>"""

EMPTY = f"""<div class="shape" {scope("girni")}><div class="in empty">{icon("terminal-2", 34)}<h3>No terminal is open</h3>{button("New terminal", "plus", "primary")}</div></div>"""

REFUSED = f"""<div class="shape lifted" {scope("girni")}>{head("girni", "girni refused", "Stop NetworkManager")}<div class="in"><p class="say">It carries the connection to this app. You can restart it instead.</p>
<div class="line-up">{button("Close")}{button("Restart it", "reload", "primary")}</div></div></div>"""

SMALL = f"""<p class="strip" {scope("mercy")}>{icon("rotate-clockwise", 20)}<span>Reconnecting to mercy</span></p>
<p class="strip" {scope("girni")}>{icon("eye", 20)}<span>Looking only. A person is using girni.</span>{button("Take over", "", "own")}</p>
<p class="strip">{icon("sparkles", 20)}<span>New version, when you are finished here</span></p>
<p class="toast" {scope("mercy")}>{icon("check", 20, stroke=3)}Kept on mercy</p>
<p class="toast bad" {scope("girni")}>{icon("alert-triangle", 20)}girni did not answer. Nothing was changed.</p>"""


def build() -> dict[str, str]:
    body = f"""<main class="sheet-of-parts"><h1>Parts and states</h1><div class="parts">
<div>{block("Round is mercy", shapes("mercy"))}{block("Connecting, and loading", LOADING)}</div>
<div>{block("Square is girni", shapes("girni"))}{block("Empty: one sentence, one button", EMPTY)}</div>
<div>{block("Danger: stripes, what stops, hold", HOLD)}{block("Refused: the reason, the way that works", REFUSED)}</div>
<div>{block("A change that can cut the line", KEEP)}{block("Offline: the paint is gone", OFF)}{block("Lines and notes", SMALL)}</div>
</div></main>"""
    return {"parts": page("Parts and states, Docketrun Assist", body, "parts").replace('css/parts.css">', 'css/screen.css">\n<link rel="stylesheet" href="css/parts.css">')}
