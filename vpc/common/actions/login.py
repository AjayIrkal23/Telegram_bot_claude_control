"""The web login (contracts 25): one name and one password, on a PC that is his alone."""
from . import action as a

_WORDS = "password username browser sign in web"
_HOST = {"host": "str(100)"}

ACTIONS = [
    a("vpc.login.get", "U/R", "Web login", "app", words=_WORDS, log=False),
    a("vpc.login.set", "D/R", "Set the web login", "app", words=_WORDS, ask="hold", after="Web login set.",
      before="Use this name and password at the address of {pc}? Browsers that signed in before have to sign in "
             "again."),
    a("vpc.login.off", "U/R", "Switch the web login off", "app", words=_WORDS, ask="hold", after="Web login off.",
      before="Switch the web login of {pc} off? Browsers that came in with the password are signed out."),
    a("vpc.login.control", "D/R", "How a new browser gets control", "app", {"way": "enum(phone|pin)"}, _WORDS,
      ask="hold", before="Change how a new browser gets control of {pc}?"),
    a("vpc.login.trust", "D/R", "Take part in the web login of another PC", "app",
      _HOST | {"key": "str(88)", "on": "bool"}, _WORDS, ask="hold",
      before="Let browsers that signed in at {host} look at {pc}? To control it they still need the PIN of {pc}."),
    a("vpc.login.show", "R/R", "Show another PC after the web login", "app", _HOST | {"root_pub": "str(88)?"}, _WORDS),
    a("vpc.login.allow", "U/R", "Let a new browser try the password", "app", words=_WORDS, ask="tap",
      before="Let new browsers try the password of {pc} for 10 minutes?", after="For 10 minutes."),
]
