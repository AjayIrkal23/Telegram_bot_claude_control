"""The settings rows as data (contracts 10.5), cut by panel into vpc/agent/desktop/ and joined here. It does nothing at
import and serves nothing; vpc/agent/areas/settings.py reads it."""
from ..desktop import rows_access, rows_input, rows_look, rows_privacy, rows_screen, rows_system

ROWS = [row for module in (rows_screen, rows_look, rows_input, rows_access, rows_privacy, rows_system)
        for row in module.ROWS]
HANDLERS: dict = {}
