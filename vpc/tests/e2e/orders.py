"""What the Playwright world tells a running stack: one line of JSON in, one line of JSON out. What is only a file (the
clock, the logs of commands and actions, what the Bot API got, the fixtures) the world reads and writes itself."""
import asyncio
import sys
import time
from collections import Counter
from pathlib import Path


def run(stack, order: dict) -> dict:
    """{"do": …, "pc": …} -> {"data": …} or {"error": …}."""
    try:
        return {"data": _do(stack, order)}
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        return {"error": f"{type(error).__name__}: {error}"}


def _do(stack, order: dict):
    do = order["do"]
    pc = stack.pcs[order["pc"]] if "pc" in order else None
    if do == "admin":
        return pc.admin(order["cmd"], **order.get("args", {}))
    if do == "chat":
        return pc.chat(order["cmd"], **order.get("args", {}))
    if do == "stop":
        return pc.stop()
    if do == "start":
        pc.start_root()
        return pc.start_agent()
    if do == "front":
        stack.end("front")
        return stack.start_front()
    if do == "init_data":
        now = time.time() + float(stack.clock.read_text())
        return stack.telegram.init_data(now, **({"user": order["user"]} if "user" in order else {}))
    if do == "logs":
        return stack.logs()
    if do == "add":
        return stack.add(order["name"])
    if do == "guess":
        return asyncio.run(_guess(stack, order["tries"], order["password"]))
    if do == "trust":
        return asyncio.run(_trust(stack))
    raise ValueError(f"no such order: {do}")


def _login_tests():
    """The browser and the phone of the login tests (vpc/tests/data/login): the same words as the page sends."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from vpc.tests.data.login import world
    return world


async def _trust(stack) -> None:
    """girni takes the passes of mercy, and mercy gives them (contracts 25.3), each from a phone of its own."""
    login = _login_tests()
    async with login.phone(stack) as mine, login.phone(stack, login.OTHER) as theirs:
        await login.trusted(stack, mine, theirs)


async def _guess(stack, tries: int, password: str) -> dict[str, int]:
    """Strangers at the web login of the first PC: one try each, from fifty addresses of this machine -> how often each
    answer came."""
    Web = _login_tests().Web
    codes: Counter = Counter()
    for number in range(tries):
        async with Web(stack, addr=f"127.0.1.{number % 50 + 1}") as stranger:
            answer = await stranger.login(password=password)
            codes[answer.get("code", answer["t"])] += 1
    return dict(codes)
