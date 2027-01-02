"""The listener for Deskflow (`vpc/screen/capture.py`): it has to go on whatever its bus or the desktop does. What it
hears from Mutter is tried in test_screen_deskflow.py."""
import asyncio
import socket

import pytest

from vpc.screen import capture


async def _nothing_there():
    raise RuntimeError("busctl did not answer in time")        # what the agent's env() raises when the bus hangs


async def _no_address():
    return {"DBUS_SESSION_BUS_ADDRESS": "nonsense"}             # dbus-fast raises an error of its own


async def _silent():
    return {"DBUS_SESSION_BUS_ADDRESS": "unix:path=silent"}     # takes the connection and never says a word


@pytest.mark.parametrize("env", [_nothing_there, _no_address, _silent])
def test_it_tries_again_after_any_error(monkeypatch, tmp_path, env):
    monkeypatch.setattr(capture, "AGAIN", 0.01)
    monkeypatch.setattr(capture, "ANSWER", 0.05)
    monkeypatch.chdir(tmp_path)
    silent = socket.socket(socket.AF_UNIX)
    silent.bind("silent")
    silent.listen(100)
    asked = []

    async def counted():
        asked.append(1)
        return await env()

    async def run():
        listener = capture.Capture()
        task = asyncio.ensure_future(listener.watch(counted))
        for _ in range(200):
            await asyncio.sleep(0.01)
            if len(asked) >= 3:
                break
        assert not task.done(), task.exception()
        assert len(asked) >= 3 and listener.state is None and not listener.listening.is_set()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):             # and the agent can still end it
            await task
    asyncio.run(run())
    silent.close()
