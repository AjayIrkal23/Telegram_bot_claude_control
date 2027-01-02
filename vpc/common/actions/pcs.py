"""His PCs and the bot that they share (contracts 27.6), on the page `pcs`."""
from . import action as a

_WORDS = "computers join pair another invitation"
_BOT = "telegram chat token"
_HOST = {"host": "str(100)"}

ACTIONS = [
    a("vpc.pc.invite", "D/R", "Add one more PC", "pcs", {"bot": "bool", "login": "bool"}, _WORDS, ask="hold",
      before="Make an invitation for one more PC? Whoever has it within 24 hours can add a PC to yours.{note}",
      after="Invitation made."),
    a("vpc.pc.uninvite", "U/R", "Make the invitation void", "pcs", words=_WORDS, after="The invitation is void."),
    a("vpc.pc.forget", "D/R", "Take a PC off the list", "pcs", _HOST, "computers remove unpair", ask="hold",
      before="Take {name} off the list of {pc}? The two no longer know each other. What is installed on {name} "
             "stays there until it is removed at that PC.", after="{name} is off the list."),
    a("vpc.pc.alone", "D/R", "Trust a PC as your own", "pcs", _HOST | {"yes": "bool"}, "computers shared", ask="hold",
      before="{name} says that only you use it now. Trust {name}? Then {pc} trusts it like a PC of your own.",
      after="Saved."),
    a("vpc.bot.check", "U/R", "Check a bot token", "pcs", words=_BOT, log=False),
    a("vpc.bot.set", "D/R", "Give the bot a new token", "pcs", {"take": "bool?"}, _BOT, ask="hold",
      before="Use {name} for the chat of {pc}? The bot starts anew with this token.{note}",
      after="The bot has the new token."),
]
