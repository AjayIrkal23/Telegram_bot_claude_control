"""The clipboard of Mutter comes and goes through pipes that do not wait: a plain `read` answers None while the program
at the other end still writes, and a plain `write` stops after 64 KB. And a program may promise text and never send it,
so nothing here waits longer than `silence` seconds without a sign of the other end."""
import os
import select

PART = 65536                                    # bytes


def read_all(fd: int, longest: int, silence: float) -> bytes | None:
    """Everything up to the end, or `longest` bytes. None when the other end falls silent."""
    got = bytearray()
    while len(got) < longest:
        if not select.select([fd], [], [], silence)[0]:
            return None
        part = os.read(fd, PART)
        if not part:
            break
        got += part
    return bytes(got[:longest])


def write_all(fd: int, data: bytes, silence: float) -> bool:
    """Whether the other end has taken everything."""
    os.set_blocking(fd, False)                  # else a part larger than the room in the pipe would wait for ever
    rest = memoryview(data)
    while rest:
        if not select.select([], [fd], [], silence)[1]:
            return False
        rest = rest[os.write(fd, rest[:PART]):]
    return True
