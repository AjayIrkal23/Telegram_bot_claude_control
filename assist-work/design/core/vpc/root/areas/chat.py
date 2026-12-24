"""His yes for files in the chat (contracts 22.5): vpc.chat.files, and `read chat`, which the agent asks each time.

It lives in memory only, so a restart ends it, and Lock everything and Turn off end it at once."""
import secrets

from vpc.common.protocol import VpcError


class Yes:
    def __init__(self, clock):
        self.clock = clock
        self.lock()

    def lock(self) -> None:
        """`locks` is another word after every Lock everything: a sending that began before it has to stop."""
        self.until, self.word, self.locks = None, None, secrets.token_hex(8)

    def give(self, minutes: int) -> None:
        self.until, self.word = self.clock.now() + 60 * minutes, secrets.token_hex(8)

    def read(self) -> dict:
        """`until` is the time of day for the page; `word` tells this yes from every other."""
        if self.until is None or self.clock.now() >= self.until:
            self.until = self.word = None
            return {"until": None, "word": None, "locks": self.locks}
        return {"until": self.clock.to_wall(self.until), "word": self.word, "locks": self.locks}


def setup(core) -> None:
    core.chat_files = Yes(core.clock)
    core.on_lock.append(core.chat_files.lock)


async def _allow(rctx, args, secret) -> dict:
    if rctx.proof is None:              # a proof from before counts for other actions while `danger_minutes` lasts
        raise VpcError("need_pin", "The PIN is needed for this.")
    rctx.core.chat_files.give(int(args["minutes"]))
    return {"until": rctx.core.chat_files.read()["until"]}


async def _read(rctx) -> dict:
    return rctx.core.chat_files.read()


VERBS = {"vpc.chat.files": _allow}
READS = {"chat": _read}
