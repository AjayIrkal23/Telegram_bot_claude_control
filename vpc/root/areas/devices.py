"""The one action on devices that vpc-root runs (contracts 10.3)."""
from ..verbs import drives

VERBS = {"drive.unlock": drives.unlock}
