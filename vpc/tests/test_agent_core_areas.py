"""Areas that are broken, missing or slow; ctx without a browser; programs; settings and small files."""
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import pytest
from test_agent_core_jobs import _alive, _group
from test_agent_core_world import World, eventually, in_world

from vpc.agent import areas as areas_package
from vpc.agent import config, env
from vpc.agent.areas import Areas
from vpc.agent.context import Stream, Topic, VpcError, local_ctx
from vpc.common import registry


def test_a_broken_area_costs_only_itself(tmp_path, monkeypatch):
    for name, text in {"good": "from vpc.agent.context import Topic\nasync def f(ctx, args): return 1\n"
                               "HANDLERS = {'svc.user': f}\nTOPICS = {'pm2': Topic(5, f)}",
                       "data": "ROWS = [1]", "syntax": "def (", "gone": "import no_such_module",
                       "leaves": "raise SystemExit(3)", "odd": "HANDLERS = ['x']\nTOPICS = {'live': 5}",
                       "twice": "async def g(ctx, args): return 2\nHANDLERS = {'svc.user': g, 'proc.nice': g}"}.items():
        (tmp_path / f"{name}.py").write_text(text)
    monkeypatch.setattr(areas_package, "__path__", [str(tmp_path)])
    found = Areas()
    assert set(found.modules) == {"good", "data", "odd", "twice"}
    assert set(found.handlers) == {"svc.user", "proc.nice"} and set(found.topics) == {"pm2"}
    assert asyncio.run(found.handlers["svc.user"](None, None)) == 1             # the first one stays
    for name in ("good", "data", "odd", "twice"):
        sys.modules.pop(f"vpc.agent.areas.{name}", None)


def test_the_real_areas_load():
    found = Areas()
    assert "core" in found.modules
    assert set(found.handlers) <= set(registry.load()) and set(found.topics) <= set(registry.TOPICS)
    assert {"vpc.prefs.set", "change.keep", "change.undo", "job.cancel"} <= set(found.handlers)
    assert {"devices", "jobs"} <= set(found.topics)


def test_setup_and_teardown():
    seen = []

    async def setup(app):
        seen.append(("setup", app.ctx.pc, app.ctx.sid))

    async def teardown(app):
        seen.append(("teardown", app.pc, None))

    async def breaks(app):
        raise RuntimeError("inside")

    async def run():
        async with World(areas={"bad": {"setup": breaks, "teardown": breaks},
                                "good": {"setup": setup, "teardown": teardown}}) as w:
            assert (await w.browser()).ready
    asyncio.run(run())
    assert seen == [("setup", "mercy", None), ("teardown", "mercy", None)]


def test_what_an_area_may_use_without_a_browser():
    """contracts 18, `setup(app)`: the watcher of notifications lives on this."""
    async def live(ctx, args):
        return {"cpu": 1}

    async def run():
        async with World(areas={"x": {"TOPICS": {"live": Topic(1, live), "jobs": Stream(live)}}}, core=False) as w:
            app = w.app
            assert await app.topics.read_once("live") == {"cpu": 1}
            with pytest.raises(VpcError):
                await app.topics.read_once("jobs")
            assert app.jobs.rows() == [] and app.off is False and app.state_dir == w.dir
            done = asyncio.Event()

            async def later():
                await app.clock.sleep(600)
                done.set()
            app.spawn(later())
            await asyncio.sleep(0.05)
            w.later(601)
            await eventually(done.is_set)
            w.root.answers.update(forward=True, notice=True, read={"wanted": ["job"]})
            assert await app.ctx.root.read("push") == {"wanted": ["job"]}
            await app.ctx.root.forward("Mail", "Hello", "text", chat=False)
            await app.ctx.root.notice("disk", "The disk / is nearly full.", view="overview", tag="disk:/")
            assert w.root.of("forward")[0] | {"id": 0} == {
                "id": 0, "op": "forward", "app": "Mail", "title": "Hello", "body": "text", "chat": False}
            assert w.root.of("notice")[0] | {"id": 0} == {
                "id": 0, "op": "notice", "kind": "disk", "text": "The disk / is nearly full.", "view": "overview",
                "tag": "disk:/", "silent": False}
    asyncio.run(run())


def test_an_area_that_hangs_does_not_hold_the_others(monkeypatch):
    monkeypatch.setattr(areas_package, "WAIT", 0.2)
    monkeypatch.setattr(areas_package, "CAPS_WAIT", 0.2)

    async def hangs(_):
        await asyncio.sleep(3600)

    async def caps(ctx):
        return {"wifi": True}

    async def run():
        bad = {"setup": hangs, "caps": hangs, "teardown": hangs}
        async with World(areas={"bad": bad, "good": {"caps": caps}}) as w:
            assert (await w.browser()).ready["caps"]["wifi"] is True
    asyncio.run(run())


# ctx without a browser, programs

def test_one_handler_without_the_loader(tmp_path):
    """How the tests of an area call one of its actions."""
    async def handler(ctx, args):
        rc, out, _ = await ctx.run(["/bin/echo", ctx.pc, args["x"]])
        return {"rc": rc, "out": out, "env": (await ctx.env())["VPCT"], "sid": ctx.sid, "active": ctx.active("screen"),
                "state": ctx.config["state_dir"]}
    ctx = local_ctx({"pc": "mercy", "host": "pc.docketrun.in", "state_dir": str(tmp_path), "env": {"VPCT": "1"}})
    assert asyncio.run(handler(ctx, {"x": "$HOME"})) == {
        "rc": 0, "out": "mercy $HOME\n", "env": "1", "sid": None, "active": 0, "state": str(tmp_path)}

    async def without_root():
        await ctx.root.log("use", {})                           # says nothing: there is no vpc-root here
        with pytest.raises(VpcError):
            await ctx.root.read("smart")
        ticket = ctx.ticket("term", {"id": "t1"})
        assert ctx.app.sockets.take(ticket, "screen")[1] == {}
        ticket = ctx.ticket("term", {"id": "t1"})
        assert ctx.app.sockets.take(ticket, "term")[1] == {"id": "t1"}
        with pytest.raises(VpcError) as error:                  # they do not pile up without end
            for _ in range(300):
                ctx.ticket("term", {"id": "t1"})
        assert error.value.code == "busy"
    asyncio.run(without_root())


def test_programs():
    async def run():
        assert await env.run(["/bin/cat"], stdin="ä") == (0, "ä", "")
        assert (await env.run(["/bin/sh", "-c", "echo $A; exit 3"], env={"A": "b"}))[:2] == (3, "b\n")
        with pytest.raises(VpcError) as error:
            await env.run(["no-such-program"])
        assert error.value.code == "not_supported"
        began = time.monotonic()
        mine = os.getpid()                                      # others on this PC sleep too
        with pytest.raises(VpcError) as error:                  # also what a program leaves behind with its pipe open
            await env.run(["/bin/sh", "-c", f"sleep 301.{mine} & echo x"], timeout=0.3)
        assert error.value.code == "timeout" and time.monotonic() - began < 5
        assert _group(f"sleep 301.{mine}") is None
        with pytest.raises(VpcError):                           # one that does not want to end
            await env.run(["/bin/sh", "-c", f"trap '' TERM; sleep 304.{mine}"], timeout=0.3)
        assert _group(f"sleep 304.{mine}") is None
        task = asyncio.ensure_future(env.run(["/bin/sleep", f"302.{mine}"]))
        group = await eventually(lambda: _group(f"/bin/sleep 302.{mine}"))
        task.cancel()
        await asyncio.wait({task})
        assert not _alive(group)
    asyncio.run(run())


def test_test_keys_hold_only_in_test_mode(tmp_path, monkeypatch):
    path = tmp_path / "agent.json"
    path.write_text(json.dumps({"pc": "mercy", "state_dir": "/x", "clock": "/y", "screen_cmd": ["z"],
                                "door_bin": "/d"}))
    monkeypatch.setenv("VPC_AGENT_CONFIG", str(path))
    monkeypatch.setenv("VPC_TEST", "1")
    assert config.load()["clock"] == "/y"
    monkeypatch.delenv("VPC_TEST")
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".config/vpc").mkdir(parents=True)
    path.rename(tmp_path / ".config/vpc/agent.json")
    assert {key for key in config.load()} == {"pc", "path"}


@in_world()
async def test_a_preference_that_could_not_be_sent_back_is_refused(w):
    b = await w.browser(unlocked=True)
    for value in ("NaN", "Infinity", "1e999", "[" * 30 + "]" * 30, "[" * 3000, "nonsense"):
        assert (await b.req("vpc.prefs.set", key="haptics", value=value))["code"] == "bad_args", value
    assert (await b.req("vpc.prefs.set", key="haptics", value='{"a":[1,{"b":2}]}'))["ok"]
    assert (await w.browser()).ready["prefs"] == {"haptics": {"a": [1, {"b": 2}]}}      # and he can log in


def test_a_state_file_is_whole_and_private(tmp_path):
    path = str(tmp_path / "sub" / "x.json")
    saved = config.Saved(path)
    saved["a"] = [1]
    assert os.stat(path).st_mode & 0o777 == 0o600 and os.stat(tmp_path / "sub").st_mode & 0o777 == 0o700
    with pytest.raises(TypeError):
        saved["b"] = object()
    assert config.Saved(path) == {"a": [1]} and os.listdir(tmp_path / "sub") == ["x.json"]
    Path(path).write_text("{broken")
    assert config.Saved(path) == {}
