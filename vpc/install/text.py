"""The setup in a terminal (contracts 28.2, adding-a-pc.md 3.10): the same questions in the same order, the summary,
the run and the end. Answers the exit code."""
import time

from . import remote, telegram
from .answering import NOTHING, Refused  # noqa: F401 - NOTHING is what `text.NOTHING` names
from .asking import ASK
from .terminal import Back, Terminal

MARKS = {"done": "✓", "running": "○", "failed": "✕", "back": "‹", "works": "✓", "fails": "✕", "waits": "○"}
NOT_BACK = "Not everything could be put back. The log: /var/lib/vpc-setup/setup.log"
WORDS = {"update": "Update", "golive": "Make it public", "bot-back": "Go back to your old bot"}    # else "Install"


def ask(setup, term: Terminal | None = None) -> int:
    term = term or Terminal()
    term.sleep, term.clock = getattr(term, "sleep", time.sleep), getattr(term, "clock", time.monotonic)
    try:
        return _ask(setup, term)
    except (KeyboardInterrupt, EOFError, Back):     # Back: `<` where there is nothing to go back to
        last, code = setup.parting()
        term.say("", last)
        return code
    except (Refused, remote.Refused, telegram.Refused) as error:
        term.say(*filter(None, (str(error), setup.webhook_gone())))
        return 2


def _ask(setup, term) -> int:
    opened = setup.open()
    state = opened["state"]
    if setup.remote:                                # a run that goes on, or one that has just ended
        return _follow(setup, term)
    if state["at"] == "broken":
        return _broken(setup, term, state)
    if setup.kind:                                  # chosen with an argument of the program
        return _change(setup, term)
    refused = opened["facts"]["refused"]
    if opened["installed"] and not refused:
        return _menu(setup, term, opened["installed"])
    term.say("Set up Docketrun Assist on this PC", opened["facts"]["line"])
    if refused:
        term.say(refused)
        return 2
    term.say(*([opened["facts"]["keeps"]] if opened["facts"]["keeps"] else []),
             "Nothing is changed before you press Install.")
    return _change(setup, term)


def _questions(setup, term, done: list) -> None:
    while True:
        todo = [one for one in setup.questions() if one["id"] not in done]
        if not todo:
            return
        one = todo[0]
        term.say("", one["text"])
        try:
            value = ASK[one["id"]](term, setup, one)
            result = None if value is None and one["id"] == "owner" else setup.check(one["id"], value)
            if result is None:
                continue
            if result["text"]:
                term.say(result["text"])
            if result["found"].get("advice"):
                term.say(result["found"]["advice"])
            if result["found"].get("webhook") and not result["ok"] and term.yes("Take it over now?"):
                result = setup.check("bot", value | {"take": True})
                term.say(result["text"])
            if result["ok"]:
                done.append(one["id"])
            else:                                           # the name that another PC of the bot has is asked again
                wrong = {each["id"] for each in result.get("questions") or []}
                done[:] = [id for id in done if id not in wrong]
        except Back:
            if done:
                done.pop()
        except (Refused, telegram.Refused) as error:        # Telegram is silent for a moment: the answers stay
            term.say(str(error))
            term.line("Enter to try again:")


def _summary(setup, term, done: list) -> bool:
    """[Install] or [Remove]; a number takes him back to that part, `<` to the question before."""
    while True:
        try:
            _questions(setup, term, done)
            if (install := _shown(setup, term, done)) is not None:
                return install
        except Back:
            if not done:
                raise
            done.pop()
        except Refused as error:                    # an answer of before does not fit what he changed since
            if error.code not in done:
                raise
            term.say(str(error))
            done.remove(error.code)


def _shown(setup, term, done: list) -> bool | None:
    """The summary and his word on it; None when a part of it is to be asked again."""
    removal = setup.kind == "remove"
    found = setup.plan({})
    term.say("", "This is what will be done.")
    for number, group in enumerate(found["groups"], 1):
        term.say(f"{number}) {group['title']}: " + "; ".join(group["rows"]))
    term.say(*found.get("notes", []))
    if removal and found["packages"]:
        kept = term.line(f"Packages that came with it: {', '.join(found['packages'])}. Names to keep (Enter: none):")
        setup.plan({"packages": [one for one in found["packages"] if one not in kept.replace(",", " ").split()]})
    word = "Remove" if removal else WORDS.get(setup.kind, "Install")
    if setup.kind == "golive" and not (setup.facts.get("installed") or {}).get("staging"):
        word = "Switch to the new bot"      # the PC is public already: this only brings our bot back
    if found.get("stops"):              # adding-a-pc.md 4: what an update and --golive would cut off
        term.say(f"These will stop: {', '.join(found['stops'])}.")
        if term.pick(["Wait", f"{word} anyway"]) == 0:
            term.say("Waiting until they are done. Ctrl+C leaves everything as it is.")
            while setup.plan({})["stops"]:
                term.sleep(3)
    term.say("Your PC asks for your password once.")
    answer = term.line(f"{word}? y/N, or the number of a part to change it:").lower()
    changes = [group["change"] for group in found["groups"]]
    if answer.isdigit() and 0 < int(answer) <= len(changes) and changes[int(answer) - 1]:
        if changes[int(answer) - 1] in done:
            done.remove(changes[int(answer) - 1])
        return None
    return answer in ("y", "yes")


def _change(setup, term) -> int:
    if not _summary(setup, term, []):
        term.say(setup.parting()[0])
        return 3
    setup.run()
    return _follow(setup, term)


def _follow(setup, term) -> int:
    after, shown = 0, {}
    while True:
        try:
            found = setup.progress(after, 20)
            for row in found["rows"]:
                now = (row["state"], row.get("line"))       # a line can come while the step already runs
                if row["state"] != "waiting" and shown.get(row["n"]) != now:
                    shown[row["n"]] = now
                    term.say(f"{MARKS.get(row['state'], ' ')} {row['say']}"
                             + (f": {row['line']}" if row.get("line") else ""))
            after = found.get("seen", after)
            if found["ended"]:
                break
            if found.get("asks") and (typed := term.hidden(f"Type the {found['asks']} again:")):
                setup.check(found["asks"], typed)       # an empty line is no PIN: the run would be put back
        except KeyboardInterrupt:
            if "remove" in (setup.kind, setup.state().get("kind")):
                raise                                   # a removal only goes on: he leaves, and it is said
            if term.yes("Stop and put everything back?"):
                setup.stop()
    term.say(*([found["note"]] if found.get("note") else []))
    if found["ended"] == "ok":
        if found.get("done"):
            term.say(found["done"])
            setup.end()
            return 0
        return _end(setup, term)
    setup.end()                     # the root part would go on serving this run to every later start
    then = {True: "Everything is as before.", False: NOT_BACK,
            None: ""}[found.get("put_back", True)]      # None: there was nothing to put back
    if found["ended"] == "stopped":
        term.say(f"Stopped. {then}".strip())
        return 3
    # The step that failed has the error as its line. A way back changes its state, so the state does not tell; only
    # when no row has that line: what is not back, else the last step that was put back.
    rows, error = found["rows"][::-1], found.get("error")
    states = ("failed", "back") if found.get("put_back") is False else ("back", "failed")
    failed = next((row["say"] for row in rows if row.get("line") == error), None) or next(
        (row["say"] for state in states for row in rows if row["state"] == state), "a step")
    reason = str(found.get("error", "")).rstrip(".")
    term.say(f"It did not work: {failed}. {reason}. {then}".strip())
    return 1


def _tests(setup, term) -> dict:
    until = term.clock() + 90
    found = setup.tests()
    while any(row["state"] == "running" for row in found["rows"]) and term.clock() < until:
        term.sleep(1)
        found = setup.tests()
    return found


def _line(row: dict) -> str:
    return f"{MARKS.get(row['state'], '○')} {row['say']}" + (f" {row['why']}" if row.get("why") else "")


def _end(setup, term) -> int:
    found = _tests(setup, term)
    term.say("", f"{found['name']} is set up.", *(_line(row) for row in found["rows"]))
    for row in [one for one in found["rows"] if one["state"] == "fails"]:
        if term.yes(f"Try '{row['say']}' again?"):
            term.say(_line(setup.retest(row["id"])))
    if any(row["id"] == "phone" and row["state"] == "waits" for row in found["rows"]):
        code = setup.pair()
        term.qr(code["qr"])
        term.say(f"Code: {code['code']}")
    if not found["app"]:
        term.say("The app is not set up here. Add an address: sudo vpc setup --change address, or open this program "
                 "again.")
    if found["left"]:
        term.say("", "What is left for you:", *(f"- {one['text']}" for one in found["left"]))
    if found["staging"]:
        term.say("", "This PC has a test certificate. To make it public: sudo vpc setup --golive")
    setup.end()
    return 0


def _broken(setup, term, state: dict) -> int:
    removing, back = state["kind"] == "remove", state.get("direction") == "back"
    term.say(f"The {'removal' if removing else 'setup'} was broken off at step {state['step']} of {state['of']}, "
             f"'{state['say']}'.")
    labels = ["Finish removing"] if removing else ["Finish putting back"] if back else ["Go on", "Put everything back"]
    picked = labels[term.pick(labels, default=0)]
    setup.choose("back" if picked == "Put everything back" else "resume")
    return _follow(setup, term)


def _menu(setup, term, installed: dict) -> int:
    rows = installed["menu"]
    term.say(installed["line"])
    at = term.pick([f"{row['title']}" for row in rows] + ["Leave"], [row["text"] for row in rows] + [""],
                   default=len(rows))
    if at == len(rows):
        return 0
    what, purge = rows[at]["what"], False
    if what == "remove":
        purge = term.yes("Also delete the address, PIN, paired devices, the log and the list of transfers?")
    setup.choose(what, purge)
    if what == "check":
        return _end(setup, term)
    return _change(setup, term)
