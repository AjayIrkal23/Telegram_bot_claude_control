"""The name of another PC (contracts 27.4, 27.5, 27.8). The chat and the page call a PC by it, so none takes the name of
another one, neither when it joins nor later, and he hears of each new one."""
from contextlib import suppress

from vpc.common import page
from vpc.common.protocol import VpcError


def taken(peers, name: str, *hosts) -> bool:
    """Whether this PC is called `name`, or one that it knows at an address that is not one of `hosts`, or that one before it
    began to join again. Names that only the list of the bot knows are not known here: the agent keeps those out (`for_root`
    in vpc/agent/peerops.py)."""
    known = [*peers.all.items(), *((one["host"], one) for one in peers.others()), *peers.core.invites.held()]
    return name == peers.config.pc or any(one["name"] == name and host not in hosts for host, one in known)


def called(name: str, which: str = "this PC") -> str:
    """What he reads when a PC cannot join for its name; the setup says it too."""
    return (f"Another of your PCs is called {name}. If it is the same PC after a new setup, take the old one off the list "
            f"first; otherwise give {which} another name.")


def _log(peers, host: str, was: str, name: str) -> None:
    peers.core.audit.write("pc_name", {"name": name, "was": was, "host": host})


def after(peers, host: str, told: str) -> tuple[str, VpcError | None]:
    """(the name that counts for the PC at `host` which calls itself `told`, why that is not `told`)."""
    now = peers.all[host]["name"]
    if told == now and told != peers.config.pc:         # also when another list still has an older address of it
        return now, None
    if taken(peers, told, host):
        return now, VpcError("refused", f"Another of your PCs is called {told}.")
    try:
        peers.core.notices.pc_renamed(now, told)        # before the list has it: what breaks off is said again
    except VpcError as error:                           # more often than he can be told
        return now, error
    _log(peers, host, now, told)
    return told, None


def before(peers, host: str, entry: dict) -> dict:
    """`entry` of the PC at `host`, from before a joining that did not happen. Another PC can have its name by now: this one,
    or one of the page that lists all. Then it keeps the newer one, and he hears that."""
    now = peers.all[host]["name"]
    if now == entry["name"] or not taken(peers, entry["name"], host):
        return entry
    with suppress(VpcError):                            # more often than he can be told: the log has it
        peers.core.notices.pc_renamed(entry["name"], now)
    _log(peers, host, entry["name"], now)
    return {**entry, "name": now, **page.look(now, entry["shared"])}
