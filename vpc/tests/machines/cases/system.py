"""The rows of the system's settings, services and logs (contracts 10.3, 10.4)."""
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.overview import SERVER, act, again, one, pressed, refused, rows, told
from vpc.tests.machines.machine import USER

# --- sys.*

_PRETTY = "hostnamectl --pretty"
_PERIODIC = "grep Unattended /etc/apt/apt.conf.d/20auto-upgrades"
_APPORT = ("busctl get-property com.ubuntu.WhoopsiePreferences /com/ubuntu/WhoopsiePreferences "
           "com.ubuntu.WhoopsiePreferences ReportCrashes AutomaticallyReportCrashes")
_CHECK = ("busctl get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager "
          "org.freedesktop.NetworkManager ConnectivityCheckEnabled")


async def _time(world):
    await act(world, "sys.ntp", {"on": False})
    wanted = int(await sh(world.m, "date +%s")) + 120
    iso = (await sh(world.m, f"date -d @{wanted} +%Y-%m-%dT%H:%M:%S%:z")).strip()
    await act(world, "sys.time", {"iso": iso})
    return wanted


async def _time_proof(world, wanted):
    now = int(await sh(world.m, "date +%s"))
    keep(world, "clock.json", {"set": wanted, "the clock says": now})
    assert 0 <= now - wanted < 30, f"the clock says {now - wanted} s more than what was set"


async def _time_back(world):
    await sh(world.m, "timedatectl set-ntp true; chronyc makestep >/dev/null || true")


async def _sharing(world):
    await act(world, "sys.sharing", {"service": "rygel", "on": True})


async def _sharing_proof(world, _):
    said = await told(world.m, "systemctl --user is-enabled rygel.service; systemctl --user is-active rygel.service",
                      r"^enabled", USER)
    keep(world, "rygel.txt", said)
    await act(world, "sys.sharing", {"service": "rygel", "on": False})
    await told(world.m, "systemctl --user is-enabled rygel.service", "disabled", USER)


# --- services

_UNIT = """cat > /etc/systemd/system/vpc-test-nap.service <<'E'
[Service]
ExecStart=/bin/sleep 3600
[Install]
WantedBy=multi-user.target
E
systemctl daemon-reload; systemctl start vpc-test-nap"""


async def _svc_system(world):
    await sh(world.m, _UNIT)
    await act(world, "svc.system", {"unit": "vpc-test-nap.service", "op": "stop"})


async def _svc_system_proof(world, _):
    said = await told(world.m, "systemctl is-active vpc-test-nap; true", "^inactive")
    await act(world, "svc.system", {"unit": "vpc-test-nap.service", "op": "enable"})
    enabled = await told(world.m, "systemctl is-enabled vpc-test-nap; true", "^enabled")
    keep(world, "unit.txt", f"{said}\n{enabled}")


async def _svc_system_back(world):
    await sh(world.m, "systemctl disable --now vpc-test-nap; rm /etc/systemd/system/vpc-test-nap.service; "
                      "systemctl daemon-reload")


async def _svc_user(world):
    await sh(world.m, "systemd-run --user --unit=vpc-test-nap sleep 3600", USER)
    await act(world, "svc.user", {"unit": "vpc-test-nap.service", "op": "stop"})


async def _svc_user_proof(world, _):
    keep(world, "unit.txt", await told(world.m, "systemctl --user is-active vpc-test-nap; true",
                                       "^(inactive|unknown)", USER))


_SINCE = "systemctl show -p ActiveEnterTimestampMonotonic --value NetworkManager; systemctl is-active NetworkManager"


async def _svc_protected(world):
    before = await sh(world.m, _SINCE)
    args = {"unit": "NetworkManager.service", "op": "restart"}
    said = await refused(world, "svc.system", args, "need_danger")
    await act(world, "svc.protected", args)
    await again(world)
    return before, said


async def _svc_protected_proof(world, got):
    before, said = got

    async def restarted():
        now = (await world.m.run(_SINCE))[1]
        return now if now != before and now.split()[-1] == "active" else None
    after = await until("NetworkManager started anew", restarted, 30, 1)
    keep(world, "proof.json", {"asked first": said, "before": before, "after": after})


async def _services(world):
    return await rows(world, "services", {"scope": "system"})


async def _services_proof(world, found):
    state = (await sh(world.m, "systemctl is-active docker; systemctl is-enabled docker")).split()
    row = next(r for r in found if r["unit"] == "docker.service")
    keep(world, "row.json", row)
    assert [row["active"], row["enabled"]] == state, (row, state)


async def _timers(world):
    return await rows(world, "timers")


async def _timers_proof(world, found):
    listed = await sh(world.m, "systemctl list-timers --all --no-legend --plain")
    keep(world, "timers.json", found)
    assert found and all(row["timer"] in listed for row in found), "a timer that the system does not list"


async def _journal(world):
    await sh(world.m, "logger -t vpc-test 'vpc-test-line-4711'")
    return await one(world, "journal", lambda r: "vpc-test-line-4711" in r.get("msg", r.get("text", "")),
                     {"q": "vpc-test-line-4711"}, key="rows")


async def _journal_proof(world, found):
    said = await sh(world.m, "journalctl -t vpc-test -o cat -n 1")
    keep(world, "row.json", found)
    assert "vpc-test-line-4711" in said


CASES = {
    "sys.hostname": pressed("sys.hostname", {"pretty": "Bench Box"}, _PRETTY, "^Bench Box",
                            "hostnamectl set-hostname --pretty ''"),
    "sys.timezone": pressed("sys.timezone", {"zone": "Asia/Kolkata"}, "timedatectl show -p Timezone --value",
                            "^Asia/Kolkata", "timedatectl set-timezone Etc/UTC"),
    "sys.ntp": pressed("sys.ntp", {"on": False}, "timedatectl show -p NTP --value", "^no",
                       "timedatectl set-ntp true"),
    "sys.time": Case(_time, _time_proof, _time_back),
    "sys.autologin": pressed("sys.autologin", {"on": False}, "grep -i ^AutomaticLoginEnable /etc/gdm3/custom.conf",
                             "(?i)=\\s*false", "sed -i 's/^AutomaticLoginEnable=.*/AutomaticLoginEnable=true/I' "
                             "/etc/gdm3/custom.conf", not_here=dict(SERVER)),
    "sys.ssh": pressed("sys.ssh", {"on": False}, "systemctl is-enabled ssh; systemctl is-active ssh; true",
                       r"disabled\s+inactive", "systemctl enable --now ssh"),
    "sys.auto_updates": pressed("sys.auto_updates", {"on": False}, _PERIODIC, 'Upgrade "0"',
                                "sed -i 's/Unattended-Upgrade \"0\"/Unattended-Upgrade \"1\"/' "
                                "/etc/apt/apt.conf.d/20auto-upgrades"),
    "sys.report_problems": pressed("sys.report_problems", {"value": "never"}, _APPORT, "b false\\s+b false",
                                   _APPORT.replace("get-property", "call").split(" ReportCrashes")[0]
                                   + " SetReportCrashes b true"),
    "sys.connectivity_check": pressed("sys.connectivity_check", {"on": False}, _CHECK, "^b false",
                                      _CHECK.replace("get-property", "set-property") + " b true"),
    "sys.sharing": Case(_sharing, _sharing_proof, None, dict(SERVER)),
    "svc.system": Case(_svc_system, _svc_system_proof, _svc_system_back),
    "svc.user": Case(_svc_user, _svc_user_proof),
    "svc.protected": Case(_svc_protected, _svc_protected_proof),
    "topic.services": Case(_services, _services_proof), "topic.timers": Case(_timers, _timers_proof),
    "topic.journal": Case(_journal, _journal_proof),
}
