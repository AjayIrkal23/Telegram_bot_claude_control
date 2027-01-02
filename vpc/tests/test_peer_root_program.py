"""Two vpc-root programs, each in a folder of its own, join, see each other and part again (contracts 27.5, 27.8).
The test is their phone and their agents: everything goes over their sockets."""
import json
import time
from types import SimpleNamespace

from vpc.common.protocol import unb64u
from vpc.tests.fixtures.rootlab import PIN, Phone, browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.test_peer_root_lab import SERVER, files
from vpc.tests.test_root_core_program import Process

NONCES = {"client_nonce": "A" * 43, "server_nonce": "B" * 43}


class Running(Process):
    """A started vpc-root, as `Phone` wants a PC to be."""

    def __enter__(self):
        it = self.it
        it.settings["server"] = SERVER
        (it.folder / "root.json").write_text(json.dumps(it.settings))
        super().__enter__()
        self.host, self.browser, self.telegram = it.host, it.browser, it.telegram
        self.core = SimpleNamespace(key=SimpleNamespace(public=unb64u(self.ask("hello")["data"]["root_pub"])),
                                    clock=SimpleNamespace(wall=time.time))
        return self

    async def op(self, op: str, root: bool = False, **given):
        answer = self.ask(op, **given)
        assert answer["ok"], (op, answer)
        return answer["data"]

    async def admin(self, cmd: str, root: bool = True, **given):
        return await self.op("admin", cmd=cmd, **given)


async def listed(pc: Running) -> dict:
    return {peer["name"]: peer["host"] for peer in files(pc.it, "pcs.json")["peers"]}


@scenario
async def test_two_real_vpc_roots_join_see_each_other_and_part(lab):
    with Running(lab()) as home, Running(lab(shared=True)) as new:
        await home.admin("pin", new_pin=PIN)
        phone = Phone(home, "phone", True, "android", "mercy")
        await phone.pair()
        await phone.auth()
        await phone.unlock()
        made = await phone.act("vpc.pc.invite", {"bot": False, "login": False}, seal=phone.seal(pin=PIN))
        line = phone.reply(made["result"]["reply"])["line"]

        await new.admin("join", line=line, others_use_it=False)
        assert (await new.op("peer_state"))["joining"]["name"] == "mercy"
        message = (await new.op("peer_join_begin", host=home.host))["message"]
        said = (await home.op("peer_join", message=message, addr="192.0.2.7"))["message"]
        assert said["t"] == "join_ok"
        assert (await new.op("peer_join_end", message=said))["peer"] == {"name": "mercy", "host": home.host}

        assert await listed(home) == {"girni": new.host} and await listed(new) == {"mercy": home.host}
        ours = await home.op("peer_key", host=new.host, client=False, **NONCES)
        theirs = await new.op("peer_key", host=home.host, client=True, **NONCES)
        assert (ours["out"], ours["in"]) == (theirs["in"], theirs["out"]) and ours["in"] != ours["out"]

        await home.admin("forget", name="girni")                          # taken off here; the link says `gone`
        await new.op("peer_gone", host=home.host, keep=False)
        assert await listed(home) == {} and await listed(new) == {}
        assert home.ask("peer_key", host=new.host, client=False, **NONCES)["code"] == "not_found"
        for pc in (home, new):
            log = await pc.admin("log", verify=True)
            assert log["ok"], log
