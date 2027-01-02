"""An answer that got lost (contracts 5.4): every `req` and `root` that changes something is noted by its `rid` before
it starts and its answer stays ten minutes. A second message with the same `rid` runs nothing."""
from ..common import registry
from ..common.protocol import VpcError
from .dispatch import failure
from .outbox import dump, parse

KEPT, MOST, LARGEST = 600, 200, 64 * 1024   # seconds after the end, tries of a device, bytes of an answer
# after these nothing was done and he may send it again with more, so they are not kept
AGAIN = frozenset({"need_pin", "wrong_pin", "wrong_token", "locked", "locked_out", "need_pin_setup", "need_phone",
                   "busy"})
# the queries of contracts 16: they only look. A new action without an audit line is noted until it stands here
QUERIES = frozenset("""vpc.login.get vpc.bot.check push.get claude.projects claude.project claude.account github.result
files.room vpc.audit pkg.simulate power.impact net.public_ip net.ping net.history net.ports net.firewall.status
net.wifi.scan speed.history settings.list settings.index apps.icons apps.permissions clip.get code.open code.names
code.search code.diff files.places files.list files.stat files.read files.preview files.trash_list files.search files.du
rfiles.list rfiles.stat rfiles.search rfiles.du term.folders term.attach term.history term.root.attach
term.root.history chat.files""".split())


def changes(message: dict, shared: bool) -> bool:
    """Whether this `req` or `root` changes something, and so has to be noted."""
    act = message.get("act")
    if message["t"] == "root":
        body = message.get("body")
        act = (parse(body) or {}).get("act") if isinstance(body, str) else None
    if not isinstance(act, str) or act not in registry.load():     # `passkey_register` of vpc-root; junk is refused
        return True
    return act not in QUERIES and registry.level_for(act, shared) != "L"


class Answers:
    def __init__(self, clock, pc: str):
        self.clock, self.pc = clock, pc
        self.began = clock.mono()
        self._all: dict[str, dict[str, list]] = {}      # device -> rid -> [began, ended or None, answer]
        self._floor: dict[str, float] = {}              # device -> the latest beginning of what was thrown out

    def _of(self, device: str) -> dict:
        """What is kept for a device, after what has had its ten minutes is gone."""
        book, now = self._all.setdefault(device, {}), self.clock.mono()
        for rid, (_, ended, _answer) in list(book.items()):
            if ended is not None and now - ended > KEPT:
                self._throw(device, rid)
        return book

    def _throw(self, device: str, rid: str) -> None:
        began = self._all[device].pop(rid)[0]
        self._floor[device] = max(self._floor.get(device, began), began)

    def begin(self, device: str, rid: str) -> str | dict:
        """"new": noted, run it. "busy": it runs. A dict: what it answered."""
        book = self._of(device)
        if found := book.get(rid):
            return "busy" if found[1] is None else found[2]
        for old in [one for one, found in book.items() if found[1] is not None][:max(0, len(book) + 1 - MOST)]:
            self._throw(device, old)
        book[rid] = [self.clock.mono(), None, None]
        return "new"

    def end(self, device: str, rid: str, answer: dict | None) -> None:
        """`None`, or a refusal that asks for more: nothing was done, so it is forgotten."""
        found = self._all.get(device, {}).get(rid)
        if not found or found[1] is not None:
            return
        if answer is None or answer.get("code") in AGAIN:
            del self._all[device][rid]
            return
        try:
            if len(dump(answer)) > LARGEST:
                answer = {"ok": True, "data": None} if answer["ok"] else answer | {"extra": {}}
        except (TypeError, ValueError):
            answer = answer | ({"data": None} if answer["ok"] else {"extra": {}})
        found[1:] = self.clock.mono(), answer

    def kept_s(self, device: str) -> int:
        """For how many seconds back every message of this device is still known."""
        self._of(device)
        return int(self.clock.mono() - max(self.began, self._floor.get(device, self.began)))

    def running(self) -> bool:
        return any(found[1] is None for book in self._all.values() for found in book.values())

    def once(self, device: str, rid: str, work):
        """The coroutine that answers a message with this `rid`. work: the one that does what it asks; it is started
        only the first time."""
        found = self.begin(device, rid)
        if found == "new":
            return self._noted(device, rid, work)
        work.close()
        return self._given(found)

    async def again(self, device: str, rid: str):
        """`answer {rid}`: what became of it."""
        if rid not in self._of(device):
            raise VpcError("not_found", f"{self.pc} has nothing of this.", {"kept_s": self.kept_s(device)})
        found = self._all[device][rid]
        return await self._given("busy" if found[1] is None else found[2])

    async def _given(self, found):
        if found == "busy":
            raise VpcError("busy", "It still runs.")
        if found["ok"]:
            return found["data"]
        raise VpcError(found["code"], found["msg"], found["extra"])

    async def _noted(self, device: str, rid: str, work):
        answer = None
        try:
            data = await work
            answer = {"ok": True, "data": data}
            return data
        except Exception as error:
            said = failure(error, self.pc, "a request")
            answer = {"ok": False, "code": said.code, "msg": said.msg, "extra": said.extra}
            raise said
        finally:
            self.end(device, rid, answer)
