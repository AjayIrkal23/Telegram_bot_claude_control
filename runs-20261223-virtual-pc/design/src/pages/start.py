"""The two moments in which the mark moves or rests: the start (the switch goes on when the first PC answers) and no answer (it stays off)."""
from kit import mark, page

BODY = "M13 12H53a36 36 0 0 1 0 72H13a6 6 0 0 1-6-6V18a6 6 0 0 1 6-6z"


def turning(state: str) -> str:
    """The hole is a circle in the colour of the ground, so that it can slide."""
    return f'<svg class="turning" data-state="{state}" viewBox="0 0 96 96" role="img" aria-label="Docketrun Assist"><path fill="currentColor" d="{BODY}"/><circle cx="53" cy="48" r="19"/></svg>'


def build() -> dict[str, str]:
    start = f'<main class="start">{turning("on")}</main>'
    offline = f"""<main class="silent">{turning("off")}<h1>mercy does not answer</h1>
<p>It may be off, at its disk password, or without a link. This page looks again every 10 seconds, and the chat in Telegram works meanwhile.</p>
<nav><a class="button" data-kind="primary" data-wide href="/">Try again</a><a class="button" data-wide href="https://pc-girni.docketrun.in/">{mark("girni", 26)}<span>Open girni’s page</span></a></nav></main>"""
    return {"start": page("Docketrun Assist", start, "start"), "offline": page("Docketrun Assist", offline, "start")}
