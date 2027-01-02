"""The pages of Docketrun Assist in the panel: pure functions of what the app of a PC answered (ui-chat.md 2).

`mark` in the data of a button that changes a PC is made with the question (marks.py): it says yes once, for 60 s."""
from __future__ import annotations

from views import LABEL, ago,back, bar, bold, button, card, code, cut, esc, pager, paired, some, tag, title, web, when

DEVICES = 8  # devices on one page
MOST = 40  # PCs in one answer to Lock everything: another PC can make names up, and Telegram refuses what is too long


def _seen(ts: float) -> str:
    short = ago(ts)
    return when(ts, "r", "just now" if short == "now" else f"{short} ago")


def _rate(per_second: float) -> str:
    value, units = float(per_second), ["B", "KB", "MB", "GB"]
    while value >= 999.5 and len(units) > 1:
        value /= 1024
        units.pop(0)
    return f"{value:.1f} {units[0]}/s" if units[0] != "B" and value < 99.95 else f"{round(value)} {units[0]}/s"


def _mbit(value: float | None) -> str:
    return "—" if value is None else f"{value:g}"


def _figures(s: dict) -> list[str]:
    """RAM, CPU and disk as gauges, then temperature and rates. A figure that the PC could not read is left out."""
    lines = []
    cpu, used, total, disk = (s.get(key) for key in ("cpu", "ram_used", "ram_total", "disk_pct"))
    if used is not None and total:
        lines.append(f"RAM  {bar(used / total)}  {used} of {total} GB")
    if cpu is not None:
        lines.append(f"CPU  {bar(cpu / 100)}  {cpu} %")
    if disk is not None:
        lines.append(f"Disk {bar(disk / 100)}  {disk} %")
    more = [f"{s['temp_c']} °C"] if s.get("temp_c") is not None else []
    if s.get("rx_bps") is not None and s.get("tx_bps") is not None:
        more.append(f"↓ {_rate(s['rx_bps'])}  ↑ {_rate(s['tx_bps'])}")
    return lines + (["   ".join(more)] if more else [])


def _state(pc: str, s: dict) -> str:
    if not s.get("on"):
        return f"○ Assist off. {code('sudo vpc on')} at {esc(pc)}, or by a Claude session there, turns it on."
    if not s.get("links"):
        return f"○ Assist on, but without a link to the server: the app does not reach {esc(pc)} now."
    return f"● Assist on · browser door {'open' if s.get('browser_door') else 'closed'}"


def status(pc: str, s: dict) -> tuple[str, list]:
    t, lines = tag(pc), [title(pc, "Status"), _state(pc, s)]
    if figures := _figures(s):
        lines.append("<pre>" + "\n".join(figures) + "</pre>")
    if speed := s.get("speed"):
        lines.append(f"Speed ↓{_mbit(speed.get('down_mbps'))} ↑{_mbit(speed.get('up_mbps'))} Mbit/s, {_seen(speed.get('time') or 0)}")
    watching = [f"{esc(v['label'])} ({', '.join(kind for kind in ('screen', 'terminal') if v.get(kind))})"
                for v in s.get("viewers") or [] if v.get("screen") or v.get("terminal")]
    if watching:
        lines.append(f"Watching now: {', '.join(watching[:5])}")
    rows = [[button("Speed test", f"vq:{t}"), button("Paired devices", f"vd:{t}")]]
    if s.get("on") and s.get("links"):
        rows.append([button("Files", f"fl:{t}")])
    rows.append([button("Lock everything", f"vl:{t}")])
    if s.get("on"):
        rows.append([button("Turn off Docketrun Assist", f"vo:{t}")])
    return "\n".join(lines), [*rows, *paired([*back(pc, f"m:{t}"), button("↻ Refresh", f"vs:{t}")])]


def failed(pc: str, why: str, retry: str, where: str = "Status") -> tuple[str, list]:
    return f"{title(pc, where)}\n✕ {esc(why[:600])}", [[button("↻ Try again", retry, "primary")], back(pc, f"m:{tag(pc)}")]


def not_done(pc: str, label: str, why: str) -> str:
    """Beside the panel, when he has moved on since he tapped `label`."""
    return f"{title(pc)}\n✕ “{esc(label)}” did not go through. {esc(why[:300])}"


# the speed test

def testing(pc: str) -> tuple[str, list]:
    return f"{title(pc, 'Speed test')}\n◐ Testing {esc(pc)}'s line, about 25 s", [back("Status", f"vs:{tag(pc)}")]


def ask_speed(pc: str, megabytes: int, mark: str) -> tuple[str, list]:
    t, used = tag(pc), f"about {megabytes} MB" if megabytes else "a few hundred MB"
    text = f"{title(pc, 'Speed test')}\nOthers work on {esc(pc)} too. A test uses {used} of the line and fills it for 20 s."
    return text, [[button("Run it", f"vr:{t}:{mark}", "primary")], [button("Not now", f"vs:{t}")]]


def speed_result(pc: str, r: dict) -> tuple[str, list]:
    t, lines = tag(pc), [title(pc, "Speed test"), f"✓ ↓{_mbit(r.get('down_mbps'))} ↑{_mbit(r.get('up_mbps'))} Mbit/s"]
    if r.get("idle_ms") is not None:
        lost = f", {r['loss_pct']:g} % lost" if r.get("loss_pct") is not None else ""
        lines.append(f"Ping {r['idle_ms']:g} ms{lost}.")
    if used := (r.get("bytes_down") or 0) + (r.get("bytes_up") or 0):
        lines.append(f"Used {round(used / 1e6)} MB.")
    return "\n".join(lines), [[*back("Status", f"vs:{t}"), button("↻ Test again", f"vq:{t}")]]


# paired devices

def apart(device: dict, listed: list[dict], short: bool = False) -> str:
    """The label of a device; two with the same label carry their door and when each was used last. `short`: for a button."""
    if sum(d.get("label") == device.get("label") for d in listed) < 2:
        return device["label"]
    door, age = "Telegram" if device.get("door") == "tg" else "browser", ago(device.get("last_used") or 0)
    if short:                                       # the label gives way, never what tells the two apart
        end = f" · {door} {age}"
        return cut(device["label"], LABEL - len("Remove ") - len(end)) + end
    return f"{device['label']} · {door} · {age if age == 'now' else f'{age} ago'}"


def devices(pc: str, found: dict, page_url: str | None, page: int = 0) -> tuple[str, list]:
    """`page_url`: the app of this PC itself, offered for one that is not the listener's own."""
    t, listed, door = tag(pc), found.get("rows") or [], found.get("browser_door")
    pages = max(1, -(-len(listed) // DEVICES))
    page %= pages
    shown = listed[page * DEVICES:(page + 1) * DEVICES]
    lines = [title(pc, "Paired devices")]
    for d in shown:
        browser = d.get("browser") if d.get("browser") != d["label"] else None         # many are called by their browser: once is enough
        where = "Telegram" if d.get("door") == "tg" else esc(browser or "browser")
        lines.append(f"{esc(d['label'])} · {where} · {_seen(d.get('last_used') or 0)}")
    if not listed:
        lines.append("○ No device is paired.")
    if not door:
        lines.append("○ The browser door is closed.")
    rows = [[button(f"Remove {apart(d, listed, short=True)}", f"vx:{t}:{d['id']}")] for d in shown]
    rows += pager(lambda n: f"vdp:{t}:{n}", page, pages)
    if any(d.get("door") == "web" for d in listed):
        rows.append([button("Remove all browsers", f"vb:{t}")])
    if door:
        rows.append([button("Close the browser door", f"vc:{t}")])
    if page_url:
        rows.append([web(f"Open {pc}'s page", page_url)])
    return "\n".join(lines), [*rows, [*back("Status", f"vs:{t}"), button("↻ Refresh", f"vd:{t}")]]


# what asks first

def _question(pc: str, where: str, text: str, yes: str, data: str, no: str, keep: str) -> tuple[str, list]:
    """The button that does it is red and on a row of its own; the one below goes back."""
    return f"{title(pc, where)}\n{text}", [[button(yes, data, "danger")], [button(no, keep)]]


def ask_remove(pc: str, device: dict, mark: str, name: str = "") -> tuple[str, list]:
    """`name`: how the device is told from another one with the same label."""
    t = tag(pc)
    text = f"Remove {esc(name or device['label'])} from {esc(pc)}? It has to be connected again with a code from the PC."
    return _question(pc, "Paired devices", text, "Remove it", f"vy:{t}:{device['id']}:{mark}", "Keep it", f"vd:{t}")


def ask_browsers(pc: str, mark: str) -> tuple[str, list]:
    t = tag(pc)
    text = f"Remove all browsers from {esc(pc)}? Each has to be connected again with a code from the PC."
    return _question(pc, "Paired devices", text, "Remove them", f"vbd:{t}:{mark}", "Keep them", f"vd:{t}")


def ask_door(pc: str, mark: str) -> tuple[str, list]:
    t = tag(pc)
    text = f"Close the browser door on {esc(pc)}? Every browser is out, also one that is connected now. You open it again in the app."
    return _question(pc, "Paired devices", text, "Close it", f"vcd:{t}:{mark}", "Keep it open", f"vd:{t}")


def ask_lock(pc: str, pcs: int, mark: str) -> tuple[str, list]:
    t, where = tag(pc), esc(pc) if pcs == 1 else "all your PCs"
    text = f"Lock everything on {where}? Screens and terminal views end and need the PIN again. Programs go on running."
    return _question(pc, "Lock everything", text, "Lock everything", f"vk:{t}:{mark}", "Not now", f"vs:{t}")


def ask_off(pc: str, other: str | None, mark: str) -> tuple[str, list]:
    """`other`: a PC whose own page takes over, when the one that is turned off serves it now."""
    t, name = tag(pc), esc(pc)
    text = (f"Turn Docketrun Assist off on {name}? The app no longer reaches {name}; {name} itself, its terminals, Claude and this chat go on. "
            f"Only {code('sudo vpc on')} at the PC, or by a Claude session there, turns it on again.")
    if other:
        text += f" {esc(other)} then opens on its own page, which the buttons here lead to."
    return _question(pc, "Status", text, "Turn it off", f"vz:{t}:{mark}", "Keep it on", f"vs:{t}")


def off_done(pc: str) -> tuple[str, list]:
    text = f"{title(pc, 'Status')}\n○ Docketrun Assist is off on {esc(pc)}. {code('sudo vpc on')} there turns it on again."
    return text, [back(pc, f"m:{tag(pc)}")]


def locking(pc: str) -> tuple[str, list]:
    return f"{title(pc, 'Lock everything')}\n◐ Locking…", [back(pc, f"m:{tag(pc)}")]


def still_open(unsure: list[str], missed: list[str]) -> list[str]:
    """Who is perhaps not locked, each group a sentence: who answered without confirming it, who was not reached. It names those with a button."""
    groups = ("Not confirmed", unsure, max(1, MOST - len(missed))), ("Not reached from here", missed, MOST)
    return [f"{words}: {some(names, most)}." for words, names, most in groups if names]


def locked(pc: str, done: list[str], unsure: list[str], missed: list[str], other_bot: list[str], trouble: list[str], mark: str) -> tuple[str, list]:
    """The groups of Lock everything (contracts 26.6): who is locked, who did not confirm it and who was not reached."""
    t, lines, away = tag(pc), [title(pc, "Lock everything")], [esc(line) for line in still_open(unsure, missed)]
    if done:
        lines.append(" ".join([f"✓ Locked: {esc(some(done, MOST))}.", *away]))
    elif away or other_bot or trouble:
        lines += ["✕ Nothing was locked.", *away]
    else:
        lines.append("○ No PC has Docketrun Assist.")
    lines += [f"{esc(name)} uses another bot: send /lock there." for name in other_bot]
    lines += [f"✕ {esc(why[:300])}" for why in trouble]
    rows = [[button(f"Lock {name}", f"vpc:lock:{tag(name)}", None if trouble else "primary")] for name in (*missed, *unsure)[:MOST]]
    rows += [[button("↻ Try again", f"vk:{t}:{mark}", "primary")]] if trouble else []
    return "\n".join(lines), [*rows, back("Status", f"vs:{t}") if done else back(pc, f"m:{t}")]


# all PCs (/status)

def overview_waiting() -> tuple[str, list]:
    return f"{bold('Status')}\n◐ Asking your PCs…", [back("PCs", "h")]


def overview(found: list[tuple]) -> tuple[str, list]:
    """(name, answer) of every PC: the status of its app (this PC), its card over the peer link (another one), None without Docketrun
    Assist, False when it is not reached from here, or the sentence of what went wrong."""
    blocks, keys = [bold("Status")], []
    for name, got in found:
        if got is None:
            blocks.append(f"○ {bold(name)}: no Docketrun Assist there.")
            continue
        if isinstance(got, str):
            blocks.append(f"✕ {bold(name)}: {esc(got.removeprefix(f'{name} ')[:300])}")      # "lab did not answer in time." has the name already
            continue
        keys.append(button(name, f"vs:{tag(name)}"))
        if got is False:
            blocks.append(f"○ {bold(name)}: not reached from here")
        elif "on" not in got:
            blocks.append(card(name, got))
        else:
            state = "off" if not got.get("on") else "on" if got.get("links") else "on, without a link"
            line = []           # RAM, CPU, Disk: as on the page of one PC
            if got.get("ram_used") is not None and got.get("ram_total"):
                line.append(f"RAM {got['ram_used']} of {got['ram_total']} GB")
            if got.get("cpu") is not None:
                line.append(f"CPU {got['cpu']} %")
            if got.get("disk_pct") is not None:
                line.append(f"Disk {got['disk_pct']} %")
            blocks.append("\n".join([f"{'●' if state == 'on' else '○'} {bold(name)} {state}", *([" · ".join(line)] if line else [])]))
    return "\n\n".join(blocks), [*paired(keys), [button("‹ PCs", "h"), button("↻ Refresh", "va")]]


