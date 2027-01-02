"""The machine that is like girni (oldpc.py), as far as it can be looked at without a machine."""
import subprocess

from vpc.tests.machines import oldpc, tree
from vpc.tests.machines.machine import USER


def test_the_unit_of_the_old_bot_runs_it_from_the_folder_below_documents_as_on_girni():
    repository = subprocess.run(["git", "-C", str(tree.REPO), "show", f"{oldpc.LIVE_BOT}:claude-rc-bot.service"],
                                check=True, capture_output=True, text=True).stdout
    rows = [one for one in oldpc.old_unit(repository).splitlines() if not one.startswith("#")]
    for key in ("WorkingDirectory=", "EnvironmentFile=", "ExecStart=", "ExecStop="):
        row = next(one for one in rows if one.startswith(key))
        assert oldpc.OLD in row, row                    # any other folder is not there: the old bot never starts
    assert f"User={USER}" in rows and f"Group={USER}" in rows
    assert not [one for one in rows if "mercy" in one]
