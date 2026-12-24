"""The one action on programs of the desktop that vpc-root runs (contracts 10.3)."""
from ..verbs import snaps

VERBS = {"apps.snap_connect": snaps.connect}
