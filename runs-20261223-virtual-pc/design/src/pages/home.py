"""Home: both PCs, one above the other within reach of the thumb; side by side with their last minute on a computer."""
from data import FIGURES
from kit import PCS, button, curve, icon, lamps, lock_chip, logo, mark, page, round_button, scope, sidebar, system_bar

QUICK = {
    "mercy": [("wifi", "Wi-Fi", True), ("bluetooth", "Bluetooth", True), ("volume-off", "Mute", False), ("lock", "Lock", False)],
    "girni": [("volume-off", "Mute", False), ("device-desktop-off", "Screens off", False), ("lock", "Lock", False)],
}
NEEDS = {"mercy": ("refresh-alert", "147 updates are waiting"), "girni": ("circle-check", "Nothing needs you")}
LATELY = {
    "mercy": [("terminal-2", "Terminal “build” opened", "Ajay’s phone", "14:20"), ("wifi", "Wi-Fi changed to Home 5G, kept", "Ajay’s phone", "13:47"),
              ("upload", "4 files uploaded to Downloads", "Chrome on Windows", "11:05"), ("lock", "Locked by itself", "after 30 min", "10:32"),
              ("photo", "Screen picture saved", "Ajay’s phone", "10:07"), ("lock-open", "Unlocked with fingerprint", "Ajay’s phone", "10:02")],
    "girni": [("eye", "Screen viewed for 6 min", "Ajay’s phone", "14:11"), ("reload", "Service ollama restarted", "Ajay’s phone", "12:58"),
              ("download", "gate5-counts.csv downloaded", "Chrome on Windows", "11:21"), ("lock", "Locked by itself", "after 30 min", "10:32"),
              ("player-play", "pm2-docketrun started", "Chrome on Windows", "10:16"), ("lock-open", "Unlocked with passkey", "Chrome on Windows", "10:14")],
}


def figure(label: str, value: str, unit: str, lit: str, chart: str) -> str:
    return f'<div><dt>{label}</dt><dd><b>{value}</b><small>{unit}</small></dd>{lit}<div class="desk-only minute">{chart}</div></div>'


def card(pc: str, locked: bool = False) -> str:
    f = FIGURES[pc]
    quick = "".join(f'<button type="button" class="quick" aria-pressed="{str(on).lower()}">{icon(sign, 22)}<span>{title}</span></button>' for sign, title, on in QUICK[pc])
    lately = "".join(f'<li>{icon(sign, 18)}<span>{what}</span><small>{who}</small><time>{at}</time></li>' for sign, what, who, at in LATELY[pc])
    ram = f["ram"] / f["ram_of"] * 100
    sign, need = NEEDS[pc]
    top = max(max(f["down_60"]), 1) * 1.1
    return f"""<article class="pc" {scope(pc)}>
<header class="head">{mark(pc, 44, True)}<div class="names"><h1><a href="overview.html">{pc}</a></h1><p>{PCS[pc]['place']}<span class="ms">, {f['ms']} ms</span></p></div>{lock_chip("" if locked else "27 min")}</header>
<dl class="figures">
{figure("CPU", f'{f["cpu"]}', '%', lamps(f["cpu"], "CPU"), curve(f["cpu_60"], 100, 88, label="CPU, last minute"))}
{figure("Memory", f'{f["ram"]}', f'of {f["ram_of"]} GB', lamps(ram, "Memory"), curve(f["ram_60"], 100, 88, label="Memory, last minute"))}
<div class="net"><dt>Network, MB/s</dt><dd>{icon("arrow-down", 18, stroke=2.6)}<b>{f['down']}</b>{icon("arrow-up", 18, stroke=2.6)}<b>{f['up']}</b></dd>
<div class="phone-only">{curve(f["down_60"], top, 20, label="Network, last minute", end=False)}</div><div class="desk-only minute">{curve(f["down_60"], top, 88, f["up_60"], "Network, last minute")}</div></div>
</dl>
<div class="places">{button("Screen", "device-desktop", "own")}{button("Terminal", "terminal-2", "own")}{button("Files", "folder", "own")}</div>
<div class="switches">{quick}{round_button("dots", f"More for {pc}", cls="quick more")}</div>
<a class="need" href="overview.html">{icon(sign, 20)}{need}{icon("chevron-right", 18)}</a>
<section class="lately desk-only"><h2>Lately</h2><ul>{lately}</ul></section>
</article>"""


def inside(locked: str = "") -> str:
    """Home without the page around it; the unlock sheet lies over it."""
    return f"""<div class="app">{sidebar()}
<main class="main">{system_bar()}
<div class="title">{logo(30)}<h1>Your PCs</h1>{round_button("activity", "Activity")}{round_button("lock", "Lock everything")}</div>
<div class="pcs">{card("mercy", locked == "mercy")}{card("girni", locked == "girni")}</div>
<div class="reach"><button type="button" class="search">{icon("search", 22)}Search both PCs</button></div>
</main></div>"""


def build() -> dict[str, str]:
    return {"home": page("Docketrun Assist", inside(), "home")}
