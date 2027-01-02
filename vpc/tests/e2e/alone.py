"""Runs a program of the stack so that no name leads off this machine: the names of the stack's PCs lead to its front,
every other name leads nowhere. Without it an agent dials the other PC at its real address, which is a server of the
owner. `python [-I] alone.py <program.py> [arguments]`, with VPC_E2E_FRONT (port) and VPC_E2E_HOSTS (names, commas)."""
import os
import runpy
import socket
import sys

LOCAL = (None, "", "localhost", "127.0.0.1", "::1", "0.0.0.0", "::")


def keep_home(port: int, hosts: set[str]) -> None:
    real = socket.getaddrinfo

    def getaddrinfo(host, service, *args, **kwargs):
        name = host.decode() if isinstance(host, bytes) else host
        if name in hosts:
            return real("127.0.0.1", port, *args, **kwargs)
        if name in LOCAL or (name or "").startswith("127."):
            return real(host, service, *args, **kwargs)
        raise socket.gaierror(socket.EAI_NONAME, f"the stack of the end-to-end run reaches nothing outside: {name}")

    socket.getaddrinfo = getaddrinfo


def main() -> None:
    keep_home(int(os.environ["VPC_E2E_FRONT"]), set(os.environ["VPC_E2E_HOSTS"].split(",")))
    program = sys.argv[1]
    sys.argv = sys.argv[1:]
    sys.path[0] = os.path.dirname(program)
    runpy.run_path(program, run_name="__main__")


if __name__ == "__main__":
    main()
