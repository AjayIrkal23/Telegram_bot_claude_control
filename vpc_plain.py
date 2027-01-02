"""The status page of a PC without the app (ui-chat.md 3): its own figures and what would give it more."""
from __future__ import annotations

import time

from views import back, bar, button, esc, paired, tag, title


def status(pc: str, info: dict) -> tuple[str, list]:
    total, n = info["total_gb"], info["sessions"]
    used = total - info["free_gb"]
    figures = [f"RAM  {bar(used / max(total, 1))}  {used} of {total} GB", f"CPU  {bar(info['busy'] / 100)}  {info['busy']} %"]
    if info.get("disk_pct") is not None:
        figures.append(f"Disk {bar(info['disk_pct'] / 100)}  {info['disk_pct']} %")
    lines = [title(pc, "Status"), "<pre>" + "\n".join(figures) + "</pre>",
             "Sessions: " + ("could not be read" if n is None else f"{n} running" if n else "none")]
    if info.get("since"):
        lines.append(f"On since {time.strftime('%A %H:%M', time.localtime(info['since']))}")
    lines.append(f"The app is not set up on {esc(pc)}. At that PC: Set up Docketrun Assist.")
    return "\n".join(lines), paired([*back(pc, f"m:{tag(pc)}"), button("↻ Refresh", f"vs:{tag(pc)}")])
