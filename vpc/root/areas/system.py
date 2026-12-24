"""System actions that vpc-root runs (contracts 10.3): programs, services, containers, packages, power, users and the
settings of the system. The work stands in vpc/root/verbs."""
from ..verbs import containers, health, packages, power, processes, services, settings, users

VERBS = {"proc.signal_any": processes.end, "proc.protected": processes.end, "proc.nice_any": processes.nice,
         "svc.system": services.change, "svc.protected": services.change,
         "container.op": containers.change, "container.protected": containers.change,
         "pkg.apt.refresh": packages.refresh, "pkg.apt.upgrade": packages.apt, "pkg.apt.install": packages.apt,
         "pkg.apt.remove": packages.apt, "pkg.snap.refresh": packages.snap, "pkg.snap.install": packages.snap,
         "pkg.snap.remove": packages.snap, "pkg.firmware.update": packages.firmware,
         "power.reboot": power.down, "power.off": power.down, "power.cancel": power.cancel,
         "user.add": users.add, "user.delete": users.delete, "user.admin": users.admin, "user.password": users.password,
         "sys.autologin": settings.autologin, "sys.ntp": settings.ntp, "sys.time": settings.time,
         "sys.timezone": settings.timezone, "sys.hostname": settings.hostname, "sys.ssh": settings.ssh,
         "sys.auto_updates": settings.auto_updates, "sys.report_problems": settings.report_problems,
         "sys.connectivity_check": settings.connectivity_check}

READS = {"smart": health.smart, "bmc": health.bmc}
