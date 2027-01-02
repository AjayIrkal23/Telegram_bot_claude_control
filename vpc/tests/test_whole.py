"""The whole registry against what implements it: each action has exactly one handler or verb, each topic one provider,
no area offers what the registry does not know, and a test of the package that implements an action names it. A gap
that this finds is a gap of the code: it is mended or named, never left out here."""
import importlib
import pkgutil
import re
from collections import Counter
from pathlib import Path

from vpc.agent import areas as agent_areas
from vpc.common import actions, registry
from vpc.root import areas as root_areas

TESTS = Path(__file__).parent
LISTS = ("test_whole.py", "test_common_registry", "test_root_verbs_registry.py")       # they only list the ids
SHORT = {"core": ("agent", "root", "login"), "devices": ("dev",), "network": ("net",), "terminal": ("term",),
         "transfers": ("transfer",), "pcs": ("peer", "login")}                          # package -> names of its tests


def modules(package) -> list:
    """Every module of the folder: one that does not import fails here, where the loaders would leave it out."""
    return [importlib.import_module(f"{package.__name__}.{found.name}")
            for found in pkgutil.iter_modules(package.__path__)]


def offered(package, attribute: str) -> list[tuple]:
    """(key, what is offered under it, the area that offers it), a key twice when two areas offer it."""
    return [(key, value, module.__name__) for module in modules(package)
            for key, value in (getattr(module, attribute, None) or {}).items()]


def test_every_action_has_one_handler_of_the_agent_or_one_verb_of_root():
    assert {entry["by"] for entry in registry.load().values()} == {"A", "R"}
    for side, package, attribute in (("A", agent_areas, "HANDLERS"), ("R", root_areas, "VERBS")):
        wanted = {action for action, entry in registry.load().items() if entry["by"] == side}
        got = Counter(key for key, _, _ in offered(package, attribute))
        assert got == dict.fromkeys(wanted, 1), (side, "nobody", wanted - set(got), "unknown", set(got) - wanted,
                                                 "twice", [key for key, count in got.items() if count > 1])


def test_every_topic_has_one_provider():
    assert Counter(key for key, _, _ in offered(agent_areas, "TOPICS")) == dict.fromkeys(registry.TOPICS, 1)


def imports(text: str, module: str) -> bool:
    package, name = module.rsplit(".", 1)
    return bool(re.search(rf"^from {re.escape(package)} import .*\b{name}\b|^(from|import) {re.escape(module)}\b",
                          text, re.M))


def test_a_test_of_the_package_that_implements_an_action_names_it():
    group = {entry["id"]: found.name for found in pkgutil.iter_modules(actions.__path__)
             for entry in importlib.import_module(f"{actions.__name__}.{found.name}").ACTIONS}
    tests = {path.name: path.read_text("utf-8") for path in TESTS.glob("test_*.py") if not path.name.startswith(LISTS)}
    made = {key: module for key, _, module in offered(agent_areas, "HANDLERS")}
    made |= {key: verb.__module__ for key, verb, _ in offered(root_areas, "VERBS")}
    gaps = []
    for action, module in made.items():
        packages = (group[action], module.rsplit(".", 1)[1], *(["root"] if module.startswith("vpc.root") else []))
        prefixes = tuple(f"test_{short}_" for name in packages for short in SHORT.get(name, (name,)))
        named = re.compile(rf"(?<![\w.]){re.escape(action)}(?![\w.])")
        if not any(named.search(text) and (name.startswith(prefixes) or imports(text, module))
                   for name, text in tests.items()):
            gaps.append(f"{action} ({module})")
    assert not gaps, gaps
