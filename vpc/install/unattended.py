"""The two ways without a question (contracts 28.2): `--answers FILE` and the update after `apt`, which follow a run to
its end, and `--dry-run`, which prints what a run would do, asks nobody and changes nothing."""
import json
import time

from . import plan, state
from .answering import Refused
from .questions import ORDER
from .releasefile import Release
from .text import NOT_BACK

SECRETS = ("pin", "password", "token", "key", "join")
PLACE = {"name": "<name>", "shared": {"who": "no"}, "bot": {"token": "<token>"}, "owner": "<owner>",
         "folders": ["<folder>"], "pin": "<pin>", "login": {"how": "later"}, "server": "<line>"}


def _going(setup) -> bool:
    if setup.remote_runs():
        return True
    try:
        with state.lock(setup.root):
            return False
    except state.Busy:
        return True
    except OSError:                             # not root: the lock is not his to open
        return False


def _wait(setup, until: float, sleep, clock) -> None:
    """For a run that is going, which holds the lock: after it, what this PC is has to be read again."""
    waited = False
    while _going(setup) and clock() < until:
        sleep(10)
        waited = True
    if waited:
        setup.facts, setup.remote = setup.look(), None


def _not_begun(setup, why: str) -> None:
    """28.6: an update that is refused before its root part is told like one that failed there."""
    from . import rootpart
    try:
        ctx = rootpart.context(setup.root, setup.facts["user"])
        then = "Open the setup on that PC to finish it." if setup.facts.get("run") else "Version {build} stays."
        rootpart.not_done(ctx, "update", setup.release.build, why, then)
    except Exception as error:                  # noqa: BLE001 - who may not write there has read the refusal itself
        print(f"The result could not be noted: {error}")


def refused(setup, why: str, sleep=time.sleep, clock=time.monotonic) -> None:
    """28.6: an update that main.py turns away waits for a run that is going, like every update; then it is told."""
    _wait(setup, clock() + 30 * 60, sleep, clock)
    _not_begun(setup, why)


def run(setup, kind: str, answers: dict, purge: bool = False, sleep=time.sleep, clock=time.monotonic) -> int:
    """Every answer is checked as the page would; then the run, one line for each step."""
    until = clock() + 30 * 60                   # 28.6: what runs gets half an hour to finish
    if kind == "update":                        # nobody watches it: it waits, and a refusal is told
        _wait(setup, until, sleep, clock)
    try:
        if refused := setup.refusal():
            print(refused)
            if kind == "update":
                _not_begun(setup, refused)
            return 2
        _begin(setup, kind, answers, purge, until, sleep, clock)
    except Exception as error:
        if kind == "update":
            _not_begun(setup, str(error))
        raise
    return _follow(setup)


def _begin(setup, kind: str, answers: dict, purge: bool, until: float, sleep, clock) -> None:
    if kind and kind != "new":
        setup.choose(kind, purge)
    else:
        setup.kind, setup.remote = "", None     # a run of before that is still served is not the one asked for
    # after the choice, which forgets what was seen: the number in a file of his own is confirmed by him
    setup.seen["_unattended"] = True
    if kind == "resume":                        # 28.2: a resumed run asks for these again; the file holds them
        setup.answers |= {key: answers[key] for key in ("pin", "login") if key in answers}
    if not setup.remote:            # else choose() has started it: resume, check, and a broken run put back
        given = {key: value for key, value in answers.items() if key in (*ORDER, "packages")}
        found = setup.plan(given)
        if kind == "update":
            while found.get("stops") and clock() < until:
                sleep(10)
                found = setup.plan({})
        setup.run()


def _follow(setup) -> int:
    after, told = 0, {}
    while True:
        found = setup.progress(after, 20)
        for row in found["rows"]:
            now = (row["state"], row.get("line"))       # a line can come while the step already runs
            if row["state"] != "waiting" and told.get(row["n"]) != now:
                told[row["n"]] = now
                print(f"{row['state']}: {row['say']}" + (f": {row['line']}" if row.get("line") else ""), flush=True)
        after = found.get("seen", after)
        if found["ended"]:
            break
        if found.get("asks"):                   # nobody is here to type it
            setup.stop()
    setup.end()     # else the root part serves this run for 30 minutes more, and who waits for the output hangs
    if found["ended"] != "ok":
        print(*filter(None, (found.get("error") or "Stopped.", found.get("note"),
                             found.get("put_back") is False and NOT_BACK)), sep="\n")
        return 3 if found["ended"] == "stopped" else 1
    for one in found.get("stays") or []:        # what he switched off and this run left so
        print(one["text"])
    if found.get("done"):                       # after a removal: what the bot does now
        print(found["done"])
    return 0


def _scrubbed(value, secrets: list[str]) -> str:
    out = value if isinstance(value, str) else json.dumps(value)
    for one in secrets:
        out = out.replace(one, "•••")
    return out


def _placed(release: Release, answers: dict, facts: dict) -> tuple[dict, list[str]]:
    """(the answers with `<…>` where one is missing, what no line may show)."""
    from .line import read
    told = dict(PLACE) | {key: value for key, value in answers.items() if key in ORDER}
    secrets = [one for one in (told.get("pin"), (told.get("bot") or {}).get("token"), told.get("invite"),
                               (told.get("login") or {}).get("password")) if isinstance(one, str)]
    if told["server"] == "<line>":              # an address that nobody has given: the steps of the app are shown
        told["server"] = {"made_up": True}
        told["front"] = {"host": "<host>", "key": "<key>"}
    elif isinstance(told["server"], str):
        secrets.append(told["server"])
        read_line = read(told["server"])
        secrets.append(read_line.get("join", ""))
        told["front"] = {"host": (read_line.get("pc") or {}).get("host") or "<host>", "key": "<key>"}
    return told, [one for one in secrets if len(one) > 3 and not one.startswith("<")]


def dry_run(setup, kind: str, answers: dict, purge: bool = False) -> int:
    facts = setup.facts | {"peers": {}, "release_root": str(setup.release.root)}
    kind = kind or ("update" if facts.get("installed") else "new")
    try:
        told, secrets = _placed(setup.release, answers, facts)
        if told.get("server") == {"made_up": True}:
            facts = facts | {"installed": (facts.get("installed") or {}) | {"form": "app", "host": "<host>"}}
        if kind in ("resume", "check"):
            raise Refused("There is nothing to print for that: it goes on with what was begun.")
        todo = plan.plan(kind, told | {"staging": setup.staging, "purge": purge}, facts, setup.release)
    except ValueError as error:
        raise Refused(str(error)) from None
    for number, do in enumerate(todo, 1):
        who = "root" if do.root else "you"
        print(_scrubbed(f"{number}. {do.say}  [{who}]", secrets))
        if do.run:
            print(_scrubbed("     " + " ".join(do.run), secrets))
        if do.write:
            print(_scrubbed(f"     writes {do.write[0]} ({do.write[1]:o})", secrets))
        if do.call:
            args = {key: "•••" if key in do.secret or key in SECRETS else value for key, value in do.args.items()}
            print(_scrubbed(f"     {do.call} {json.dumps(args)}", secrets))
    print("Nothing was changed.")
    return 0
