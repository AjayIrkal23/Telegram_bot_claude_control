"""Overview of one PC: what needs him first, then the switches, then the figures. On a computer the last minute stands in full."""
from data import FIGURES
from kit import PCS, curve, head, icon, lamps, lock_chip, mark, other, page, scope, sidebar, system_bar, tabbar

SWITCHES = [("wifi", "Wi-Fi", "Home 5G", True, True), ("bluetooth", "Bluetooth", "MX Keys", True, True), ("volume", "Sound", "62 %", True, True),
            ("moon", "Night light", "until 06:00", True, False), ("bell-off", "Do not disturb", "", False, False), ("bolt", "Power", "Balanced", False, True),
            ("device-desktop-off", "Screens off", "", False, False), ("lock", "Lock", "", False, False)]
CORES = [18, 9, 31, 7, 12, 5, 22, 11, 8, 14, 6, 3, 17, 9, 12, 8]
TOP = [("chrome", 8, "2.9"), ("claude", 3, "1.4"), ("code", 2, "1.8"), ("gnome-shell", 1, "0.6"), ("node", 1, "0.9"), ("pipewire", 1, "0.1")]


def switch(sign: str, title: str, value: str, on: bool, more: bool) -> str:
    small = f"<small>{value}</small>" if value else ""
    way = f'<button type="button" class="into" aria-label="{title}, all settings">{icon("chevron-right", 18)}</button>' if more else ""
    if title == "Sound":
        return (f'<div class="switch sound" style="--v:62"><button type="button" aria-label="Mute">{icon(sign, 22)}</button>'
                f'<label><span class="vh">Sound</span><input type="range" min="0" max="100" value="62"></label><b>62 %</b>{way}</div>')
    return f'<div class="switch" data-on="{str(on).lower()}"><button type="button" aria-pressed="{str(on).lower()}">{icon(sign, 22)}<span>{title}{small}</span></button>{way}</div>'


def tile(area: str, label: str, value: str, unit: str, extra: str, chart: str, note: str = "") -> str:
    return (f'<button type="button" class="tile" style="grid-area:{area}"><span class="label">{label}<small>{note}</small></span>'
            f'<span class="value">{value}<small>{unit}</small></span>{extra}{chart}</button>')


def build() -> dict[str, str]:
    f = FIGURES["mercy"]
    cores = "".join(f'<i style="--h:{v}"></i>' for v in CORES)
    axis = '<span class="axis desk-only"><i>60 s ago</i><i>now</i></span>'
    rows = "".join(f"<li><span>{name}</span><b>{cpu} %</b><small>{ram} GB</small></li>" for name, cpu, ram in TOP)
    top = 5
    tiles = "".join((
        tile("cpu", "CPU", "12", "%", lamps(12, "CPU"), f'<span class="desk-only wide">{curve(f["cpu_60"], 50, 118, label="CPU, last minute", limit="50 %")}{axis}<span class="cores" role="img" aria-label="16 cores">{cores}</span></span>', "41 °C"),
        tile("ram", "Memory", "14", "of 30 GB", lamps(47, "Memory"), "", "swap 0.4"),
        tile("net", "Network", f'{icon("arrow-down", 20, stroke=2.6)}2.1 {icon("arrow-up", 20, stroke=2.6)}0.3', "MB/s",
             f'<span class="phone-only">{curve(f["down_60"], top, 16, label="Network, last minute", end=False)}</span>',
             f'<span class="desk-only wide">{curve(f["down_60"], top, 118, f["up_60"], "Network, last minute", limit="5 MB/s")}{axis}</span>'),
        tile("gpu", "Graphics", "3", "%", lamps(3, "Graphics"), "", "0.8 GB"),
        tile("disk", "Disk", "61", "% of 1.8 TB", lamps(61, "Disk"), "", ""),
    ))
    body = f"""<div class="app">{sidebar("mercy", "overview")}
<main class="main" {scope("mercy")}>
<div class="band">{system_bar()}{head("mercy", "mercy", f"{PCS['mercy']['place']}<span class='ms'>, {f['ms']} ms</span>", lock_chip() + f'<span class="phone-only">{other("mercy")}</span>')}</div>
<div class="scroll"><div class="over">
<a class="verdict" href="#updates"><span>147 updates are waiting</span><small>18 of them for security</small>{icon("chevron-right", 22)}</a>
<div class="grid">{"".join(switch(*s) for s in SWITCHES)}</div>
<div class="tiles">{tiles}
<section class="tile top" style="grid-area:top"><h2 class="label">Busiest programs</h2><ul>{rows}</ul></section></div>
<a class="claude" href="#claude">{icon("message-circle", 22)}<span>2 Claude sessions are running</span><small>Open them in the chat</small>{icon("chevron-right", 20)}</a>
</div></div>
{tabbar("mercy", "overview")}
</main></div>"""
    return {"overview": page("mercy, Docketrun Assist", body, "overview")}
