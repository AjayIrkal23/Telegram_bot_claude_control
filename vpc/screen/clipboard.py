"""The clipboard of an X session, through GTK, which every GNOME has. It is touched only when he pastes or copies: it
may hold a password of somebody else (contracts 14, `copy` and `paste`)."""


class Clipboard:
    def __init__(self, started):
        """started(): GTK has just been loaded and has set its own handler for X errors."""
        self._started, self._board = started, None

    def _open(self):
        if self._board is None:
            import gi
            gi.require_version("Gtk", "3.0")
            gi.require_version("Gdk", "3.0")
            from gi.repository import Gdk, Gtk
            if not Gtk.init_check([])[0]:
                return None
            self._started()
            self._board, self._display = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD), Gdk.Display.get_default()
        return self._board

    def set(self, text: str) -> bool:
        """The main loop hands the text to whoever pastes."""
        board = self._open()
        if board is None:
            return False
        board.set_text(text, -1)
        self._display.sync()                    # before Ctrl+V, which goes over another connection
        return True

    def get(self, done) -> None:
        board = self._open()
        if board is None:
            done("")
        else:
            board.request_text(lambda _, text, *__: done(text or ""))

    def keep(self) -> None:
        """The clipboard manager of GNOME takes the text over, so that it outlives this process."""
        if self._board is not None:
            self._board.set_can_store(None)
            self._board.store()
