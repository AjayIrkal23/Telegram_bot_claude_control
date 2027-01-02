"""Puts a new token into a bot.env and leaves the other lines as they are. Root runs it as the user of the PC for
that user's own file, so it stays one file of the standard library. Never through a link that somebody laid there."""
import os
import re
import stat
import sys

LINE = re.compile(rb"^[ \t]*(?:export[ \t]+)?TELEGRAM_BOT_TOKEN[ \t]*=.*$", re.M)


def put(path: str, token: str) -> None:
    folder, name = os.path.split(path)
    here = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=here)
        except FileNotFoundError:
            old = b""
        else:
            with open(fd, "rb") as file:
                if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                    raise OSError("not a file")
                old = file.read(65536)
        line = f"TELEGRAM_BOT_TOKEN={token}".encode()
        new, found = LINE.subn(lambda match: line, old)
        if not found:
            new = old + (b"" if not old or old.endswith(b"\n") else b"\n") + line + b"\n"
        spare = f".{name}.new"
        try:
            os.unlink(spare, dir_fd=here)
        except FileNotFoundError:
            pass
        out = os.open(spare, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=here)
        with open(out, "wb") as file:
            file.write(new)
            file.flush()
            os.fsync(file.fileno())
        os.rename(spare, name, src_dir_fd=here, dst_dir_fd=here)
    finally:
        os.close(here)


if __name__ == "__main__":
    try:
        put(sys.argv[1], sys.stdin.read().strip())
    except OSError:
        sys.exit(1)
