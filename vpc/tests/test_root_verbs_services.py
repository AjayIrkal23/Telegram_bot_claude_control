"""svc.system, svc.protected, container.op, container.protected: the exact command, and what no button may reach."""

import pytest

from vpc.common.protocol import VpcError
from vpc.root.verbs.services import STOPPED
from vpc.tests.data.root_verbs.services import BOXES, STOPS, box, unit
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401


def changes(it) -> list[list[str]]:
    """The commands that change something."""
    return [argv for argv in it.argvs() if argv[:2] not in (["systemctl", "show"], ["docker", "ps"])]


@pytest.mark.parametrize("op", ["start", "stop", "restart", "enable", "disable", "mask", "unmask"])
@scenario
async def test_every_op_is_one_fixed_command(lab, op):
    async with lab(answers=unit("cron.service")) as it:
        assert await it.verb("svc.system", {"unit": "cron.service", "op": op}) is None
        assert changes(it) == [["systemctl", op, "--", "cron.service"]]


@pytest.mark.parametrize(
    "name",
    [
        "cron",
        "-Hevil.service",
        "*.service",
        "cron.service\n",
        "a b.service",
        "../x.service",
        "poweroff.target",
        "sleep.target",
        "user.slice",
        "session-1.scope",
        "home.mount",
        "dev-sda.device",
        "",
    ],
)
@scenario
async def test_only_whole_names_of_services_sockets_timers_and_paths(lab, name):
    """A pattern would hit many units, a target would switch the PC off."""
    async with lab(answers=unit("cron.service")) as it:
        await refused(it.verb("svc.system", {"unit": name, "op": "start"}), "bad_args")
        await refused(it.verb("svc.protected", {"unit": name, "op": "start"}), "bad_args")
        assert it.argvs() == []


@scenario
async def test_a_unit_that_the_pc_does_not_know(lab):
    async with lab(answers=unit("nosuch.service", load="not-found")) as it:
        await refused(it.verb("svc.system", {"unit": "nosuch.service", "op": "stop"}), "not_found")
        assert changes(it) == []
    async with lab() as it:  # systemctl says nothing at all
        await refused(it.verb("svc.system", {"unit": "cron.service", "op": "stop"}), "not_found")
        assert changes(it) == []


@pytest.mark.parametrize("act", ["svc.system", "svc.protected"])
@pytest.mark.parametrize("name", ["NetworkManager.service", "wpa_supplicant.service", "user@1000.service"])
@pytest.mark.parametrize("op", ["stop", "disable", "mask"])
@scenario
async def test_what_carries_the_link_stops_by_no_action(lab, act, name, op):
    async with lab(answers=unit(name)) as it:
        error = await refused(it.verb(act, {"unit": name, "op": op}), "refused")
        assert "mercy" in error.msg or "Power" in error.msg
        assert changes(it) == []


@scenario
async def test_a_protected_unit_asks_for_the_protected_action(lab):
    async with lab(answers=unit("NetworkManager.service")) as it:
        args = {"unit": "NetworkManager.service", "op": "restart"}
        error = await refused(it.verb("svc.system", args), "need_danger")
        assert error.extra == {
            "why": "The connection drops for a few seconds.",
            "act": "svc.protected",
            "args": args,
        }
        assert changes(it) == []
        await it.verb("svc.protected", args)
        assert changes(it) == [["systemctl", "restart", "--", "NetworkManager.service"]]


@scenario
async def test_through_every_check_of_the_core(lab):
    async with lab(answers=unit("NetworkManager.service")) as it:
        phone, args = await it.ready(), {"unit": "NetworkManager.service", "op": "restart"}
        await refused(phone.act("svc.system", args), "need_danger")
        await refused(phone.act("svc.protected", args), "need_pin")
        await phone.act("svc.protected", args, seal=phone.seal(pin=PIN))
        assert ["systemctl", "restart", "--", "NetworkManager.service"] in it.argvs()


@scenario
async def test_another_name_of_the_same_unit_is_no_way_round(lab):
    """display-manager.service is gdm.service, and a name that only this PC has given counts too."""
    async with lab(answers=unit("gdm.service", names="gdm.service gdm3.service display-manager.service")) as it:
        await refused(it.verb("svc.system", {"unit": "display-manager.service", "op": "stop"}), "need_danger")
    # and the strictest of them counts
    async with lab(answers=unit("my-net.service", names="my-net.service NetworkManager.service gdm.service")) as it:
        await refused(it.verb("svc.protected", {"unit": "my-net.service", "op": "stop"}), "refused")


@scenario
async def test_what_stops_along_counts(lab):
    """From the recorded answer of girni: postgresql takes postgresql@16-main with it."""
    async with lab(shared=True, answers=unit("postgresql.service", stops=STOPS)) as it:
        error = await refused(it.verb("svc.system", {"unit": "postgresql.service", "op": "stop"}), "need_danger")
        assert error.extra["why"] == "Databases and sites stop."
        assert [*STOPPED, "postgresql.service", "*"] in it.argvs()  # of all units: the chain goes through others
        await it.verb("svc.system", {"unit": "postgresql.service", "op": "start"})  # starting ends nothing
        assert changes(it) == [["systemctl", "start", "--", "postgresql.service"]]


@scenario
async def test_nobody_knows_what_stops_along(lab):
    """Without the answer it is danger where others work, and goes through where only he does."""
    fails = {"argv": STOPPED, "rc": 1, "out": unit("cron.service")[1]["out"]}
    for answers in (unit("cron.service", stops=""), [fails, *unit("cron.service")]):
        async with lab(shared=True, answers=answers) as it:
            await refused(it.verb("svc.system", {"unit": "cron.service", "op": "stop"}), "need_danger")
    async with lab(answers=unit("cron.service", stops="")) as it:
        await it.verb("svc.system", {"unit": "cron.service", "op": "stop"})
        assert changes(it) == [["systemctl", "stop", "--", "cron.service"]]


@pytest.mark.parametrize(
    "more",
    [
        {"requires": "sleep.target system.slice"},
        {"requires": "shutdown.target system.slice final.target umount.target", "success": "poweroff-force"},
        {"requires": "system.slice", "success": "reboot"},
        {"wants": "reboot.target"},
        # nvidia-suspend.service as girni shows it: a step that only belongs to going to sleep
        {"before": "shutdown.target systemd-suspend.service"},
        {"before": "systemd-hibernate.service"},
    ],
)
@scenario
async def test_no_service_switches_the_pc_off_or_lets_it_sleep(lab, more):
    """systemd-suspend.service and systemd-poweroff.service as mercy shows them: that has buttons of its own."""
    async with lab(answers=unit("systemd-suspend.service", **more)) as it:
        for act in ("svc.system", "svc.protected"):
            for op in ("start", "restart"):
                await refused(it.verb(act, {"unit": "systemd-suspend.service", "op": op}), "refused")
        assert changes(it) == []


@scenario
async def test_a_start_that_ends_a_protected_unit_is_refused_like_its_stop(lab):
    async with lab(answers=unit("connman.service", conflicts="shutdown.target NetworkManager.service")) as it:
        for op in ("start", "restart"):
            await refused(it.verb("svc.protected", {"unit": "connman.service", "op": op}), "refused")
        assert changes(it) == []


@scenario
async def test_the_way_back_of_a_change_cannot_be_stopped(lab):
    async with lab(answers=unit("vpc-undo-0a1b2c.timer")) as it:
        for act in ("svc.system", "svc.protected"):
            await refused(it.verb(act, {"unit": "vpc-undo-0a1b2c.timer", "op": "stop"}), "refused")
        assert changes(it) == []


@pytest.mark.parametrize("name", ["systemd-timesyncd.service", "chrony.service", "ssh.service", "ssh.socket"])
@scenario
async def test_ssh_and_the_clock_of_a_shared_pc_do_not_stop_as_a_service_either(lab, name):
    async with lab(shared=True, answers=unit(name)) as it:
        for act in ("svc.system", "svc.protected"):
            error = await refused(it.verb(act, {"unit": name, "op": "disable"}), "refused")
            assert error.msg == "Only somebody at girni could undo this."
        assert changes(it) == []


@scenario
async def test_the_error_is_the_line_that_says_what_happened(lab):
    failed = {
        "argv": ["systemctl", "restart"],
        "rc": 1,
        "err": 'Job for cron.service failed.\nSee "systemctl status cron.service" for details.\n',
    }
    async with lab(answers=[failed, *unit("cron.service")]) as it:
        error = await refused(it.verb("svc.system", {"unit": "cron.service", "op": "restart"}), "failed")
        assert error.msg == "Job for cron.service failed."


@scenario
async def test_a_slow_unit_goes_on_and_says_so(lab):
    async with lab(answers=unit("cvat.service")) as it:
        real = it.core.runner.recorded

        def slow(argv, stdin=False):
            if argv[1] == "stop":
                raise VpcError("timeout", "systemctl took too long.")
            return real(argv, stdin)

        it.core.runner.recorded = slow
        error = await refused(it.verb("svc.system", {"unit": "cvat.service", "op": "stop"}), "timeout")
        assert "goes on" in error.msg


# containers


@pytest.mark.parametrize("op", ["start", "stop", "restart"])
@scenario
async def test_a_container_by_its_whole_id(lab, op):
    async with lab(answers=BOXES) as it:
        await it.verb("container.op", {"id": box("udpclone_postgres"), "op": op})
        await it.verb("container.op", {"id": box("udpclone_postgres")[:12], "op": op})
        assert changes(it) == [["docker", op, "--", box("udpclone_postgres")]] * 2


@pytest.mark.parametrize("name", ["udpclone_postgres", "f" * 64, "", "-f", "D4CCA50B4247", "d4cc", "a" * 11])
@scenario
async def test_no_other_word_for_a_container(lab, name):
    async with lab(answers=BOXES) as it:
        await refused(it.verb("container.op", {"id": name, "op": "stop"}), "not_found")
        assert changes(it) == []


@scenario
async def test_a_short_id_that_two_containers_have(lab):
    twins = "".join(f"{'ab' * 6}{end * 52}\t{name}\t\n" for end, name in (("0", "one"), ("1", "two")))
    async with lab(answers=[{"argv": ["docker", "ps"], "out": twins}]) as it:
        await refused(it.verb("container.op", {"id": "ab" * 6, "op": "stop"}), "not_found")
        assert changes(it) == []


@scenario
async def test_containers_that_colleagues_need(lab):
    """By the name of the container, or by its compose project."""
    async with lab(shared=True, answers=BOXES) as it:
        for name, why in (("cvat_server", "CVAT stops"), ("dva_onair_psql", "Databases")):
            args = {"id": box(name), "op": "restart"}
            error = await refused(it.verb("container.op", args), "need_danger")
            assert why in error.extra["why"] and error.extra["act"] == "container.protected"
            assert error.extra["args"] == args
            await it.verb("container.protected", args)
        assert changes(it) == [["docker", "restart", "--", box(n)] for n in ("cvat_server", "dva_onair_psql")]
        await it.verb("container.op", {"id": box("cvat_server"), "op": "start"})


@scenario
async def test_docker_does_not_answer(lab):
    silent = [{"argv": ["docker", "ps"], "rc": 1, "err": "Cannot connect to the Docker daemon.\n"}]
    async with lab(shared=True, answers=silent) as it:
        for act in ("container.op", "container.protected"):
            await refused(it.verb(act, {"id": box("cvat_server"), "op": "stop"}), "failed")
        assert changes(it) == []
