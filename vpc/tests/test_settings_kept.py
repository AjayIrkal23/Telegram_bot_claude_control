"""What the PC did not store is said: the helper runs against a real dconf-service on a private bus, with a home of its
own under /tmp, and the folder of the database, or the service, is taken away."""
import asyncio
import json
import shutil
import subprocess

import pytest
from data.desktop.bus import Bus
from data.desktop.listing import machine, one, run, set_  # noqa: F401  (machine is a fixture)
from data.desktop.private import private_env

from vpc.agent.areas import settings
from vpc.agent.context import VpcError, local_ctx
from vpc.agent.desktop import gs, write

SIZE =("org.gnome.desktop.interface", "cursor-size", None)


@pytest.fixture
def dconf(tmp_path, monkeypatch):
    """(ctx, environment, the service): a desktop whose settings lie in a dconf of its own."""
    with Bus(tmp_path) as bus:
        service = bus.dconf()
        ctx = local_ctx({"pc": "girni", "host": "g", "state_dir": str(tmp_path / "state")})
        yield ctx, private_env(tmp_path) | bus.env, service


def size(ctx, env) -> int:
    return asyncio.run(gs.batch(ctx, [gs.op("read", SIZE)], env))[0]["value"]


@pytest.mark.parametrize("gone", ["folder", "service"])
def test_a_value_that_dconf_could_not_store_is_never_called_done(dconf, tmp_path, gone):
    ctx, env, service = dconf
    asyncio.run(write.apply(ctx, env, [gs.op("write", SIZE, value=48)]))
    assert size(ctx, env) == 48
    if gone == "folder":
        (tmp_path / "config" / "dconf").chmod(0o500)        # as with a full disk: the service cannot replace the file
    else:
        service.kill()
        service.wait()
    try:
        for op in (gs.op("write", SIZE, value=96), gs.op("reset", SIZE)):
            with pytest.raises(VpcError, match="did not keep"):
                asyncio.run(write.apply(ctx, env, [op]))
            assert size(ctx, env) == 48
    finally:
        (tmp_path / "config" / "dconf").chmod(0o700)


@pytest.mark.skipif(not shutil.which("dconf"), reason="not here: dconf")
def test_a_key_that_the_administrator_has_locked_is_grey_and_refused(dconf, tmp_path, monkeypatch):
    ctx, env, _ = dconf
    (tmp_path / "keys" / "locks").mkdir(parents=True)
    (tmp_path / "keys" / "size").write_text("[org/gnome/desktop/interface]\ntext-scaling-factor=1.25\n")
    (tmp_path / "keys" / "locks" / "size").write_text("/org/gnome/desktop/interface/text-scaling-factor\n")
    subprocess.run(["dconf", "compile", str(tmp_path / "locked"), str(tmp_path / "keys")], env=env, check=True)
    (tmp_path / "profile").write_text(f"user-db:user\nfile-db:{tmp_path}/locked\n")
    env = env | {"DCONF_PROFILE": str(tmp_path / "profile"), "XDG_SESSION_TYPE": "wayland"}
    text = ("org.gnome.desktop.interface", "text-scaling-factor", None)
    ops = [gs.op("write", text, value=2.0), gs.op("reset", text), gs.op("read", text)]
    write_, reset, found = asyncio.run(gs.batch(ctx, ops, env))
    assert write_ == reset == {"ok": False, "why": "readonly"} and found["value"] == 1.25

    async def session():
        return env
    monkeypatch.setattr(ctx, "env", session)
    row, = [one for one in asyncio.run(settings.listing(ctx, {"panel": "accessibility"})) if one["id"] == "a.text"]
    assert row["absent"] == "This setting is locked on this PC." and row["value"] is None
    with pytest.raises(VpcError) as error:
        asyncio.run(settings.set_(ctx, {"id": "a.text", "value": "2.0"}))
    assert error.value.code == "not_supported"


def test_a_reset_that_did_not_happen_is_said(machine, monkeypatch):  # noqa: F811
    async def go():
        await set_(machine, "ws.count", 9)
        real = gs.batch

        async def deaf(ctx, ops, env=None):
            return await real(ctx, [op | {"op": "read"} if op["op"] == "reset" else op for op in ops], env)
        monkeypatch.setattr(gs, "batch", deaf)
        with pytest.raises(VpcError, match="did not keep"):
            await settings.reset(machine.ctx, {"id": "ws.count"})
        assert (await one(machine, "multitasking", "ws.count"))["value"] == 9
    run(go())


def test_the_answer_of_the_helper_names_the_default(machine):  # noqa: F811
    found, = run(gs.batch(machine.ctx, [gs.op("write", SIZE, value=48), gs.op("read", SIZE)]))[1:]
    assert found["value"] == 48 and found["default"] == 24 and json.dumps(found)
