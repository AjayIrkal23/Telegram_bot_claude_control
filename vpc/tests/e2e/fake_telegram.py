"""The Bot API of the end-to-end run: it writes down what it gets, and signs init_data as Telegram does (contracts 7),
with a key of its own."""
import json
import threading
import time
from base64 import urlsafe_b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

OWNER, BOT = 4711, 99


class Telegram:
    def __init__(self, path: Path):
        self.path = path
        path.touch()
        self.key = Ed25519PrivateKey.generate()
        raw = serialization.Encoding.Raw, serialization.PublicFormat.Raw
        self.public = self.key.public_key().public_bytes(*raw).hex()

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                token, method = self.path.split("/bot", 1)[1].rsplit("/", 1)
                with open(path, "a") as file:
                    file.write(json.dumps({"method": method, **body}) + "\n")
                # what a new token is checked with (contracts 27.7): the bot of the token, and no webhook
                said = {"getMe": {"id": int(token.split(":")[0]), "username": "testbot", "first_name": "Test"},
                        "getWebhookInfo": {"url": ""}}.get(method, {"message_id": 1})
                answer = json.dumps({"ok": True, "result": said}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, *_):
                pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def messages(self) -> list[dict]:
        return [json.loads(line) for line in self.path.read_text().splitlines()]

    def init_data(self, when: float | None = None, user: int = OWNER) -> str:
        fields = {"auth_date": str(int(when or time.time())), "query_id": "AAx",
                  "user": json.dumps({"id": user, "first_name": "Ajay"})}
        text = f"{BOT}:WebAppData\n" + "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
        signature = urlsafe_b64encode(self.key.sign(text.encode())).rstrip(b"=").decode()
        return urlencode({**fields, "hash": "0" * 64, "signature": signature})

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
