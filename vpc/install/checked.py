"""What the answer of a check step means for the run (contracts 28.6): a note or a reason to put back, the old bot in
place of the new one, and what is then said and left out."""
from . import botcheck, reach, state
from .calls_root import SETUP, ours, state_
from .ctx import Ctx, Failed
from .do import Do
from .facts_bot import noted, unit_state
from .steps.switched import START, in_place

OLD_AGAIN = f"{botcheck.NOT_STARTED} Your old bot runs again."
LEFT_OUT = "Left out: your old bot is back."


def _outside(ctx: Ctx) -> bool:
    """The page does not open for a reason that is not at this PC: the server does not answer, or after `--golive` and a
    new address the certificate is still to come."""
    head, tail = reach.DOWN.split("{}")
    why = ctx.user_call("check", {"id": "front", "seconds": 1}).get("why", "")
    if why.startswith(head) and why.endswith(tail):
        return True
    if (ctx.journal.read() or {}).get("kind") not in ("golive", "change:address"):
        return False
    return ctx.user_call("check", {"id": "cert", "seconds": 1})["state"] != "works"


def _restored(ctx: Ctx) -> None:
    """The unit of before is back: the menu is not dressed any more, and when the old bot runs again, that is said."""
    ctx.note("restored", True)
    # a bot that dies right after its start is active for a moment, so the same process has to stay
    if ctx.user_call("check", {"id": "oldbot", "seconds": 10})["state"] == "works":
        ctx.note("old_bot_back", True)
        ctx.old_bot_back = True


def _says(ctx: Ctx, word: str) -> str:
    return ctx.sh(["systemctl", f"is-{word}", "claude-rc-bot"], check=False).stdout.strip()


def _boot_left_it(ctx: Ctx) -> bool:
    """A boot during a run does not start a bot that is not to start with the PC. One that is broken is restarted by
    systemd all the time, so it does not count as stopped."""
    return _says(ctx, "enabled") == "disabled" and _says(ctx, "active") == "inactive"


def note_old_bot(ctx: Ctx, removal: bool = False) -> None:
    """At the end of a run or a way back. An old bot that we could not give back what it was to have stays noted in
    state.json, with what it was left with: setup.json goes with a way back and a removal, and the next first setup would
    take a bot whose start failed for one that was switched off. When ours went in place of his, what he had switched
    off before this run is not given back any more (28.6)."""
    facts = ctx.note("facts") or {}
    if removal and in_place(facts):     # it started nothing: how he has it now is what the next setup has to find
        state.write_state(ctx.root, old_bot_was=None, old_bot_left=None)
        return
    had = (facts.get("installed") or {}).get("old_bot_was") or facts.get("old_bot_was")
    if not had:
        return
    now = facts.get("old_bot_now")      # his unit was in place when this run began
    lost = noted(state.read_state(ctx.root) or {}, now) if now else None
    mine = ours(ctx, "claude-rc-bot")
    if mine and now and not lost and ctx.path(SETUP).is_file():
        had = {key: on and now[key] for key, on in had.items()}
        # ours is in place: what `--bot-back` had started is gone with his unit
        state_(ctx, {"set": {"old_bot_was": had, "bot_back": False}})
    wanted = now if now and not lost else had       # a run that leaves his unit in place owes what he had at its start
    back = not mine and all(_says(ctx, key) == key for key, on in wanted.items() if on)
    state.write_state(ctx.root, old_bot_was=None if back else had,
                      old_bot_left=None if back or mine else unit_state(lambda word: _says(ctx, word)))


def told(ctx: Ctx, do: Do, args: dict) -> dict | None:
    """The arguments of a step as they are now, None for a step that is left out."""
    if not ctx.note("restored"):
        return args
    # nothing of ours is dressed, started once more or looked for
    if do.call == "dress" or args.get("ours") or do.call == "check" and args["id"] == "bot":
        return None
    if do.call != "tell" and not (do.call == "state" and "last" in args["set"]):
        return args
    # looked at again when it is said: since it came back the PC may have booted
    ctx.old_bot_back = bool(ctx.note("old_bot_back")) and _says(ctx, "active") == "active"
    why = OLD_AGAIN if ctx.old_bot_back else botcheck.NOT_STARTED       # an old bot that was off stays off
    if not ctx.old_bot_back and _says(ctx, "enabled") == "enabled" and _says(ctx, "active") in ("inactive", "failed"):
        why += f" Your old bot does not run. To start it: {START}."     # it died by itself: he switched nothing off
    def then(said: str) -> str:     # a sentence after a command would be copied with it
        return said + (" " if said.endswith(".") else "\n") + why

    if do.call == "tell":
        return {"text": then(args["text"].removesuffix(" Tap /start."))}
    last = args["set"]["last"]
    return {"set": args["set"] | {"last": last | {"say": then(last["say"])}}}


def checked(ctx: Ctx, do: Do, result: dict, say, perform) -> None:
    wanted, why = do.args["id"], result.get("why", "")
    before = ctx.note(f"before:{wanted}")
    if do.args.get("when") == "before":
        ctx.note(f"before:{wanted}", result["state"])
        return
    if result["state"] == "works":
        return
    say(why)
    ctx.log.line(f"check {wanted}: {result['state']}: {why}")
    if result.get("restore") and do.otherwise:
        for one in do.otherwise:
            say(one.say)
            perform(ctx, one, say)
        _restored(ctx)
        return
    # a service that does not start; after an update only what worked before it
    if do.args.get("fatal") and result["state"] == "fails" and before in (None, "works") \
            and not (wanted == "page" and _outside(ctx)) and not (wanted == "bot" and _boot_left_it(ctx)):
        raise Failed(why or f"{wanted} does not work.")
