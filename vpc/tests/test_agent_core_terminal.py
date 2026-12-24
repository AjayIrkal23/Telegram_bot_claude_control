"""A real terminal behind /ws/term, with the shared bridge: a view ends in every way there is, the terminal goes on."""
import asyncio
import json
import subprocess

from test_agent_core_world import World, eventually

from vpc.common.ptybridge import Viewer


def test_a_terminal_goes_on_when_its_view_ends(tmux):
    argv, env = tmux
    subprocess.run([*argv, "new-session", "-d", "-s", "t1", "-x", "80", "-y", "24", "/bin/sh"], env=env, check=True)

    async def attach(ctx, args):
        return {"ticket": ctx.ticket("term", args)}

    async def serve(ctx, ws, params):
        viewer = Viewer([*argv, "attach", "-t", "t1"], env, params["cols"], params["rows"],
                        lambda data: ctx.app.spawn(ws.send_bytes(data)))
        try:
            async for message in ws:
                viewer.write(message.data)
        finally:
            viewer.close()

    def views() -> int:
        return len(subprocess.run([*argv, "list-clients"], env=env, capture_output=True, text=True).stdout.splitlines())

    async def run():
        areas = {"x": {"HANDLERS": {"term.attach": attach}, "SOCKETS": {"term": serve}}}
        async with World(areas=areas) as w:
            for number, end in enumerate((lambda ws: ws._conn.transport.abort(), lambda ws: w.root.event("lock_all"),
                                          lambda ws: w.root.event("off"))):
                b = await w.browser(unlocked=True)
                ticket = (await b.req("term.attach", id="t1", cols=80, rows=24))["data"]["ticket"]
                ws = await w.socket("/ws/term")
                await ws.send_str(json.dumps({"ticket": ticket}))
                await ws.send_bytes(f"echo vpc-{number}-$((6*7))\r".encode())
                seen = b""
                while f"vpc-{number}-42".encode() not in seen:
                    seen += (await asyncio.wait_for(ws.receive(), 5)).data
                assert views() == 1
                end(ws)
                await eventually(lambda: views() == 0)
                assert subprocess.run([*argv, "has-session", "-t", "t1"], env=env).returncode == 0
            await eventually(lambda: not w.app.sessions)        # off: no browser is left either
    asyncio.run(run())
