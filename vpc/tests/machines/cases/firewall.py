"""The rows of the firewall (contracts 10.3): what ufw says is the proof."""
from vpc.tests.machines.case import Case, keep, says, sh
from vpc.tests.machines.cases.overview import act, kept, refused, told

_STATUS = "ufw status verbose"
_ADDED = "ufw show added"
_OPEN = "ufw allow 22/tcp >/dev/null"


async def _back(world) -> None:
    await sh(world.m, "ufw --force disable >/dev/null; ufw --force delete allow 22/tcp >/dev/null 2>&1; "
                      "ufw --force delete allow 8080/tcp >/dev/null 2>&1; true")


async def _status(world):
    return await act(world, "net.firewall.status")


async def _status_proof(world, found):
    said = await sh(world.m, _STATUS)
    keep(world, "proof.json", {"the app": found, "ufw": said})
    says(said, "Status: inactive")
    assert found["active"] is False and found["ssh_allowed"] is False
    assert any(row["port"] == 22 for row in found["would_close"]), found["would_close"]


async def _enable(world):
    """Refused while SSH has no rule; with it, the firewall goes on and stays."""
    said = await refused(world, "net.firewall.enable", {"on": True}, "refused")
    await sh(world.m, _OPEN)
    await kept(world, await act(world, "net.firewall.enable", {"on": True}))
    return said


async def _enable_proof(world, said):
    status = await told(world.m, _STATUS, "Status: active")
    keep(world, "proof.json", {"without a rule for SSH": said, "ufw": status})
    says(status, r"22/tcp\s+ALLOW IN")


async def _rule(world):
    await kept(world, await act(world, "net.firewall.rule", {"op": "allow", "port": 8080, "proto": "tcp"}))


async def _rule_proof(world, _):
    keep(world, "ufw.txt", await told(world.m, _ADDED, "ufw allow 8080/tcp"))


CASES = {
    "net.firewall.status": Case(_status, _status_proof), "net.firewall.enable": Case(_enable, _enable_proof, _back),
    "net.firewall.rule": Case(_rule, _rule_proof, _back),
}
