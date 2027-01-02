"""Files as root (contracts 10.3 and 15): the answers of files.*, from the same shared code."""
from vpc.common import files

from ..verbs import rootfiles as work
from ..verbs import uploadnotes

VERBS = {"rfiles.list": work.plain(files.list), "rfiles.stat": work.plain(files.stat),
         "rfiles.read": work.plain(files.read), "rfiles.write": work.plain(files.write),
         "rfiles.mkdir": work.plain(files.mkdir), "rfiles.rename": work.plain(files.rename),
         "rfiles.delete": work.plain(files.delete), "rfiles.chmod": work.plain(files.chmod),
         "rfiles.chown": work.plain(files.chown), "rfiles.copy": work.copy, "rfiles.move": work.move,
         "rfiles.search": work.search, "rfiles.du": work.du, "rfiles.upload": work.upload,
         "rfiles.download": work.download}

STREAMS = {"rfiles.download": work.send, "rfiles.upload": work.receive}
setup = uploadnotes.setup
