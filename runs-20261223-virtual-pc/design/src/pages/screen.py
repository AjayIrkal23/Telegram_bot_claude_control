"""The live screen. Phone: the picture on top, and all the room below it is the trackpad, where the thumb is. Computer: picture, monitors, keys."""
from kit import button, head, icon, lock_chip, page, round_button, scope, sidebar, system_bar

MONITORS = [("tcl", "TCL"), ("samsung", "Samsung"), ("lg", "LG")]
TOOLS = [("pointer", "Trackpad", False), ("keyboard", "Keyboard", False), ("clipboard", "Clipboard", False), ("headphones", "Listen", False), ("dots", "More", False)]
KEYS = ["Alt + Tab", "Super", "Ctrl + W", "Ctrl + Alt + T", "Ctrl + Alt + Del", "Print screen"]


def toggle(title: str, note: str, on: bool) -> str:
    return f'<button type="button" class="row" role="switch" aria-checked="{str(on).lower()}"><span>{title}<small>{note}</small></span><i class="toggle"></i></button>'


def build() -> dict[str, str]:
    return {"screen": view(False), "screen-zoom-phone": view(True)}


def view(zoom: bool) -> str:
    monitors = "".join(f'<button type="button"{" aria-current=true" if key == "samsung" else ""}><img class="desk-only" src="../assets/desk-{key}.webp" alt="">'
                       f'<span>{icon("device-desktop", 18)}{name}</span></button>' for key, name in MONITORS)
    tools = "".join(f'<button type="button">{icon(sign, 24)}{name}</button>' for sign, name, _ in TOOLS)
    small = '<span class="map" aria-hidden="true"><img src="../assets/desk-samsung.webp" alt=""><i></i></span>'
    keys = "".join(button(key) for key in KEYS)
    right = (f'<span class="goes desk-only">{icon("keyboard", 20)}Keyboard goes to mercy</span>{round_button("maximize", "Full screen", cls="onhead")}'
             f'<span class="desk-only">{lock_chip()}</span>')
    body = f"""<div class="app" data-rail>{sidebar("mercy", "screen")}
<main class="main" {scope("mercy")}>
<div class="band">{system_bar()}{head("mercy", "mercy", "Samsung, direct, 38 ms", right, back=True)}</div>
<div class="live">
<div class="stage">
<figure class="picture"{" data-zoom" if zoom else ""}><img src="../assets/desk-samsung.webp" alt="Live picture of mercy, monitor Samsung"><i class="pointer" aria-hidden="true"></i>{small if zoom else ""}</figure>
<nav class="monitors" aria-label="Monitors of mercy">{monitors}</nav>
<section class="pad phone-only" aria-label="Trackpad"><div class="touch"><p><b>Slide to move, tap to click</b>Two fingers scroll. Pinch makes the picture larger.</p></div>
<div class="clicks"><button type="button">Left</button><button type="button" aria-pressed="false">{icon("lock", 18)}Drag</button><button type="button">Right</button></div></section>
</div>
<aside class="panel desk-only">
<h2>Picture</h2><div class="segments" role="radiogroup" aria-label="Picture"><button type="button" role="radio" aria-checked="true">Auto</button><button type="button" role="radio" aria-checked="false">Sharp text</button><button type="button" role="radio" aria-checked="false">Smooth</button></div>
<h2>Keys that the browser keeps</h2><div class="keys">{keys}</div>
<h2>Clipboard</h2><div class="keys">{button("Paste there", "clipboard-text", "own")}{button("Copy here", "copy", "own")}</div>
<div class="rows">{toggle("Listen", "The sound of mercy, here", False)}{toggle("Relative mouse", "For games and 3D", False)}</div>
</aside>
</div>
<nav class="tools phone-only" aria-label="Tools">{tools}</nav>
</main></div>"""
    return page("Screen, mercy, Docketrun Assist", body, "screen")
