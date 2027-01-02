"""Afterwards (install.md 1, step 11): the web login and the joining with an invitation; and `--golive`, which takes
the real certificate after a staging setup."""
from ..do import Do
from .settings import ACME, certificates_back
from .units import service
from .want import put, want


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    todo = []
    if not w.app:
        return todo
    if w.login.get("how") == "new" and w.fresh:
        args = {"cmd": "login_set", "args": {"user": w.login.get("user"), "password": w.login.get("password")}}
        todo.append(Do("Setting the web login", root=True, call="admin", args=args, secret=("args",), soft=True))
    if w.invite and not w.staging and w.kind in ("new", "change:address", "change:join"):
        args = {"cmd": "join", "args": {"line": w.invite, "others_use_it": w.others_use_it}}
        todo.append(Do("Joining your other PCs", root=True, call="admin", args=args, secret=("args",), soft=True))
    return todo


def golive(answers: dict, facts: dict, release) -> list[Do]:
    """For a PC on the test directory: its door's folder holds only certificates of the test service, so it is emptied
    before the real one is asked. The directory changes first: a door that a boot starts after a power cut must not
    fetch a test certificate again, once the folder is empty."""
    w = want(answers, facts, release)
    certs, agent = f"{w.home}/.local/state/vpc/certs", f"{w.home}/.config/vpc/agent.json"
    if not w.app:
        return []
    ran = ((facts.get("services_now") or {}).get("vpc-agent") or {"active": True})["active"]
    return [service("Stopping your service", "vpc-agent", "stop", "restart" if ran else "stop", user=True),  # reads anew
            Do("Asking for the real certificate from now on", call="settings", back=put(agent, False),
               args={"path": agent, "mode": 0o600, "set": {"acme": {"directory": ACME}}, "add": {}}),
            Do("Removing the test certificates", call="gone", args={"path": certs}, back=put(certs, False, True)),
            *certificates_back(w, facts),
            service("Starting your service", "vpc-agent", "restart", user=True)]
