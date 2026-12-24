"""A terminal. Phone: output, one line to type in, two rows of keys that a phone keyboard lacks. Computer: the list beside it."""
from kit import button, head, icon, lock_chip, page, round_button, scope, sidebar, system_bar

AT = "<b>mercy</b>:<i>~/assist</i>$ "
LINES = f"""{AT}git pull
remote: Counting objects: 12, done.
Updating 5d17a02..9c1f4ab
Fast-forward
 vpc/web/src/styles/tokens.css <d>|</d> 34 <g>++++++</g><r>---</r>
 vpc/web/public/icons/icon.svg <d>|</d> 10 <g>++</g><r>--</r>
 2 files changed, 31 insertions, 13 deletions
{AT}git status -s
 <r>M</r> vpc/web/src/styles/tokens.css
 <r>M</r> vpc/web/src/core/shell/shell.module.css
<g>??</g> vpc/web/public/icons/favicon.svg
{AT}.venv/bin/python -m pytest -q
.................................... [ 31%]
.................................... [ 62%]
.................................... [ 94%]
.......                              [100%]
<g>115 passed</g> in 9.42s
{AT}npm --prefix web run build

> vpc-web@1.0.0 build
> tsc --noEmit && vite build

<c>vite v8.4.5</c> building for production...
<g>✓</g> 412 modules transformed.
dist/index.html              <d>  1.12 kB</d>
dist/assets/main.css         <d> 41.60 kB</d>
dist/assets/main.js          <d>318.44 kB</d>
<g>✓ built in 1.84s</g>
{AT}<u> </u>"""
SESSIONS = [("build", "zsh", "~/assist", "in use, 12 min", True, False), ("claude", "claude", "~/CODE_FILES/face_detect", "running, 1 h 40", False, False),
            ("journalctl", "bash", "/var/log", "idle, 2 h", False, True), ("export", "ended with 0", "~/NVR-Exports", "ended 11:21", False, False)]
KEYS = ["Esc", "Tab", "Ctrl", "Alt", "|", "/", "~", "-", ("clipboard-text", "Paste"), ("arrow-left", "Left"), ("arrow-down", "Down"), ("arrow-up", "Up"), ("arrow-right", "Right"), ("dots", "More keys")]


def key(one) -> str:
    if isinstance(one, tuple):
        return f'<button type="button" aria-label="{one[1]}">{icon(one[0], 21, stroke=2.2)}</button>'
    latched = ' aria-pressed="true"' if one == "Ctrl" else ""
    return f'<button type="button"{latched}>{one}</button>'


def session(name: str, runs: str, folder: str, state: str, here: bool, root: bool) -> str:
    tag = '<em>root</em>' if root else ""
    return (f'<li{" data-root" if root else ""}><button type="button"{" aria-current=true" if here else ""}><span><b>{name}</b>{tag}</span><code>{folder}</code>'
            f'<small>{state}</small></button></li>')


def build() -> dict[str, str]:
    right = round_button("history", "Earlier output", cls="onhead") + round_button("dots", "More: rename, copy, text size, close", cls="onhead") + f'<span class="desk-only">{lock_chip()}</span>'
    body = f"""<div class="app" data-rail>{sidebar("mercy", "terminal")}
<main class="main" {scope("mercy")}>
<div class="band">{system_bar()}{head("mercy", "build", "mercy, <code>~/assist</code>", right, back=True)}</div>
<div class="work">
<aside class="list desk-only"><h2>4 terminals on mercy</h2><ul>{"".join(session(*s) for s in SESSIONS)}</ul>
<div class="new">{button("New terminal", "plus", "primary")}{button("As root", "shield", "")}</div></aside>
<pre class="term" role="log" aria-label="Terminal build on mercy" tabindex="0"><span>{LINES}</span></pre>
</div>
<div class="input phone-only"><div class="typing"><label class="vh" for="line">Command</label><input id="line" value="git diff --stat" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="send">
<button type="button" class="send" aria-label="Send">{icon("corner-down-left", 22, stroke=2.4)}</button></div>
<div class="caps">{"".join(key(k) for k in KEYS)}</div></div>
</main></div>"""
    return {"terminal": page("build, mercy, Docketrun Assist", body, "terminal")}
