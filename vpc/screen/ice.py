"""The addresses of the direct path: what GStreamer would do about them by itself, and must not. It looks names up in the
thread that also sends our own addresses and that `set_state` waits for (1.20), and it asks the router to open ports."""
import ctypes as c
import ipaddress
import socket
import sys

_lib = c.CDLL("libgobject-2.0.so.0")
for _call in (_lib.g_object_get, _lib.g_object_set, _lib.g_object_unref):
    _call.restype = None
c.pythonapi.PyCapsule_GetPointer.restype = c.c_void_p
c.pythonapi.PyCapsule_GetPointer.argtypes = [c.py_object, c.c_char_p]


def numbered(fields: list[str]) -> bool:
    """Whether the address in a candidate (split into its words) is a number."""
    try:
        return bool(ipaddress.ip_address(fields[4]))
    except (IndexError, ValueError):
        return False


def number_of(name: str) -> str | None:
    """Takes as long as the name server likes, so only in a thread of its own."""
    try:
        found = socket.getaddrinfo(name, None, type=socket.SOCK_DGRAM)
    except (OSError, ValueError):                          # a name may also be hostile: too long, or with a zero in it
        return None
    return min(found, key=lambda one: one[0] != socket.AF_INET)[4][0]       # IPv4 first: no zone to lose


def prepare(webrtcbin) -> None:
    """Turns off what libnice has on. UPnP: the router opens ports to this PC for the whole internet, without an end, and
    nobody closes them. TCP: two of three addresses are for it, and for each address, ours or the other's, libnice lists
    all networks of the PC again: with 60 of Docker ours came after 2.5 of the 4 seconds. The socket is TCP already.
    Through plain calls, because PyGObject would take over the only reference to the agent and free it."""
    ice, agent = c.c_void_p(), c.c_void_p()
    pointer = c.c_void_p(c.pythonapi.PyCapsule_GetPointer(webrtcbin.__gpointer__, None))
    _lib.g_object_get(pointer, b"ice-agent", c.byref(ice), None)
    if ice:
        _lib.g_object_get(ice, b"agent", c.byref(agent), None)
        if agent:
            for what in (b"upnp", b"ice-tcp"):
                _lib.g_object_set(agent, what, c.c_int(0), None)
            _lib.g_object_unref(agent)
        _lib.g_object_unref(ice)
    if not agent:
        print("vpc-screen: the direct path may ask the router to open ports", file=sys.stderr, flush=True)
