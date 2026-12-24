"""The work of files.* and rfiles.*, once for the user's agent and for vpc-root (contracts 15 and 18).

One function per action, its arguments named as the action's. Standard library only; blocking, so callers use a
thread. Errors are VpcError, with extra.reason gone | permission | exists | full | link | name | typed."""
from .browse import list_dir as list  # noqa: A004 - named as the action
from .browse import read, stat
from .change import chmod, chown, delete, mkdir, rename, write
from .jobs import copy_command, du_command, search_command
from .send import file_to, zip_to
from .upload import Upload

__all__ = ["Upload", "chmod", "chown", "copy_command", "delete", "du_command", "file_to", "list", "mkdir", "read",
           "rename", "search_command", "stat", "write", "zip_to"]
