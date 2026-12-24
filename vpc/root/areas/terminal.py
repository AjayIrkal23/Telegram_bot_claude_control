"""Root terminals (contracts 10.3, 13)."""
from ..verbs import terminals, termview

VERBS = {"term.root.new": terminals.new, "term.root.attach": terminals.attach, "term.root.history": terminals.history,
         "term.root.paste": terminals.paste, "term.root.rename": terminals.rename, "term.root.close": terminals.close}

STREAMS = {"term.root": termview.view}

READS = {"terms": terminals.listed}

setup = termview.setup
