"""Tells systemd that the agent serves and that its event loop still turns (the protocol of sd_notify). A loop that an
area has blocked says nothing: systemd then kills the agent and starts it again, and the start takes back every change
that was not kept. Without NOTIFY_SOCKET nothing happens."""
import asyncio
import contextlib
import os
import socket


class Systemd:
    def __init__(self, env=os.environ):
        """Takes its variables out of the environment, so that no child speaks for the agent."""
        address, usec, pid = (env.pop(name, "") for name in ("NOTIFY_SOCKET", "WATCHDOG_USEC", "WATCHDOG_PID"))
        self.address = "\0" + address[1:] if address.startswith("@") else address if address.startswith("/") else ""
        mine = usec.isdecimal() and pid in ("", str(os.getpid()))
        self.every = int(usec) / 2_000_000 if mine else 0.0

    def say(self, word: str) -> None:
        if self.address:
            with contextlib.suppress(OSError), socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as out:
                out.setblocking(False)
                out.sendto(word.encode(), self.address)

    async def alive(self) -> None:
        """Real time, not app.clock: systemd does not know the clock of a test."""
        while self.address and self.every:
            self.say("WATCHDOG=1")
            await asyncio.sleep(self.every)
