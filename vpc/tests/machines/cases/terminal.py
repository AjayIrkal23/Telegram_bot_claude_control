"""The rows of terminals, his own and root's (contracts 10.3, 13): tmux of this Ubuntu, systemd's scopes and `ps` are the
proof. His live on `tmux -L vpc-term`, root's on the socket of /run/vpc; a folder whose name holds `#[`, a quote and a
blank must change nothing that tmux shows or runs."""
import asyncio
import json
import re
import shlex

from aiohttp import WSMsgType

from vpc.tests.data.transfer.onmachine import fresh
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.overview import act, again, one, topic
from vpc.tests.machines.machine import USER

HOME = "/home/tester"
NASTY = '#[fg=red] "q" $x'
SIZE = {"cols": 100, "rows": 30}


class His:
    name, user, tmux, base = "term", USER, "tmux -L vpc-term", f"{HOME}/vpc cases"


class Roots:                                          # not below his home: what root makes there is not his
    name, user, tmux, base = "term.root", "root", "tmux -S /run/vpc/term.sock", "/srv/vpc cases"


class Screen:
    """What a viewer of a terminal gets over /ws/term, acknowledged as the page does."""

    def __init__(self, ws):
        self.ws, self.got, self.acked = ws, b"", 0

    async def until(self, pattern: str, seconds: float = 20) -> str:
        async def look():
            while not re.search(pattern, self.got.decode(errors="replace")):
                message = await self.ws.receive()
                if message.type == WSMsgType.BINARY:
                    self.got += message.data
                    if len(self.got) - self.acked >= 16384:
                        self.acked = len(self.got)
                        await self.ws.send_json({"t": "ack", "n": self.acked})
                elif message.type != WSMsgType.TEXT:
                    raise AssertionError(f"the stream ended: {message.data}")
        try:
            await asyncio.wait_for(look(), seconds)
        except asyncio.TimeoutError:
            raise AssertionError(f"{pattern!r} did not come:\n{self.got.decode(errors='replace')[-600:]}") from None
        return self.got.decode(errors="replace")

    async def type(self, text: str) -> None:
        await self.ws.send_bytes(text.encode())


async def attach(world, side, ident: str) -> Screen:
    ticket = (await act(world, f"{side.name}.attach", {"id": ident, **SIZE}))["ticket"]
    ws = await world.d.http.ws_connect(world.d.url("/ws/term"), headers={"Origin": world.d.origin})
    await ws.send_json({"ticket": ticket})
    first = await ws.receive_json()
    assert first["t"] == "ok", first
    return Screen(ws)


async def tmux(world, side, command: str) -> str:
    return await sh(world.m, f"{side.tmux} {command}", side.user)


async def new(world, side, folder: str = "", title: str = "") -> str:
    await fresh(world)
    args = SIZE | ({"folder": folder} if folder else {}) | ({"title": title} if title else {})
    return (await act(world, f"{side.name}.new", args))["id"]


async def listed(world, ident: str, **wanted) -> dict:
    """Waited for: the list is read every two seconds."""
    return await one(world, "terms", lambda row: row["id"] == ident and all(row[k] == v for k, v in wanted.items()))


async def history(world, side, ident: str, pattern: str) -> str:
    async def look():
        text = (await act(world, f"{side.name}.history", {"id": ident, "lines": 1000}))["text"]
        return text if re.search(pattern, text) else None
    return await until(f"{pattern!r} in the history", look, 20, 0.5)


def _sided(do, proof) -> dict:
    made = {}
    for side in (His, Roots):
        async def ran(world, side=side):
            return await do(world, side)

        async def proved(world, got, side=side):
            await proof(world, got, side)
        made[f"{side.name}.{do.__name__.strip('_')}"] = Case(ran, proved)
    return made


async def _new(world, side):
    folder = f"{side.base}/{NASTY}"
    await sh(world.m, f"mkdir -p {shlex.quote(folder)}", side.user)
    return await new(world, side, folder)


async def _new_proof(world, ident, side):
    where = (await tmux(world, side, f"display -p -t ={ident}: '#{{pane_current_path}}'")).strip()
    row = await listed(world, ident)
    scope = (await sh(world.m, ("systemctl --user" if side is His else "systemctl")
                      + f" is-active vpcterm-{ident}.scope", side.user)).strip()
    keep(world, "new.json", {"row": row, "tmux": where, "scope": scope})
    assert where == f"{side.base}/{NASTY}" == row["folder"] and row["title"] == NASTY and scope == "active"
    assert row["root"] is (side is Roots)


async def _attach(world, side):
    ident = await new(world, side)
    screen = await attach(world, side, ident)
    await screen.type("echo vpc-$((40+2))-$(id -u)\r")
    seen = await screen.until(r"vpc-42-\d+")
    await screen.ws.close()
    return ident, seen


async def _attach_proof(world, got, side):
    ident, seen = got
    said = await tmux(world, side, f"capture-pane -p -t ={ident}:")
    uid = (await sh(world.m, "id -u", side.user)).strip()
    keep(world, "screen.txt", said)
    assert f"vpc-42-{uid}" in said and f"vpc-42-{uid}" in seen


async def _history(world, side):
    ident = await new(world, side)
    screen = await attach(world, side, ident)
    await screen.type("seq 1 200 | sed s/^/line-/\r")
    await screen.until("line-200")
    await screen.ws.close()
    return ident, await history(world, side, ident, "line-200")


async def _history_proof(world, got, side):
    ident, text = got
    said = await tmux(world, side, f"capture-pane -p -S - -t ={ident}:")
    keep(world, "history.txt", text)
    assert "line-1\n" in text and "line-1\n" in said, "what has scrolled away is gone"


async def _paste(world, side):
    ident = await new(world, side)
    screen = await attach(world, side, ident)
    await screen.until(r"\$|#")                                     # the shell is there and takes a bracketed paste
    await act(world, f"{side.name}.paste", {"id": ident, "text": "pasted 'as one' \u00fc"})
    await screen.until("pasted")
    await screen.ws.close()
    return ident


async def _paste_proof(world, ident, side):
    said = await tmux(world, side, f"capture-pane -p -t ={ident}:")
    keep(world, "screen.txt", said)
    assert "pasted 'as one' \u00fc" in said


async def _rename(world, side):
    ident = await new(world, side)
    await act(world, f"{side.name}.rename", {"id": ident, "title": "build \u00fc #[x]"})
    return ident


async def _rename_proof(world, ident, side):
    meta = (await tmux(world, side, f"display -p -t ={ident}: '#{{@meta}}'")).strip()
    said = json.loads(await sh(world.m, f"echo {meta} | base64 -d"))
    keep(world, "meta.json", said)
    assert said["title"] == "build \u00fc #[x]"
    await listed(world, ident, title=said["title"])


async def _close(world, side):
    """A program that has left the shell goes with the terminal when everything is asked for."""
    ident = await new(world, side)
    screen = await attach(world, side, ident)
    await screen.type("setsid nohup sleep 9731 >/dev/null 2>&1 &\r")

    async def runs():
        return (await world.m.run("pgrep -fx 'sleep 9731'"))[0] == 0
    await until("the program runs", runs, 20, 0.5)
    await screen.ws.close()
    await act(world, f"{side.name}.close", {"id": ident, "everything": True})
    return ident


async def _close_proof(world, ident, side):
    async def gone():
        return (await world.m.run("pgrep -fx 'sleep 9731'"))[0] != 0
    await until("what was started there has ended", gone, 40, 1)
    rc, said, error = await world.m.run(f"{side.tmux} has-session -t ={ident}", side.user)
    keep(world, "gone.txt", said + error)
    assert rc != 0


async def _terms(world):
    """Both kinds stand in one list, and they outlive the services that show them."""
    his, roots = await new(world, His, title="his one"), await new(world, Roots, title="roots one")
    await sh(world.m, "systemctl restart vpc-root")
    await sh(world.m, "systemctl --user restart vpc-agent", USER)
    await again(world)
    return his, roots, await topic(world, "terms")


async def _terms_proof(world, got):
    his, roots, found = got
    keep(world, "terms.json", found)
    by = {row["id"]: row for row in found["rows"]}
    assert by[his]["root"] is False and by[roots]["root"] is True
    assert his in await tmux(world, His, "ls") and roots in await tmux(world, Roots, "ls")


async def _folders(world):
    ident = await new(world, His, f"{HOME}/projects/demo")
    return ident, await world.d.act("term.folders", {})


async def _folders_proof(world, got):
    _, found = got
    keep(world, "folders.json", found)
    assert found["home"] == HOME and f"{HOME}/projects/demo" in found["recent"]
    assert {"name": "demo", "path": f"{HOME}/projects/demo"} in found["projects"]


CASES = {"term.folders": Case(_folders, _folders_proof), "topic.terms": Case(_terms, _terms_proof)}
for _do, _proof in ((_new, _new_proof), (_attach, _attach_proof), (_history, _history_proof), (_paste, _paste_proof),
                    (_rename, _rename_proof), (_close, _close_proof)):
    CASES |= _sided(_do, _proof)
