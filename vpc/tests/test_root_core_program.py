"""vpc-root as a process of its own, killed and started again."""

import json
import signal
import socket
import subprocess
import sys

from vpc.root import main
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, telegram  # noqa: F401


class Process:
    def __init__(self, it):
        self.it = it

    def __enter__(self):
        self.env = {"VPC_TEST": "1", "VPC_ROOT_CONFIG": str(self.it.folder / "root.json"), "PATH": "/usr/bin"}
        self.child = subprocess.Popen([sys.executable, "-I", "-B", main.__file__], env=self.env, stderr=subprocess.PIPE)
        for _ in range(200):
            try:
                self.ask("hello")
                return self
            except OSError:
                __import__("time").sleep(0.05)
        raise AssertionError("vpc-root did not start")

    def __exit__(self, *_):
        self.child.kill()
        self.child.communicate()

    def ask(self, op: str, **given):
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(10)
            conn.connect(self.it.settings["root_socket"])
            conn.sendall(json.dumps({"id": 1, "op": op, **given}).encode() + b"\n")
            return json.loads(conn.makefile("rb").readline())


def test_a_real_vpc_root_counts_on_after_it_was_killed(lab):
    it = lab()
    phone = it.phone()

    def unlock(process, pin: str) -> dict:
        nonce = process.ask("nonce")["data"]["nonce"]
        got = process.ask(
            "auth",
            nonce=nonce,
            device=it.browser("device", name="phone"),
            platform="android",
            sig=it.browser("auth", name="phone", host=it.host, nonce=nonce),
            addr="",
            origin=phone.origin,
        )
        phone.number += 1
        root_pub = process.ask("hello")["data"]["root_pub"]
        sid = got["data"]["sid"]
        return process.ask(
            "unlock",
            sid=sid,
            seal=it.browser("seal", root_pub=root_pub, sid=sid, host=it.host, plain={"n": phone.number, "pin": pin}),
        )

    with Process(it) as process:
        assert process.ask("admin", cmd="pin", new_pin=PIN)["ok"]
        code = process.ask("admin", cmd="pair")["data"]["code"]
        nonce = process.ask("nonce")["data"]["nonce"]
        assert process.ask(
            "pair",
            nonce=nonce,
            pub=it.browser("pub", name="phone"),
            label="x",
            platform="browser",
            addr="",
            mac=it.browser("pair_mac", name="phone", host=it.host, secret=code),
            origin=phone.origin,
        )["ok"]
    left = []
    for _ in range(5):
        with Process(it) as process:  # kill -9 after each
            left.append(unlock(process, "999111"))
    assert [answer["code"] for answer in left] == ["wrong_pin"] * 4 + ["locked_out"]
    with Process(it) as process:
        assert unlock(process, PIN)["code"] == "locked_out"
        assert process.ask("admin", cmd="log", verify=True)["data"]["ok"]
        second = subprocess.run(process.child.args, env=process.env, capture_output=True, timeout=20)
        assert second.returncode == 1 and b"another vpc-root is running" in second.stderr
        process.child.send_signal(signal.SIGTERM)
        assert process.child.wait(10) == 0


def test_without_its_settings_it_does_not_start(tmp_path):
    for text in (None, "{", "{}", '{"pc": "mercy"}', "[]", '"mercy"'):
        if text is not None:
            (tmp_path / "root.json").write_text(text)
        done = subprocess.run(
            [sys.executable, "-I", "-B", main.__file__],
            capture_output=True,
            timeout=20,
            env={"VPC_TEST": "1", "VPC_ROOT_CONFIG": str(tmp_path / "root.json")},
        )
        assert done.returncode == 1 and b"cannot start" in done.stderr and b"Traceback" not in done.stderr
