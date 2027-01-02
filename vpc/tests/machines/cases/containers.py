"""The rows of containers and PM2 (contracts 10.3, 10.4): what `docker` and `pm2` say is the proof."""
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.overview import act, again, one, rows, told, topic
from vpc.tests.machines.machine import USER

# the machine's user is in no docker group, so a case lets the agent's user at the socket
_PERMIT = f"setfacl -m u:{USER}:rw /run/docker.sock"
_BOX = "vpc-test-compose-sleeper-1"


async def _box(world, name: str = _BOX) -> dict:
    await sh(world.m, _PERMIT)
    await again(world)                                      # `caps.docker` is asked at `auth`
    return await one(world, "containers", lambda r: r["name"] == name)


def container(action: str) -> Case:
    started = f"docker inspect -f '{{{{.State.StartedAt}}}} {{{{.State.Status}}}}' {_BOX}"

    async def do(world):
        row = await _box(world)
        before = await sh(world.m, started)
        await act(world, action, {"id": row["id"], "op": "restart"})
        return before

    async def proof(world, before):
        async def restarted():
            now = (await world.m.run(started))[1]
            return now if now != before and now.split()[-1] == "running" else None
        after = await until("the container started anew", restarted, 30, 1)
        keep(world, "started.txt", f"{before}{after}")

    async def undo(world):
        await sh(world.m, "setfacl -b /run/docker.sock")
    return Case(do, proof, undo)


async def _containers(world):
    return await _box(world)


async def _containers_proof(world, row):
    said = await sh(world.m, f"docker ps --no-trunc --format '{{{{.ID}}}} {{{{.State}}}}' -f name={_BOX}")
    keep(world, "row.json", row)
    assert said.split() == [row["id"], row["state"]]
    await sh(world.m, "setfacl -b /run/docker.sock")


async def _logs(world):
    await sh(world.m, "docker run -d --name vpc-test-say vpc-test/busybox:1 /busybox sh -c "
                      "'echo hello-from-the-box; exec /busybox tail -f /dev/null' >/dev/null")
    row = await _box(world, "vpc-test-say")
    return await topic(world, "container_logs", {"id": row["id"]})


async def _logs_proof(world, found):
    said = await sh(world.m, "docker logs vpc-test-say")
    keep(world, "lines.json", found)
    assert "hello-from-the-box" in said and "hello-from-the-box" in str(found)


async def _logs_back(world):
    await sh(world.m, "docker rm -f vpc-test-say >/dev/null; setfacl -b /run/docker.sock")


_PM2 = "pm2 jlist | python3 -c 'import json,sys; print(json.load(sys.stdin)[0][\"pm2_env\"][\"status\"])'"


async def _pm2(world):
    await act(world, "pm2.op", {"id": 0, "name": "vpc-test-pm2", "op": "stop"})


async def _pm2_proof(world, _):
    keep(world, "pm2.txt", await told(world.m, _PM2, "^stopped", USER))
    await act(world, "pm2.op", {"id": 0, "name": "vpc-test-pm2", "op": "start"})
    await told(world.m, _PM2, "^online", USER)


async def _pm2_topic(world):
    return await rows(world, "pm2")


async def _pm2_topic_proof(world, found):
    status = (await sh(world.m, _PM2, USER)).strip()
    keep(world, "rows.json", found)
    assert [(r["name"], r["status"]) for r in found] == [("vpc-test-pm2", status)]


CASES = {
    "container.op": container("container.op"), "container.protected": container("container.protected"),
    "topic.containers": Case(_containers, _containers_proof),
    "topic.container_logs": Case(_logs, _logs_proof, _logs_back),
    "pm2.op": Case(_pm2, _pm2_proof), "topic.pm2": Case(_pm2_topic, _pm2_topic_proof),
}
