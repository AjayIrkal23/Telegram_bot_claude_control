"""The verbs of vpc-root, one module per area, found by themselves (contracts 18). A module may define
VERBS {action id: async (rctx, args, secret) -> data}, STREAMS {name: async (rctx, args, reader, writer)},
READS {what: async (rctx) -> data} and setup(core), called once before the socket opens."""
import importlib
import pkgutil

from vpc.common import registry

from ..audit import journal


class Areas:
    def __init__(self):
        self.verbs: dict = {}
        self.streams: dict = {}
        self.reads: dict = {}
        self.setups: list = []                  # setup(core) of the areas that have one
        self.broken: list[str] = []             # areas that could not be loaded; their actions are not_supported


def load() -> Areas:
    """An area that breaks must not keep him from locking, removing a device or turning the PC off, so it is left
    out. Two verbs for one action, or one for an action that is not ours, are a mistake of the programmer."""
    out = Areas()
    for name in sorted(module.name for module in pkgutil.iter_modules(__path__)):
        try:
            module = importlib.import_module(f"{__name__}.{name}")
        except Exception as error:
            if name == "core":
                raise
            journal(f"the area {name} could not be loaded: {type(error).__name__}")
            out.broken.append(name)
            continue
        for kind, target in (("VERBS", out.verbs), ("STREAMS", out.streams), ("READS", out.reads)):
            found = getattr(module, kind, {})
            if twice := set(found) & set(target):
                raise ValueError(f"{name}: there twice: {', '.join(sorted(twice))}")
            target.update(found)
        if hasattr(module, "setup"):
            out.setups.append(module.setup)
    known = registry.load()
    if strange := [i for i in out.verbs if i not in known or known[i]["by"] != "R"]:
        raise ValueError(f"no root action: {', '.join(sorted(strange))}")
    return out
