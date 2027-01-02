"""What only he can see (tests.md 4), asked one thing after the other; his answers go into this PC's column of the table.

    VPC_REAL_PC=girni vpc/.venv/bin/python vpc/tests/real/with_him.py [--list]

It never asks for a PIN, a password or a code. A line is works, fails or not checked, and the last two ask why."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from vpc.tests.real import book  # noqa: E402

# (name, what he does, the rows of the table that it shows)
ITEMS = (
    # on this PC itself, after his PIN: about ten minutes, nothing that disturbs a colleague
    ("unlock", "Set your PIN on the setup page (type it there and in the app only), then unlock the app with it.",
     ("auth.pin.set",)),
    ("terminal", "Open a terminal as yourself and run id.", ("term.new", "term.attach")),
    ("root_terminal", "Open a terminal as root and run id.", ("term.root.new", "term.root.attach")),
    ("screen", "Open the screen of each monitor.", ("screen.open", "page.screen")),
    ("files", "Send one file up and fetch one file down.", ("files.upload", "files.download")),
    ("keep", "Bluetooth with nothing connected: off and Keep, on, off again without Keep. It comes back by itself.",
     ("bt.power", "change.keep")),
    ("lock_all", "Send /lock in the Telegram chat and press Lock everything: the app asks for the PIN again.",
     ("vpc.lock_all",)),
    ("notification", "Send the test notification to your phone.", ("push.test",)),
    ("web_login", "If you want the login with name and password: set it up and sign in with it.", ("vpc.login.set",)),
    # setup, one bot, several PCs
    ("setup_page", "The setup page of this PC, as you see it.", ("setup.page",)),
    ("bot", "In Telegram: the bot's card, its commands, the menu button and its picture.", ()),
    ("bot_restart", "After a restart of the bot, tap an old button.", ()),
    ("second_pc", "With a second PC: tap from one to the other, switch one off, the list on both, a new token.",
     ("join.token",)),
    # phone, Telegram Desktop or Web, plain Chrome
    ("pairing", "Pair a phone, a computer and plain Chrome.", ("vpc.pair.code",)),
    ("fingerprint", "Unlock with the fingerprint.", ()),
    ("typing", "Type in a terminal from the phone and from the computer.", ("term.paste",)),
    ("monitors", "The three monitors of the large PC, one and all at once.", ("screen.open",)),
    ("touchpad", "Move and click with the finger as on a touchpad: does it feel right?", ()),
    ("clipboard", "Copy on one side, paste on the other, both ways.", ("clip.get", "clip.set")),
    ("sound", "Listen to the PC from the phone.", ()),
    ("network", "At the PC: set a new DNS server and do not tap Keep (it goes back), then again and Keep.",
     ("net.dns.set", "change.keep_root")),
    ("wifi_off", "Switch Wi-Fi off for one minute.", ("net.wifi.off_for",)),
    ("bluetooth_pair", "Pair a Bluetooth device from the app.", ("bt.pair",)),
    ("deskflow", "The screen while the mouse and keyboard are on the laptop.", ()),
    ("own_page", "This PC's own page, without Telegram.", ()),
    ("colleague", "This PC's screen while a colleague sits there: what he sees.", ()),
    # the app of its own on his phone
    ("install", "Install the app from its button (iPhone: by hand); the icon and the three shortcuts.", ()),
    ("still_connected", "The phone that was connected in Chrome is still connected in the installed app.", ()),
    ("push_closed", "Test notification with the app closed and the screen locked: sound, picture, button.",
     ("push.test",)),
    ("push_tap", "A tap on it opens the right page after the phone's unlock and the app's.", ()),
    ("push_lock", "Lock everything from the notification.", ("vpc.lock_all",)),
    ("pocket", "A job of a minute with the phone in the pocket: does the battery saving hold it back?", ()),
    ("quiet_hours", "Quiet hours.", ("push.set",)),
    ("offline", "With the large PC off: the offline page and the way to the other PC's page.", ()),
    ("never_both", "A message is loud on the phone or in the chat, never both.", ()),
    ("new_release", "After the next release, a phone that had the app open shows the dialog.", ()),
    # the editor, the terminal and the web login with his browsers
    ("selecting", "In the editor on the phone, select with the finger and the handles.", ()),
    ("typescript", "Ten lines of TypeScript with the phone's own keyboard.", ()),
    ("save_beside", "Save while Claude writes the same file.", ("code.save",)),
    ("claude", "A quarter of an hour of Claude Code in a terminal: Shift+Tab, Esc, a question, a long paste, a turn.",
     ("claude.open",)),
    ("thumb", "The edge of the mouse area under your thumb.", ()),
    ("passwords", "The password managers of Chrome and the phone offer to keep the login and fill it in the next time.",
     ()),
    ("signed_in", "The installed app stays signed in; the message about a new browser arrives.", ()),
)


def answer(say=print, ask=input) -> str | None:
    """One answer of his: "works", "fails", "not here"; None ends the list."""
    while True:
        got = ask("[w]orks, [f]ails, [n]ot checked, [q]uit: ").strip().lower()
        if got == "q":
            return None
        if got in ("w", "f", "n"):             # "no" would be read as "not checked", though he may mean "it fails"
            return {"w": "works", "f": "fails", "n": "not here"}[got]
        say("One of w, f, n or q.")


def ask_all(say=print, ask=input) -> int:
    for number, (name, what, rows) in enumerate(ITEMS, 1):
        say(f"\n{number} of {len(ITEMS)}: {what}")
        if (result := answer(say, ask)) is None:
            break
        why = "" if result == "works" else ask("Why (never a PIN, password or code): ").strip() or "no reason given"
        for row in rows or (f"with_him.{name}",):       # without a row of the table it is still written down
            book.note(row, result, why[:300], file="with_him")
    return 0


def main(argv: list[str]) -> int:
    if "--list" in argv:
        for number, (_, what, rows) in enumerate(ITEMS, 1):
            print(f"{number}. {what}" + (f"  [{', '.join(rows)}]" if rows else ""))
        return 0
    if not book.column():
        print("Say which column the answers belong to: VPC_REAL_PC=girni or VPC_REAL_PC=mercy in front of the command.")
        return 2
    try:
        return ask_all()
    except (EOFError, KeyboardInterrupt):
        print("\nStopped; what you have answered is written.")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
