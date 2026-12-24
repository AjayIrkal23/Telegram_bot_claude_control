"""Lines that come faster than a phone can draw them (journal, container output): gathered for half a second, at most
200 of them sent, the older ones counted. A slow browser slows only the sending, never the reading, so nothing grows."""
import asyncio
from collections import deque

CAP, EVERY = 200, 0.5


async def pump(produce, parse, emit, cap: int = CAP, every: float = EVERY) -> None:
    """produce(push) reads and calls push(raw) until it is done or cancelled; parse(raw) makes a row, or None;
    emit(rows, skipped) sends a batch. The first one is sent even when it is empty, so that the page says so."""
    held: deque = deque(maxlen=cap)
    count = 0

    def push(raw) -> None:
        nonlocal count
        held.append(raw)
        count += 1

    reader = asyncio.ensure_future(produce(push))
    try:
        first = True
        while True:
            await asyncio.wait({reader}, timeout=every)
            done = reader.done()
            if count or first:
                rows = [row for raw in held if (row := parse(raw)) is not None]
                skipped = count - len(held)
                held.clear()
                count, first = 0, False
                await emit(rows, skipped)
            if done:
                reader.result()
                return
    finally:
        reader.cancel()
        await asyncio.wait({reader})            # what produce started ends before the stream does
