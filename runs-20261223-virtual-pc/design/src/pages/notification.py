"""What arrives when the app is closed: on an Android phone, and on a computer with GNOME. The system draws the frame; ours are icon, badge, title, text."""
from kit import icon, page
from marks import switch

BADGE = f'<svg viewBox="0 0 96 96" aria-hidden="true">{switch("currentColor", small=True)}</svg>'
NOTES = [("mercy", "now", "A browser wants to control mercy: Chrome on Windows, the same network as your phone, 14:31.", "Lock everything"),
         ("mercy", "4 min", "Upgrade 12 packages has ended.", ""),
         ("girni", "11 min", "The disk /data is nearly full: 9 GB of 466 free.", "")]


def note(pc: str, when: str, text: str, action: str) -> str:
    act = f'<button type="button">{action}</button>' if action else ""
    return (f'<article class="note"><header><i>{BADGE}</i>Assist<time>{when}</time></header><div><h2>{pc}</h2><p>{text}</p></div>'
            f'<img src="../logo/final/{pc}-192.png" alt="">{act}</article>')


def build() -> dict[str, str]:
    signs = "".join(icon(n, 17, stroke=2.4) for n in ("antenna-bars-5", "wifi", "battery-3"))
    cards = "".join(note(*n) for n in NOTES)
    pc, _, text, action = NOTES[0]
    body = f"""<main class="lock phone-only"><div class="bar"><span>14:32</span>{BADGE}<span class="right">{signs}</span></div>
<div class="clock"><b>14:32</b><span>Wednesday, 23 December</span></div><section class="notes" aria-label="Notifications">{cards}</section></main>
<main class="desk desk-only"><img class="behind" src="../assets/desk-samsung.webp" alt="">
<article class="banner"><header><i>{BADGE}</i>Assist<time>now</time>{icon("x", 20)}</header><img src="../logo/final/{pc}-192.png" alt=""><div><h2>{pc}</h2><p>{text}</p></div><button type="button">{action}</button></article></main>"""
    return {"notification": page("A notification of Docketrun Assist", body, "notification")}
