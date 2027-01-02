"""Claude and GitHub (contracts 21): the bot's own functions, once for the chat and once for the app."""
from . import action as a

_ON = ("claude",)
_KEY = {"key": "str(10)"}
_LOGIN = "Log {pc} in to another Claude account? The present login stays until the new one works."

ACTIONS = [
    a("claude.projects", "U/A", "Claude projects", "claude", words="folders code repository", needs=_ON, log=False),
    a("claude.project", "U/A", "A Claude project and its chats", "claude", {"name": "str(300)"}, words="history resume",
      needs=_ON, log=False),
    a("claude.open", "U/A", "Start Claude in a project", "claude", {"name": "str(300)", "chat": "str(64)?"},
      words="new session resume chat remote control", needs=_ON, job=True),
    a("claude.stop", "U/A", "Stop a Claude session", "claude", _KEY, words="end quit chat", ask="tap",
      before="Stop Claude in {name} on {pc}? Its chats end, which can take a minute.", needs=_ON, job=True),
    a("claude.clear", "U/A", "Clear an ended Claude session", "claude", _KEY, words="remove list", needs=_ON),
    a("claude.stop_older", "U/A", "Stop the sessions of the old Claude account", "claude", {"before": "int"},
      words="switch account", ask="tap",
      before="Stop the sessions on {pc} that still use the old account? Their chats end.",
      needs=_ON, job=True),
    a("claude.account", "U/A", "Who is logged in to Claude and GitHub", "claude", words="login account plan user",
      needs=_ON, log=False),
    a("claude.login", "U/A", "Claude login", "claude", {"email": "str(200)"}, words="account switch sign in", ask="tap",
      before={"shared": f"{_LOGIN} Everybody who uses Claude on {{pc}} then works with it.", "*": _LOGIN}, needs=_ON),
    a("claude.login_code", "U/A", "The code of the Claude login", "claude", {"text": "str(1100)"}, words="sign in",
      needs=_ON),
    a("github.login", "U/A", "GitHub login", "claude", words="gh git account sign in", ask="tap",
      before="Log {pc} in to GitHub anew? The present login stays until the new one works.", needs=_ON),
    a("github.result", "U/A", "How the GitHub login stands", "claude", {"code": "str(9)"}, words="gh git",
      needs=_ON, log=False),
]
