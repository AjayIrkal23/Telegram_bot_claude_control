"""The app's user need not be in the group docker: then that is what the page says, not that Docker is silent."""
import asyncio

import pytest

from vpc.agent.system import containers
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx


def test_a_user_who_may_not_talk_to_docker_is_told_that(tmp_path, monkeypatch):
    def refused(*_):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(containers, "DOCKER_PID", str(tmp_path))                # it runs
    monkeypatch.setattr(containers.unixhttp, "get_json", refused)
    with pytest.raises(VpcError) as error:
        asyncio.run(containers.read(FakeCtx(), {}))
    assert error.value.code == "not_supported" and "group docker" in error.value.msg
