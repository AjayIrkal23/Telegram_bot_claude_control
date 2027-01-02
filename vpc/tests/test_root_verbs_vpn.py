"""net.vpn.*, net.warp, net.hosts.set: each can take the whole link over, so each goes back unless he keeps it."""

from pathlib import Path

import pytest

from vpc.common.protocol import b64u
from vpc.root.verbs import nm, putback
from vpc.tests.data.root_verbs.network import (
    ALONE,
    CAFE,
    NOBODY,
    OVPN,
    WG,
    made,  # noqa: F401
    note,
    profiles,
    writes,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import states

KEY = b"[Interface]\nPrivateKey = GEHEIM=\n"
NEW = "0b9f4a52-3f0a-4a77-8a63-2f6a7f0e5d11"


@pytest.mark.parametrize("uuid", [WG, OVPN])
@scenario
async def test_up(lab, uuid):
    async with lab(answers=ALONE) as it:
        assert (await it.verb("net.vpn.up", {"uuid": uuid}))["change"]["kind"] == "rev"
        await made(it)
        assert writes(it) == [["nmcli", "-w", "30", "connection", "up", "uuid", uuid]]
        assert note(it)["undo"]["run"] == [nm.back("vpn", uuid, "down")]
        await refused(it.verb("net.vpn.down", {"uuid": uuid}), "busy")


@scenario
async def test_down(lab):
    async with lab(answers=[profiles(wg="wg0"), *ALONE]) as it:
        await it.verb("net.vpn.down", {"uuid": WG})
        await made(it)
        assert writes(it) == [["nmcli", "-w", "30", "connection", "down", "uuid", WG]]
        assert note(it)["undo"]["run"] == [nm.back("vpn", WG, "up")]


@scenario
async def test_what_is_no_vpn_or_is_there_already(lab):
    async with lab(answers=ALONE) as it:
        for act in ("net.vpn.up", "net.vpn.down", "net.vpn.delete"):
            await refused(it.verb(act, {"uuid": CAFE}), "refused")
            await refused(it.verb(act, {"uuid": NOBODY}), "not_found")
        await refused(it.verb("net.vpn.down", {"uuid": WG}), "refused")
        assert writes(it) == []


@scenario
async def test_delete_only_one_that_is_off(lab, monkeypatch, tmp_path):
    monkeypatch.setattr(putback, "CERTS", str(tmp_path))
    for name in ("office-key.pem", "office-ca.pem", "office2-key.pem", "other-key.pem"):
        (tmp_path / name).touch()
    async with lab(answers=[profiles(wg="wg0"), *ALONE]) as it:
        await refused(it.verb("net.vpn.delete", {"uuid": WG}), "refused")
        assert await it.verb("net.vpn.delete", {"uuid": OVPN}) is None
        assert writes(it) == [["nmcli", "connection", "delete", "uuid", OVPN]]
        assert sorted(p.name for p in tmp_path.iterdir()) == ["office2-key.pem", "other-key.pem"]


@scenario
async def test_the_keys_of_a_vpn_with_a_longer_name_stay(lab, monkeypatch, tmp_path):
    """NetworkManager's plugin writes <name>-<tag of the file>.pem: `office-2-key.pem` is not a file of `office`."""
    monkeypatch.setattr(putback, "CERTS", str(tmp_path))
    tags = ("ca", "cert", "key", "tls-auth", "tls-crypt", "tls-crypt-v2", "crl-verify")
    mine = [f"office-{tag}.pem" for tag in tags]  # one that stays would block the name for the next import
    others = ["office-2-ca.pem", "office-2-key.pem", "office-home-tls-crypt.pem"]
    for name in mine + others:
        (tmp_path / name).touch()
    async with lab(answers=ALONE) as it:
        await it.verb("net.vpn.delete", {"uuid": OVPN})
        assert sorted(p.name for p in tmp_path.iterdir()) == sorted(others)


@scenario
async def test_an_import_never_goes_over_keys_that_are_there(lab, monkeypatch, tmp_path):
    monkeypatch.setattr(putback, "CERTS", str(tmp_path))
    (tmp_path / "left-key.pem").touch()  # its connection was deleted at the PC, or has another name now
    async with lab(answers=ALONE) as it:
        await refused(it.verb("net.vpn.import", {"kind": "openvpn", "name": "left"}, {"file": b64u(KEY)}), "refused")
        assert writes(it) == []


# import


def imported(monkeypatch, it, active=False) -> list:
    """nmcli that reads the file and has the new connection afterwards."""
    real, read = it.core.runner.recorded, []

    def run(argv, stdin=False):
        if argv[1:3] == ["connection", "import"]:
            path = Path(argv[-1])
            read.append((argv[-1], path.read_bytes(), path.stat().st_mode & 0o777))
            name = argv[-1].rsplit("/", 1)[1].rsplit(".", 1)[0]
            kind = "wireguard" if "wireguard" in argv else "vpn"
            row = f"{NEW}:{kind}:{'yes' if active else 'no'}:{name if active else ''}:yes:{name}\n"
            it.answer([profiles(more=row), *ALONE])
        return real(argv, stdin)

    monkeypatch.setattr(it.core.runner, "recorded", run)
    return read


@pytest.mark.parametrize("kind, end, active", [("wireguard", "conf", True), ("openvpn", "ovpn", False)])
@scenario
async def test_import(lab, monkeypatch, kind, end, active):
    async with lab(answers=ALONE) as it:
        phone, read = await it.ready(), imported(monkeypatch, it, active)
        args, secret = {"kind": kind, "name": "tun-9"}, {"file": b64u(KEY)}
        change = (await phone.act("net.vpn.import", args, seal=phone.seal(pin=PIN, secret=secret)))["change"]
        await made(it)
        ((path, data, mode),) = read
        assert data == KEY and mode == 0o600 and path.endswith(f"/tun-9.{end}")
        assert path.startswith(str(it.core.config.run_dir)) and not list(it.core.config.run_dir.glob("import-*"))
        lines = [
            ["nmcli", "connection", "import", "--temporary", "type", kind, "file", path],
            ["nmcli", "connection", "modify", "--temporary", "uuid", NEW, "connection.autoconnect", "no"],
        ]
        down = [["nmcli", "-w", "15", "connection", "down", "uuid", NEW]] if active else []
        assert writes(it) == lines + down
        assert note(it)["undo"]["run"] == [nm.back("gone", "tun-9")]
        # armed before the import: WireGuard comes up at once
        order = [argv[:3] for argv in it.argvs()]
        assert [a[0] for a in order].index("systemd-run") < order.index(["nmcli", "connection", "import"])
        await phone.auth()
        await phone.act("change.keep_root", {"id": change["id"]})
        assert writes(it)[-1] == ["nmcli", "connection", "modify", "uuid", NEW, "connection.autoconnect", "no"]
        files = [p for p in it.folder.rglob("*") if p.is_file() and p.suffix != ".pem"]
        text = "".join(p.read_text() for p in files)
        assert "GEHEIM" not in text and b64u(KEY) not in text


@scenario
async def test_an_import_that_fails_says_nothing_of_the_file_and_leaves_none(lab):
    fails = {"argv": ["nmcli", "connection", "import"], "rc": 1, "err": "Error: line 2: PrivateKey = GEHEIM\n"}
    async with lab(answers=[fails, *ALONE]) as it:
        await it.verb("net.vpn.import", {"kind": "wireguard", "name": "wg1"}, {"file": b64u(KEY)})
        await it.settle(lambda: states(it)[-1:] == ["failed"])
        assert "GEHEIM" not in str(it.events) and not list(it.core.config.run_dir.glob("import-*"))
        assert nm.back("gone", "wg1") in it.argvs()


@scenario
async def test_an_openvpn_file_that_needs_others_beside_it(lab, monkeypatch):
    """NetworkManager takes it, and its plugin writes down where the others would lie: in our folder, which is gone a
    moment later. That VPN could never connect."""
    async with lab(answers=ALONE) as it:
        read = imported(monkeypatch, it)
        real = it.core.run

        async def run(argv, *more, **named):
            if argv[3:5] == ["vpn.data", "connection"]:
                folder = read[0][0].rsplit("/", 1)[0]
                return 0, f"vpn.data:ca = {folder}/ca.crt, dev = tun, key = {folder}/me.key, ta = /etc/ta.key\n", ""
            return await real(argv, *more, **named)

        it.core.run = run
        await it.verb("net.vpn.import", {"kind": "openvpn", "name": "tun-9"}, {"file": b64u(b"ca ca.crt\n")})
        await it.settle(lambda: states(it)[-1:] == ["failed"])
        assert "ca.crt, me.key" in it.events[-1]["msg"] and "/" not in it.events[-1]["msg"]
        assert nm.back("gone", "tun-9") in it.argvs()


@scenario
async def test_a_pc_without_the_openvpn_part(lab):
    """As nmcli 1.36.6 says it on girni for a plugin that is not there."""
    said = 'Error: failed to load VPN plugin: unknown VPN plugin "org.freedesktop.NetworkManager.openvpn".\n'
    async with lab(answers=[{"argv": ["nmcli", "connection", "import"], "rc": 1, "err": said}, *ALONE]) as it:
        await it.verb("net.vpn.import", {"kind": "openvpn", "name": "tun-9"}, {"file": b64u(KEY)})
        await it.settle(lambda: states(it)[-1:] == ["failed"])
        assert "not installed" in it.events[-1]["msg"]


@scenario
async def test_what_a_cut_import_left_is_gone_after_the_next_start(lab):
    async with lab(answers=ALONE) as it:
        left = it.core.config.run_dir / "import-abc"
        left.mkdir()
        (left / "wg1.conf").write_bytes(KEY)
        await it.again()
        assert not left.exists()


@pytest.mark.parametrize(
    "kind, name, file, code",
    [
        ("wireguard", "../x", KEY, "bad_args"),
        ("wireguard", "", KEY, "bad_args"),
        ("wireguard", "-x", KEY, "bad_args"),
        ("wireguard", "a b", KEY, "bad_args"),
        ("wireguard", "sixteen-letters-", KEY, "bad_args"),
        ("wireguard", "wg1", b"", "bad_args"),
        ("wireguard", "wg1", b"x" * (256 * 1024 + 1), "bad_args"),
        ("wireguard", "wg1", None, "bad_args"),
        ("wireguard", "wg0", KEY, "refused"),
        ("openvpn", "office", KEY, "refused"),
        ("openvpn", "Wired", KEY, None),
    ],
)
@scenario
async def test_names_and_files(lab, kind, name, file, code):
    async with lab(answers=ALONE) as it:
        secret = {} if file is None else {"file": b64u(file)}
        work = it.verb("net.vpn.import", {"kind": kind, "name": name}, secret)
        if code:
            await refused(work, code)
            assert writes(it) == []
        else:
            await work


# WARP

STATUS = ["warp-cli", "--accept-tos", "status"]


def warp(text) -> list[dict]:
    return [{"argv": STATUS, "out": text}]


@scenario
async def test_warp(lab):
    async with lab(answers=warp("Status update: Disconnected\nReason: Manual Disconnection\n")) as it:
        await refused(it.verb("net.warp", {"on": False}), "refused")
        await it.verb("net.warp", {"on": True})
        await made(it)
        assert [a for a in writes(it) if a != STATUS] == [["warp-cli", "--accept-tos", "connect"]]
        assert note(it)["undo"]["run"] == [["warp-cli", "--accept-tos", "disconnect"]]
    async with lab(answers=warp("Status update: Connected\nNetwork: healthy\n")) as it:
        await refused(it.verb("net.warp", {"on": True}), "refused")
        await it.verb("net.warp", {"on": False})
        await made(it)
        assert note(it)["undo"]["run"] == [["warp-cli", "--accept-tos", "connect"]]
    async with lab(answers=warp("")) as it:
        await refused(it.verb("net.warp", {"on": True}), "failed")
