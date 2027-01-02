"""The sockets from the kernel (netlink) and whose they are. One test talks to the real kernel about a connection on
127.0.0.1 that the test itself holds; nothing leaves the PC."""
import ipaddress
import os
import socket
import struct

import pytest
from vpc.agent.network import owners, sockdiag


def attribute(kind: int, value: bytes) -> bytes:
    return struct.pack("=HH", 4 + len(value), kind) + value + bytes(-len(value) % 4)


def message(family, peer, inode, sent, received, group, cookie=0x1a2b):
    body = bytearray(72)
    body[0] = family
    packed = ipaddress.ip_address(peer).packed
    body[24:24 + len(packed)] = packed
    body[44:52] = cookie.to_bytes(8, "little")
    body[68:72] = struct.pack("=I", inode)
    info = bytearray(232)
    info[120:136] = struct.pack("=QQ", sent, received)
    body += attribute(8, b"\x00")                          # another attribute, of one byte: the next one is aligned
    body += attribute(sockdiag.INFO, bytes(info)) + attribute(sockdiag.CGROUP_ID, struct.pack("=Q", group))
    return struct.pack("=IHHII", 16 + len(body), sockdiag.BY_FAMILY, 2, 1, 0) + bytes(body)


DONE = struct.pack("=IHHII", 20, sockdiag.DONE, 2, 1, 0) + bytes(4)


def test_an_answer_of_the_kernel_is_read_field_by_field():
    data = message(socket.AF_INET, "140.82.112.3", 101, 5000, 9000, 77) + message(
        socket.AF_INET6, "::ffff:192.168.1.5", 102, 1, 2, 0, cookie=0x9)
    rows, done = sockdiag.parse(data)
    assert not done and rows[0] == {"sk": "1a2b", "peer": ipaddress.ip_address("140.82.112.3"), "inode": 101,
                                    "sent": 5000, "received": 9000, "group": 77}
    assert rows[1]["peer"] == ipaddress.ip_address("192.168.1.5")          # a mapped address is the IPv4 one
    assert sockdiag.parse(DONE) == ([], True)
    with pytest.raises(OSError):
        sockdiag.parse(struct.pack("=IHHII", 20, sockdiag.ERROR, 0, 1, 0) + bytes(4))


def test_the_request_asks_for_connected_tcp_with_its_counters():
    asked = sockdiag.request(socket.AF_INET6, 2)
    length, kind, flags, number, _ = struct.unpack_from("=IHHII", asked)
    assert (length, kind, flags, number) == (72, 20, 0x301, 2)
    family, protocol, wanted, _, states = struct.unpack_from("=BBBBI", asked, 16)
    assert (family, protocol, wanted) == (socket.AF_INET6, socket.IPPROTO_TCP, 2)
    assert states & (1 << 1) and not states & (1 << 10) and not states & (1 << 6)        # no listener, no time-wait


def test_the_real_kernel_counts_a_connection_of_this_test_and_names_its_group():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        with socket.create_connection(server.getsockname()) as client:
            peer, _ = server.accept()
            with peer:
                client.sendall(bytes(100_000))
                got = 0
                while got < 100_000:
                    got += len(peer.recv(1 << 16))
                peer.sendall(b"thanks")
                assert client.recv(6) == b"thanks"
                rows = {one["inode"]: one for one in sockdiag.dump()}
                mine = rows[os.fstat(client.fileno()).st_ino]
                theirs = rows[os.fstat(peer.fileno()).st_ino]
    assert 100_000 <= mine["sent"] <= 100_001 and mine["received"] == 6
    assert 100_000 <= theirs["received"] <= 100_001
    assert str(mine["peer"]) == "127.0.0.1" and mine["sk"] != theirs["sk"]
    with open("/proc/self/cgroup", encoding="utf-8") as file:
        own = file.read().strip().split("::", 1)[1]
    assert owners.Groups().path(mine["group"]) == own


def test_the_group_folders_are_walked_again_only_after_a_while(tmp_path, monkeypatch):
    monkeypatch.setattr(owners, "CGROUP", str(tmp_path))
    (tmp_path / "a.service").mkdir()
    now = [0.0]
    groups = owners.Groups(lambda: now[0])
    assert groups.path(os.stat(tmp_path / "a.service").st_ino) == "/a.service"
    (tmp_path / "b.service").mkdir()
    new = os.stat(tmp_path / "b.service").st_ino
    assert groups.path(new) == ""                       # not yet: a walk costs
    now[0] = 10.0
    assert groups.path(new) == "/b.service"


def tree(tmp_path, monkeypatch, programs):
    """programs: {pid: (name, [socket inodes]) or None for one of another user}, all in the group /g."""
    (tmp_path / "groups" / "g").mkdir(parents=True)
    (tmp_path / "groups" / "g" / "cgroup.procs").write_text("".join(f"{pid}\n" for pid in programs))
    for pid, program in programs.items():
        folder = tmp_path / "proc" / str(pid)
        folder.mkdir(parents=True)
        if program:
            (folder / "comm").write_text(program[0] + "\n")
            (folder / "fd").mkdir()
            for number, inode in enumerate(program[1]):
                (folder / "fd" / str(number)).symlink_to(f"socket:[{inode}]")
            (folder / "fd" / "99").symlink_to("/dev/null")
    monkeypatch.setattr(owners, "CGROUP", str(tmp_path / "groups"))
    monkeypatch.setattr(owners, "PROC", str(tmp_path / "proc"))


def test_each_socket_is_looked_for_once_and_the_one_of_another_user_stays_unnamed(tmp_path, monkeypatch):
    tree(tmp_path, monkeypatch, {5: None, 6: ("chrome", [1, 2]), 7: ("curl", [3])})
    known = owners.Owners()
    known.find({"/g": {1, 3, 4}}, {1, 2, 3, 4})
    assert known.names == {1: "chrome", 3: "curl", 4: ""} and known.holders == {"6", "7"}
    looked = []
    monkeypatch.setattr(known, "_look", lambda group, wanted: looked.append(set(wanted)))
    known.find({"/g": {1, 3, 4}}, {1, 2, 3, 4})
    assert looked == []                                             # nothing new, nothing is opened
    known.find({"/g": {1, 8}}, {1, 8})
    assert looked == [{8}] and set(known.names) == {1, 8}           # what has gone is forgotten


def test_a_handle_that_closes_while_it_is_read_hides_no_other_socket(tmp_path, monkeypatch):
    tree(tmp_path, monkeypatch, {6: ("chrome", [1, 2])})
    real, closed = os.readlink, []

    def readlink(path):
        if not closed:
            closed.append(path)
            raise FileNotFoundError(path)
        return real(path)
    monkeypatch.setattr(owners.os, "readlink", readlink)
    known = owners.Owners()
    known.find({"/g": {1, 2}}, {1, 2})
    assert "chrome" in known.names.values()


def test_a_program_installed_as_a_numbered_version_is_named_by_its_product(tmp_path, monkeypatch):
    tree(tmp_path, monkeypatch, {6: ("2.1.358", [1]), 7: ("2.0", [2])})     # Claude Code, and one that is just a number
    (tmp_path / "proc" / "6" / "exe").symlink_to("/home/x/.local/share/claude/versions/2.1.358")
    (tmp_path / "proc" / "7" / "exe").symlink_to("/usr/bin/2.0")
    known = owners.Owners()
    known.find({"/g": {1, 2}}, {1, 2})
    assert known.names == {1: "claude", 2: "2.0"}


def test_a_program_that_held_a_socket_is_looked_into_first(tmp_path, monkeypatch):
    tree(tmp_path, monkeypatch, {5: ("idle", []), 6: ("chrome", [1, 2])})
    known = owners.Owners()
    known.find({"/g": {1}}, {1, 2})
    opened = []
    real = os.scandir
    monkeypatch.setattr(owners.os, "scandir", lambda path: (opened.append(path), real(path))[1])
    known.find({"/g": {2}}, {1, 2})
    assert opened == [f"{owners.PROC}/6/fd"] and known.names[2] == "chrome"
