"""The PCs of this bot (contracts 26.5). The bot works on the PC that it runs on and gives no other one an order: what the chat says about
another PC comes from the list (`board.py`) or over its peer link (`peerway.py`).

`PCS` (.env) may name the PCs while Telegram refuses the list as such; `PC_NAME` is what this one is called, else the name of the machine.
"""
from __future__ import annotations

import os
import platform

import agent
import board
from pcs_list import Entry, Pcs  # noqa: F401 - contracts 30.3 names them here

PCS: Pcs = Pcs(board.me(os.environ.get("PC_NAME") or platform.node()), names=os.environ.get("PCS", ""))


class Offline(Exception):
    """What was asked of this PC did not come back, or the page is about another PC."""

    def __init__(self, name: str):
        super().__init__(f"{name} does not answer. /start shows which PCs are online.")
        self.name = name


async def call(op: str, **args):
    """agent.OPS[op] of this PC; there is no other one."""
    return await agent.OPS[op](**args)
