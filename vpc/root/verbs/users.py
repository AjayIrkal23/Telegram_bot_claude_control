"""user.*: accounts of people. The agent's own user, accounts of the system and the last administrator are never
touched, because a mistake there locks the owner, or everybody, out. Passwords go to chpasswd on standard input."""
import os
import re

from vpc.common.protocol import VpcError

from .common import last, out, plain

HOMES = "/home"
ADMINS = "sudo"
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")


async def _people(rctx) -> dict[str, tuple[int, int, str]]:
    """name -> (uid, gid, home) of everybody that this PC knows."""
    found = {}
    for line in (await out(rctx, ["getent", "passwd"])).splitlines():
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
    return {name for name in fields[3].split(",") if name in people} \
        | {name for name, (_, gid, _) in people.items() if str(gid) == fields[2]}


async def _person(rctx, name: str, own: str) -> tuple[dict, str]:
    """(everybody, his home folder). own: what is said when it is the agent's user."""
    people = await _people(rctx) if _NAME.fullmatch(name) else {}
    if name not in people:
        raise VpcError("not_found", f"{rctx.config.pc} has no such user.")
    uid, _, home = people[name]
    if name == rctx.config.user or uid == rctx.config.uid:
        raise VpcError("refused", own)
    if not 1000 <= uid < 60000:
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


async def delete(rctx, args: dict, secret: dict) -> None:
    name = args["name"]
    people, home = await _person(rctx, name, "This app runs as that user.")
    await _not_the_last(rctx, name, people)
    shared = home in {other for who, (_, _, other) in people.items() if who != name}
    if args["remove_files"] and (shared or os.path.normpath(home) != home or os.path.dirname(home) != HOMES):
        raise VpcError("refused", f"The files of {name} lie in {home}, which may hold more than those. Delete the user "
                                  "without them, and then what you want to be gone under Files.")
    rc, _, err = await rctx.run(["userdel", *(["-r"] if args["remove_files"] else []), "--", name])
    if rc == 12:
        raise VpcError("failed", f"{name} is deleted, but the files are still in {home}.")
    if rc != 0:
        raise VpcError("failed", last(err, f"userdel ended with {rc}."))


async def admin(rctx, args: dict, secret: dict) -> None:
    name = args["name"]
    people, _ = await _person(rctx, name, "This app runs as that user and needs its rights.")
    if not args["on"]:
        await _not_the_last(rctx, name, people)
    await out(rctx, ["gpasswd", f"--{'add' if args['on'] else 'delete'}={name}", "--", ADMINS])


async def password(rctx, args: dict, secret: dict) -> None:
    new = _password(secret)
    await _person(rctx, args["name"], "sudo for Claude uses the stored password.")
    await _set_password(rctx, args["name"], new)
