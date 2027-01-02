"""A line to Telegram that fails: he reads a sentence, the class that Python gave it goes to the journal only."""
import socket
import urllib.error
import urllib.request

import pytest

from vpc.common.files import telegram

SECRET = "123456:a-made-up-token"


@pytest.mark.parametrize("reason, said", [
    (socket.gaierror(socket.EAI_AGAIN, "Temporary failure in name resolution"), "The line to Telegram broke."),
    (TimeoutError("timed out"), "Telegram did not answer in time."),
], ids=["no name look-up", "no answer"])
def test_no_class_of_python_reaches_him(monkeypatch, caplog, reason, said):
    def fail(request, timeout):
        raise urllib.error.URLError(reason)

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    with pytest.raises(telegram.Trouble) as told:
        telegram.fetch(SECRET, "F1")
    assert str(told.value) == said
    assert type(reason).__name__ in caplog.text and SECRET not in caplog.text
