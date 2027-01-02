"""user.*: accounts of people. The agent's own user, accounts of the system and the last administrator are never
touched, because a mistake there locks the owner, or everybody, out. Passwords go to chpasswd on standard input."""
import asyncio
import os
import re

from vpc.common.protocol import VpcError

from .common import last, out, plain, turn

HOMES = "/home"
ADMINS = "sudo"
PATIENCE = 60               # seconds he waits for a deletion: the app gives an answer up after 90
TURN = 15                   # seconds a change waits for the one before it
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")


async def _people(rctx) -> dict[str, tuple[int, int, str]]:
    """name -> (uid, gid, home) of everybody that this PC knows."""
    found = {}
    for line in (await out(rctx, ["getent", "passwd"])).split("\n"):       # a full name may hold what splitlines() cuts
        fields = line.split(":")
        if len(fields) == 7 and fields[2].isdigit() and fields[3].isdigit():
            found[fields[0]] = (int(fields[2]), int(fields[3]), fields[5])
    if "root" not in found:
        raise VpcError("failed", f"{rctx.config.pc} does not say who its users are.")
    return found


async def _admins(rctx, people: dict) -> set[str]:
    fields = (await out(rctx, ["getent", "group", ADMINS])).strip().split(":")
    if len(fields) != 4:
        raise VpcError("failed", f"{rctx.config.pc} does not say who its administrators are.")
    named = fields[3].split(",")            # of the system's accounts nobody can log in to help him
    return {name for name, (uid, gid, _) in people.items() if _human(uid) and (name in named or str(gid) == fields[2])}


def _human(uid: int) -> bool:
    return 1000 <= uid < 60000


async def _person(rctx, name: str, own: str) -> tuple[dict, str]:
    """(everybody, his home folder). own: what is said when it is the agent's user. Names that this app would not give
    are fine here: another program made them, and the PC's own list knows them."""
    people = await _people(rctx)
    if name not in people:
        raise VpcError("not_found", f"{rctx.config.pc} has no such user.")
    uid, _, home = people[name]
    if name == rctx.config.user or uid == rctx.config.uid:
        raise VpcError("refused", own)
    if not _human(uid):
        raise VpcError("refused", f"{name} belongs to the system, not to a person.")
    return people, home


async def _not_the_last(rctx, name: str, people: dict) -> None:
    if not await _admins(rctx, people) - {name}:
        raise VpcError("refused", f"{name} is the last administrator of {rctx.config.pc}.")


async def _set_password(rctx, name: str, password: str) -> None:
    await out(rctx, ["chpasswd"], input=f"{name}:{password}\n", said="The PC did not take the password.")


def _password(secret: dict) -> str:
    """One line: chpasswd reads a second one as another user."""
    password = secret.get("password")
    if not isinstance(password, str) or not 8 <= len(password) <= 200 or not password.isprintable():
        raise VpcError("bad_args", "A password has 8 to 200 characters, without line breaks.")
    return password


async def add(rctx, args: dict, secret: dict) -> None:
    name, full, password = args["name"], args.get("full") or "", _password(secret)
    if not _NAME.fullmatch(name):
        raise VpcError("bad_args", "A user name has small letters, digits, - and _, and begins with a letter.")
    if full and re.search("[:,]", plain(full, "The full name", 64)):
        raise VpcError("bad_args", "The full name goes without : and ,")
    if name in await _people(rctx):
        raise VpcError("refused", f"{rctx.config.pc} has a user {name} already.")
    if os.path.lexists(f"{HOMES}/{name}"):              # else taking back a half made user would delete it
        raise VpcError("refused", f"There is a folder {HOMES}/{name} already. Rename it first.")
    rc, _, err = await rctx.run(["useradd", "-m", "-s", "/bin/bash", "-c", full, "--", name])
    if rc not in (0, 12):                               # 12: the account is there, but its home folder is not
        raise VpcError("failed", last(err, f"useradd ended with {rc}."))
    try:
        if rc:
            raise VpcError("failed", last(err, "The home folder could not be made."))
        await _set_password(rctx, name, password)
        if args["admin"]:
            await out(rctx, ["gpasswd", f"--add={name}", "--", ADMINS])
    except VpcError as error:
        rc, _, _ = await rctx.run(["userdel", "-r", "--", name])
        left = "" if rc == 0 else f" {name} is there now, but only half made. Delete that user."
        raise VpcError("failed", f"{error.msg}{left}") from None


async def _alone(rctx) -> asyncio.Lock:
    """Looking for another administrator and taking this one away are one step: of two at once only one goes.
    Returns the lock, taken: whoever asked for it lets it go."""
    lock = turn(rctx, "users")
    try:
        await asyncio.wait_for(lock.acquire(), TURN)
    except asyncio.TimeoutError:
        raise VpcError("busy", "Another user is still being deleted. Try again when that is done.") from None
    return lock


async def delete(rctx, args: dict, secret: dict) -> None:
    """Much to delete takes longer than the app waits for an answer, and a userdel that is ended leaves half of it: so
    it goes on by itself, and nobody else changes a user meanwhile."""
    name, lock = args["name"], await _alone(rctx)
    try:
        people, home = await _person(rctx, name, "This app runs as that user.")
        await _not_the_last(rctx, name, people)
        if args["remove_files"] and not _only_his(name, home, people):
            raise VpcError("refused", f"The files of {name} lie in {home}, which may hold more than those. Delete the "
                                      "user without them, and then what you want to be gone under Files.")
        work = rctx.core.spawn(_remove(rctx, name, home, args["remove_files"]))
    except BaseException:
        lock.release()
        raise
    work.add_done_callback(lambda _: lock.release())
    await asyncio.wait({work}, timeout=PATIENCE)
    if not work.done():
        work.add_done_callback(lambda _: _note(rctx, args, work))
        raise VpcError("timeout", f"Deleting the files of {name} takes longer. It goes on; look again soon.")
    if work.result():
        raise VpcError("failed", work.result())


def _only_his(name: str, home: str, people: dict) -> bool:
    """A folder of its own below /home, and nobody else at home in it."""
    others = [other for who, (_, _, other) in people.items() if who != name]
    return os.path.normpath(home) == home and os.path.dirname(home) == HOMES \
        and not any(f"{other}/".startswith(f"{home}/") for other in others)


async def _remove(rctx, name: str, home: str, files: bool) -> str:
    """What went wrong, or nothing."""
    try:
        rc, _, err = await rctx.run(["userdel", *(["-r"] if files else []), "--", name], timeout=3600)
    except VpcError as error:
        return error.msg
    if rc == 12:
        return f"{name} is deleted, but the files are still in {home}."
    return last(err, f"userdel ended with {rc}.") if rc else ""


def _note(rctx, args: dict, work: asyncio.Task) -> None:
    """How a deletion ended that he no longer waited for."""
    wrong = work.cancelled() or work.exception() or work.result()
    detail = {"act": rctx.act, "args": args}
    rctx.audit("act_fail" if wrong else "act", {**detail, "code": "failed"} if wrong else detail)


async def admin(rctx, args: dict, secret: dict) -> None:
    name, lock = args["name"], await _alone(rctx)
    try:
        people, _ = await _person(rctx, name, "This app runs as that user and needs its rights.")
        if not args["on"]:
            await _not_the_last(rctx, name, people)
        await out(rctx, ["gpasswd", f"--{'add' if args['on'] else 'delete'}={name}", "--", ADMINS])
    finally:
        lock.release()


async def password(rctx, args: dict, secret: dict) -> None:
    new = _password(secret)
    await _person(rctx, args["name"], "sudo for Claude uses the stored password.")
    await _set_password(rctx, args["name"], new)
