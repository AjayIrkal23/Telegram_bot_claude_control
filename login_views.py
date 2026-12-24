"""The pages of the two logins of a PC: Claude (`account.py` does the work there) and GitHub (`github.py`)."""
from __future__ import annotations

from account import LOGGED_OUT
from views import back, bold, button, code, copy, esc, link, quote, tag, title, when

GITHUB_PAGE = "https://github.com/login/device"
CLAUDE, GITHUB = "Claude login", "GitHub"


def account(pc: str, who: str) -> tuple[str, list]:
    t, here = tag(pc), who != LOGGED_OUT
    email, _, plan = who.partition(" (")
    state = f"● Logged in{f' ({esc(plan)}' if plan else ''}\n{code(email)}" if here else "○ Not logged in to Claude."
    again = button("Switch account" if here else "Log in", f"al:{t}", None if here else "primary")
    return f"{title(pc, CLAUDE)}\n{state}", [[again], back(pc, f"m:{t}")]


def email_step(pc: str, wrong: bool = False) -> tuple[str, list]:
    head = "✕ That is not an email address.\n" if wrong else ""
    text = f"{title(pc, CLAUDE)}\n{head}Type the account's email. The current login stays until the new one works."
    return text, [[button("Cancel", f"a:{tag(pc)}")]]


def getting_link(pc: str, email: str) -> tuple[str, list]:
    return f"{title(pc, CLAUDE)}\n◐ Getting the sign-in link for {code(email)}…", [[button("Cancel", f"a:{tag(pc)}")]]


def code_step(pc: str, email: str, url: str, wrong: bool = False) -> tuple[str, list]:
    steps = ("✕ That is not the code from the page. Paste it as one message." if wrong else
             "1. Open the sign-in page, in a private tab if that browser has another account.\n"
             f"2. Log in as {code(email)} with the code Claude mails you, then tap Authorize.\n"
             "3. Send me the code that the page shows.")
    rows = [[link("Open the sign-in page", url, "primary")]] if url else []
    return f"{title(pc, CLAUDE)}\n{steps}", [*rows, [button("Cancel", f"a:{tag(pc)}")]]


def checking(pc: str) -> tuple[str, list]:
    return f"{title(pc, CLAUDE)}\n◐ Checking the code…", [back(pc, f"m:{tag(pc)}")]


def logged_in(pc: str, screen: str, old: int, at: int) -> tuple[str, list]:
    """`old` sessions were running when the login changed, at the time `at` of that PC: they keep the old account."""
    t = tag(pc)
    text = f"{title(pc, CLAUDE)}\n✓ Logged in." + (f"\n{quote(screen)}" if screen.strip() else "")
    rows = []
    if old:
        text += f"\n{old} running session{' still uses' if old == 1 else 's still use'} the old account."
        rows.append([button("Stop that session" if old == 1 else f"Stop those {old} sessions", f"sq:{t}:{at}")])
    return text, [*rows, back(pc, f"m:{t}")]


def login_stands(pc: str, result: str, screen: str) -> tuple[str, list]:
    """A code that did not log in: "pending" (claude still waits), "failed" or "gone"."""
    t = tag(pc)
    line = {"pending": "◐ Claude is still busy with it. Send the code again.", "failed": "✕ Login failed. Nothing was changed.",
            "gone": "○ This login is over: it has ended, or a newer one took its place."}[result]
    text = f"{title(pc, CLAUDE)}\n{line}" + (f"\n{quote(screen)}" if screen.strip() and result != "gone" else "")
    if result == "pending":
        return text, [[button("Cancel", f"a:{t}")]]
    return text, [[button("Start again", f"al:{t}", "primary")], back(pc, f"m:{t}")]


def no_link(pc: str, screen: str) -> tuple[str, list]:
    t = tag(pc)
    return (f"{title(pc, CLAUDE)}\n✕ Claude printed no sign-in link.\n{quote(screen or 'Its screen is empty.')}",
            [[button("↻ Try again", f"al:{t}", "primary")], back(pc, f"m:{t}")])


def ask_old(pc: str, at: int) -> tuple[str, list]:
    t = tag(pc)
    return (f"{title(pc, CLAUDE)}\nStop the sessions that still use the old account? Their chats end.",
            [[button("Stop them", f"so:{t}:{at}", "danger")], [button("Keep them", f"m:{t}")]])


def stopping_old(pc: str) -> tuple[str, list]:
    return f"{title(pc, CLAUDE)}\n◐ Stopping the old sessions… it can take a minute.", [back(pc, f"m:{tag(pc)}")]


def stopped_old(pc: str, stopped: int) -> tuple[str, list]:
    t = tag(pc)
    text = (f"{title(pc, CLAUDE)}\n✓ Stopped {stopped} session{'' if stopped == 1 else 's'} of the old account. "
            "Resume a chat from its project to go on with the new one.")
    return text, [[button("Projects", f"l:{t}:0", "primary")], back(pc, f"m:{t}")]


def github(pc: str, user: str | None) -> tuple[str, list]:
    """`user`: the account, "" for none that GitHub accepts, None when GitHub did not answer."""
    t = tag(pc)
    if user:
        state, row = f"● Logged in as {code(user)}", [button("Log in again", f"gl:{t}")]
    elif user == "":
        state, row = "○ Not logged in to GitHub.", [button("Log in", f"gl:{t}", "primary")]
    else:
        state, row = "○ GitHub did not answer.", [button("↻ Try again", f"g:{t}", "primary"), button("Log in", f"gl:{t}")]
    return f"{title(pc, GITHUB)}\n{state}", [row, back(pc, f"m:{t}")]


def github_asking(pc: str) -> tuple[str, list]:
    return f"{title(pc, GITHUB)}\n◐ Asking GitHub for a code…", [back(pc, f"m:{tag(pc)}")]


def github_code(pc: str, one_time: str, until: float) -> tuple[str, list]:
    text = (f"{title(pc, GITHUB)}\nEnter this code on GitHub, on any device:\n<pre>{esc(one_time)}</pre>\n"
            f"It runs out {when(until, 'r', 'in 15 minutes')}. This page changes when you have entered it.")
    return text, [[copy("Copy code", one_time), link("Open GitHub", GITHUB_PAGE)], back(pc, f"m:{tag(pc)}")]


def github_no_code(pc: str, screen: str) -> tuple[str, list]:
    t = tag(pc)
    return (f"{title(pc, GITHUB)}\n✕ gh printed no code.\n{quote(screen or 'Its screen is empty.')}",
            [[button("↻ Try again", f"gl:{t}", "primary")], back(pc, f"m:{t}")])


def github_note(pc: str, state: str, user: str | None) -> str:
    """How a login with a code ended, for the message beside the panel."""
    return {"ok": f"✓ {bold(pc)} is logged in to GitHub as {code(user or 'your account')}.",
            "pending": f"○ The GitHub code for {bold(pc)} ran out before it was entered.",
            "failed": f"✕ The GitHub login on {bold(pc)} did not work."}[state]


def github_done(pc: str, state: str, user: str | None, screen: str) -> tuple[str, list]:
    """How it ended, on the page: the title says which PC already."""
    t = tag(pc)
    line = {"ok": f"✓ Logged in as {code(user or 'your account')}", "pending": "○ The code ran out before it was entered.",
            "gone": "○ A newer code took its place.", "failed": "✕ The login did not work."}[state]
    text = f"{title(pc, GITHUB)}\n{line}" + (f"\n{quote(screen)}" if state == "failed" and screen else "")
    rows = [] if state == "ok" else [[button("New code", f"gl:{t}", "primary")]]
    return text, [*rows, back(pc, f"m:{t}")]
