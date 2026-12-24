"""Contracts 10.2: what may not be stopped, removed or ended, and what needs the PIN."""
import pytest

from vpc.common import protect

# Recorded on mercy with `systemctl show -p Id,RequiredBy,...` on 23 December; the postgresql blocks follow girni's
# units (postgresql@16-main is PartOf postgresql), in the same format.
SHOW = """Id=user-runtime-dir@1000.service
RequiredBy=session-2.scope
RequisiteOf=
BoundBy=user@1000.service
ConsistsOf=
PropagatesStopTo=

Id=user@1000.service
RequiredBy=
RequisiteOf=
BoundBy=
ConsistsOf=
PropagatesStopTo=

Id=postgresql.service
RequiredBy=
RequisiteOf=
BoundBy=
ConsistsOf=postgresql@16-main.service
PropagatesStopTo=

Id=postgresql@16-main.service
RequiredBy=
RequisiteOf=
BoundBy=
ConsistsOf=
PropagatesStopTo=

Id=wrapper.service
RequiredBy=chain.target
RequisiteOf=
BoundBy=
ConsistsOf=
PropagatesStopTo=

Id=chain.target
RequiredBy=
RequisiteOf=
BoundBy=wrapper.service
ConsistsOf=cvat.service
PropagatesStopTo=
"""


def level(kind, name, op, pc, **kw):
    found = protect.check(kind, name, op, pc, **kw)
    return found and found[0]


@pytest.mark.parametrize("pc", ["mercy", "girni"])
@pytest.mark.parametrize("unit", ["claude-rc-bot", "vpc-root.service", "vpc-agent", "claude-rc-bot.service"])
def test_the_app_itself(pc, unit):
    for op in ("stop", "disable", "mask", "signal"):
        assert level("unit", unit, op, pc) == "refuse"
    for op in ("start", "restart", "enable", "unmask"):
        assert level("unit", unit, op, pc) is None
    assert "Turn off Docketrun Assist" in protect.check("user_unit", unit, "stop", pc)[1]


@pytest.mark.parametrize("pc", ["mercy", "girni"])
def test_the_session_and_the_link(pc):
    for op in ("stop", "restart", "disable", "mask", "signal"):
        assert level("unit", "user@1000.service", op, pc) == "refuse"
        assert level("unit", "user-runtime-dir@1000", op, pc) == "refuse"
    for unit in ("NetworkManager", "wpa_supplicant.service", "systemd-resolved"):
        for op in ("stop", "disable", "mask", "signal"):
            assert level("unit", unit, op, pc) == "refuse"
        assert protect.check("unit", unit, "restart", pc) == ("danger", "The connection drops for a few seconds.")
        assert level("unit", unit, "start", pc) is None
    assert protect.check("unit", "NetworkManager", "stop", pc)[1] == f"Without it nobody can reach {pc} from here."
    assert level("unit", "warp-svc", "stop", pc) == "refuse" and level("unit", "warp-svc", "restart", pc) is None


def test_dbus_refuses_everything():
    for op in ("start", "stop", "restart", "enable", "disable", "mask", "unmask", "signal"):
        assert level("unit", "dbus", op, "mercy") == "refuse"
        assert level("unit", "dbus.socket", op, "girni") == "refuse"


def test_the_desktop():
    for name in ("gdm", "gdm.service", "gdm3.service"):
        assert level("unit", name, "restart", "mercy") == "danger"
    for name in ("gdm3", "gdm-session-worker [pam/gdm-autologin]", "gdm-wayland-session", "gnome-session-service",
                 "gnome-shell", "Xorg"):
        assert level("process", name, "signal", "mercy") == "danger", name
    mercy, girni = (protect.check("unit", "gdm", "stop", pc)[1] for pc in ("mercy", "girni"))
    assert mercy == "The desktop ends and every open program closes."
    assert girni == mercy + " The licence app and data uploader in terminal windows stop and do not start again."
    for unit in ("org.gnome.Shell@ubuntu.service", "gnome-session-manager@ubuntu.service"):
        for op in ("stop", "restart", "disable", "mask"):
            assert protect.check("user_unit", unit, op, "mercy") == ("refuse", "Use Log out under Power.")


def test_what_only_the_shared_pc_refuses():
    for unit in ("ssh.service", "ssh.socket", "ssh", "sshd.service"):
        for op in ("stop", "disable", "mask", "signal"):
            assert level("unit", unit, op, "girni") == "refuse", unit
            assert level("unit", unit, op, "mercy") is None, unit
        assert level("unit", unit, "restart", "girni") is None
    for op in ("stop", "restart", "disable", "mask"):
        assert level("user_unit", "gnome-terminal-server.service", op, "girni") == "refuse"
        assert level("user_unit", "gnome-terminal-server", op, "mercy") is None
    assert level("user_unit", "gnome-terminal-server", "signal", "girni") is None   # ended under Processes


@pytest.mark.parametrize("unit,why", [
    ("pm2-docketrun", "Counting and uploads stop."), ("cvat", "CVAT stops; its containers are removed."),
    ("mariadb", "Databases and sites stop."), ("mongod", "Databases and sites stop."),
    ("postgresql@16-main", "Databases and sites stop."), ("redis-server", "Databases and sites stop."),
    ("apache2", "Databases and sites stop."), ("ollama", "AI jobs of colleagues and code indexes fail."),
    ("docker", "All containers stop."), ("containerd", "All containers stop."),
    ("docketeye", "A service of the office stops."), ("docketrun-license-management", "A service of the office stops."),
    ("playit", "A service of the office stops."), ("teamviewerd", "Colleagues lose remote access."),
    ("rustdesk", "Colleagues lose remote access."), ("x2goserver", "Colleagues lose remote access."),
])
def test_what_colleagues_depend_on(unit, why):
    for op in ("stop", "restart", "disable", "mask", "signal"):
        assert protect.check("unit", unit, op, "girni") == ("danger", why)
        assert level("unit", unit, op, "mercy") is None
    assert level("unit", unit, "start", "girni") is None


def test_containers_by_name_and_by_compose_project():
    assert protect.check("container", "cvat", "stop", "girni") == ("danger", "CVAT stops; its containers are removed.")
    assert level("container", "cvat_server", "restart", "girni", also=("cvat",)) == "danger"
    assert protect.check("container", "dva_onair_psql", "stop", "girni")[1] == "Databases and sites stop."
    assert level("container", "my_own", "stop", "girni", also=("mine",)) is None
    assert level("container", "cvat_server", "start", "girni", also=("cvat",)) is None
    assert level("container", "cvat", "stop", "mercy") is None


def test_processes_of_colleagues_also_by_the_name_the_kernel_cut_at_15_characters():
    for name in ("anydesk", "rustdesk", "DOCKET-Flask_Application-5001", "DOCKET-dataupload-sendviolationdata",
                 "DOCKET-Flask_Ap", "DOCKET-datauplo"):
        assert level("process", name, "signal", "girni") == "danger", name
        assert level("process", name, "signal", "mercy") is None, name
    assert level("process", "DOCKET-Flask", "signal", "girni") is None       # shorter than a cut name
    assert level("process", "bash", "signal", "girni") is None


def test_packages_that_the_app_and_the_way_to_the_pc_need():
    both = ("network-manager", "wpasupplicant", "systemd-resolved", "systemd", "dbus", "python3",
            "python3-cryptography", "tmux", "cloudflare-warp")
    for name in both:
        for pc in ("mercy", "girni"):
            assert protect.check("package", name, "remove", pc) == (
                "refuse", f"This app and the way to {pc} need {name}.")
    assert level("package", "openssh-server", "remove", "girni") == "refuse"
    assert level("package", "openssh-server", "remove", "mercy") is None
    assert level("package", "python3:amd64", "remove", "mercy") == "refuse"
    assert level("package", "htop", "remove", "girni") is None
    assert level("package", "python3", "install", "girni") is None


def test_stop_map_follows_to_the_end_and_keeps_services():
    found = protect.stop_map(SHOW)
    assert found["postgresql.service"] == {"postgresql@16-main.service"}
    assert found["user-runtime-dir@1000.service"] == {"user@1000.service"}
    assert found["wrapper.service"] == {"cvat.service"}          # through chain.target, and no loop back
    assert found["user@1000.service"] == set()
    assert protect.stop_map("") == {}


def test_what_stops_along_counts_too():
    found = protect.stop_map(SHOW)
    assert level("unit", "postgresql", "stop", "girni") is None
    assert protect.check("unit", "postgresql", "stop", "girni", also=found["postgresql.service"]) == (
        "danger", "Databases and sites stop.")
    runtime = found["user-runtime-dir@1000.service"]
    assert level("unit", "user-runtime-dir@1000", "stop", "girni", also=runtime) == "refuse"
    assert level("unit", "harmless", "stop", "mercy", also={"NetworkManager.service"}) == "refuse"   # the strictest
    assert level("unit", "postgresql", "start", "girni", also=found["postgresql.service"]) is None


def test_when_what_stops_along_is_unknown_the_stricter_level_holds():
    assert level("unit", "something", "stop", "girni", also=None) == "danger"
    assert level("unit", "something", "start", "girni", also=None) is None
    assert level("unit", "something", "stop", "mercy", also=None) is None


@pytest.mark.parametrize("unit", ["systemd-timesyncd", "chrony.service", "chronyd", "ntp", "ntpsec", "openntpd"])
def test_the_clock_of_a_shared_pc_stays_on(unit):
    for op in ("stop", "disable", "mask"):
        assert protect.check("unit", unit, op, "girni") == ("refuse", "Only somebody at girni could undo this.")
        assert protect.check("unit", unit, op, "mercy") is None
    assert protect.check("unit", unit, "restart", "girni") is None


def test_a_pc_that_is_not_in_the_list_counts_as_shared():
    assert level("unit", "mariadb", "stop", "nobody-knows-it") == "danger"
    assert protect.is_shared("girni") and not protect.is_shared("mercy")
