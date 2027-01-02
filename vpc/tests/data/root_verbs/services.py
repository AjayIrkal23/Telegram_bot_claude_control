"""Answers of systemctl and docker, as mercy (systemd 259) and girni (249) give them, cut to what the verbs ask for."""

from vpc.root.verbs.services import SHOW, STOPPED

_BLOCK = """Id={id}
Names={names}
Requires={requires}
Wants={wants}
BindsTo=
Conflicts={conflicts}
ConflictedBy=
Before={before}
LoadState={load}
SuccessAction={success}
"""

# girni, `systemctl show -p Id,RequiredBy,RequisiteOf,BoundBy,ConsistsOf,PropagatesStopTo`
STOPS = """Id=postgresql.service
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
"""


def unit(
    name,
    names="",
    load="loaded",
    requires="system.slice sysinit.target",
    wants="",
    conflicts="shutdown.target",
    success="none",
    stops=None,
    before="shutdown.target",
) -> list[dict]:
    """The two answers about one unit. The longer beginning comes first, because the first that fits is taken."""
    shown = _BLOCK.format(
        id=name,
        names=names or name,
        requires=requires,
        wants=wants,
        conflicts=conflicts,
        load=load,
        success=success,
        before=before,
    )
    alone = f"Id={name}\nRequiredBy=\nRequisiteOf=\nBoundBy=\nConsistsOf=\nPropagatesStopTo=\n"
    return [{"argv": SHOW, "out": shown}, {"argv": STOPPED, "out": alone if stops is None else stops}]


_IDS = {
    "udpclone_postgres": ("d4cca50b42475d875b5f4525086b6e558e9342cbca821cab742cd78c623ace58", "udpclone"),
    "cvat_server": ("0b1d" * 16, "cvat"),
    "dva_onair_psql": ("77aa" * 16, ""),
}
BOXES = [{"argv": ["docker", "ps"], "out": "".join(f"{i}\t{name}\t{project}\n" for name, (i, project) in _IDS.items())}]


def box(name: str) -> str:
    return _IDS[name][0]
