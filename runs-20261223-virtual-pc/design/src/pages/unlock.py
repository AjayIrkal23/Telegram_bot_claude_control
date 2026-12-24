"""Unlocking with the PIN. The keypad is the plainest place for the idea: round keys open mercy, square keys open girni."""
from home import inside
from kit import button, icon, mark, page, round_button, scope

SECOND = {"mercy": ("fingerprint", "Use fingerprint"), "girni": ("fingerprint", "Use fingerprint")}


def sheet(pc: str, typed: int, wrong: str = "") -> str:
    keys = "".join(f'<button type="button">{n}</button>' for n in range(1, 10))
    sign, label = SECOND[pc]
    says = f'<p class="wrong" role="alert">{icon("alert-triangle", 20)}{wrong}</p>' if wrong else ""
    dots = "<i></i>" * typed if not wrong else ""
    return f"""<div class="scrim"></div>
<section class="sheet" role="dialog" aria-modal="true" aria-labelledby="who" {scope(pc)}>
<header class="head">{mark(pc, 44, True)}<div class="names"><h1 id="who">Unlock {pc}</h1><p>{"Your home desktop" if pc == "mercy" else "The shared office server"}</p></div>{round_button("x", "Close", cls="onhead")}</header>
<div class="typed" aria-label="{typed} characters typed">{says or dots}</div>
<div class="pad">{keys}<button type="button" class="quiet">abc</button><button type="button">0</button><button type="button" class="quiet" aria-label="Delete the last">{icon("backspace", 28)}</button></div>
<div class="open">{round_button(sign, label, size=28)}{button("Unlock", "", "primary")}</div>
</section>"""


def build() -> dict[str, str]:
    def over(pc: str, typed: int, wrong: str = "") -> str:
        body = f'<div inert>{inside(pc)}</div>{sheet(pc, typed, wrong)}'
        return page(f"Unlock {pc}, Docketrun Assist", body, "home", "unlock").replace('css/home.css">', 'css/home.css">\n<link rel="stylesheet" href="css/unlock.css">')
    return {"unlock-mercy": over("mercy", 4), "unlock-girni": over("girni", 4), "unlock-wrong": over("mercy", 0, "That was not the PIN. 3 tries left.")}
