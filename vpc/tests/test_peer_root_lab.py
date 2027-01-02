"""Two vpc-roots that join, for the tests of peers, invitations and the bot's token (no test of its own).

A lab is a PC in a folder of its own; `peered` gives its core the two parts that joining adds, `join` does the whole
way of contracts 27.5 between two of them."""
import json

from vpc.root.auth.invite import Invites
from vpc.root.auth.peers import Peers
from vpc.tests.fixtures.rootlab import Lab

SERVER = {"domain": "docketrun.in", "addr": "pc.docketrun.in:443", "cert_sha256": "a" * 64, "join": "b" * 64}


def peered(it: Lab) -> Lab:
    it.settings["server"] = SERVER
    (it.folder / "root.json").write_text(json.dumps(it.settings))
    it.core.peers, it.core.invites = Peers(it.core), Invites(it.core)
    it.said = []
    say = it.core.notices.say
    it.core.notices.say = lambda text, *a, **k: (it.said.append(text), say(text, *a, **k))
    return it


def invite(home: Lab, bot: bool = False, login: bool = False, device: str | None = None) -> str:
    return home.core.invites.make(bot, login, device)["line"]


def answer(home: Lab, new: Lab) -> dict:
    """The new PC's message carried to the inviting one, and its answer."""
    return home.core.invites.join(new.core.invites.join_begin()["message"], "192.0.2.7")["message"]


def join(home: Lab, new: Lab, others_use_it: bool = False, line: str | None = None) -> dict:
    new.core.invites.start(line or invite(home), others_use_it)
    return new.core.invites.join_end(answer(home, new))


def files(it: Lab, name: str) -> dict:
    return json.loads((it.folder / name).read_text())
