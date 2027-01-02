"""Files in both directions (contracts 22): what went through, and the chat."""
from . import action as a

ACTIONS = [
    a("files.room", "U/A", "Free room for files", "files", {"path": "path"}, words="disk space full", log=False),
    a("files.to_chat", "U/A", "Send files to the chat", "files", {"items": "list(path,50)"},
      words="telegram share download", ask="tap", job=True,
      before="Send {n} from {pc} to your chat? Telegram keeps a copy.{others}"),        # {n}: "1 file", "3 files"
    a("transfers.cancel", "U/A", "Stop a transfer", "files", {"id": "str(16)"}, words="upload download cancel"),
    a("transfers.clear", "U/A", "Clear the list of transfers", "files", words="upload download history"),
    a("chat.folder", "U/A", "Folders for files from the chat", "files", {"path": "path", "on": "bool"},
      words="telegram save upload", ask="tap", ask_if={"on": True},
      before="Let files from the chat be saved in {name} on {pc}? A file that arrives there can be one that programs "
             "read on their own, such as CLAUDE.md or conftest.py."),
    a("vpc.chat.files", "D/R", "Let the chat take files", "files", {"minutes": "enum(5|15|60)"},
      words="telegram download allow", ask="hold",
      before="Let the chat list and take files of {pc} for {minutes} min? "
             "Whoever has your Telegram open can do it too.{others}"),
    a("chat.files", "U/A", "Whether the chat may take files", "files", words="telegram", log=False),
    a("vpc.chat.close", "L/R", "The chat takes no more files", "files", words="telegram stop"),
]
