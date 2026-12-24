"""The Bot API for the tests of files in the chat, on a port of its own. No tests in here."""
import email.policy
import json
import threading
import time
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "424242:AAsecretSECRETsecretSECRETsecretSECRET"


class FakeApi:
    """files[file_id] = (path that Telegram names, bytes). next: what the coming requests get instead of a good answer:
    (status, JSON), "cut" (half the body), "drop" (the line breaks) or "slow" (nothing for a while)."""

    def __init__(self):
        self.files: dict[str, tuple[str, bytes]] = {}
        self.next: list = []
        self.asked: list[str] = []              # methods, and "file" for each download
        self.sent: list[dict] = []              # {"method", "chat_id", ..., "files": [(name, bytes)]}
        self.release = threading.Event()        # ends "slow"
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                method = self.path.rsplit("/", 1)[1]
                api.asked.append(method)
                if self.path != f"/bot{TOKEN}/{method}":
                    return self.reply(401, {"ok": False, "description": "Unauthorized"})
                if self.trouble():
                    return None
                if method == "getFile":
                    found = api.files.get(json.loads(body)["file_id"])
                    if found is None:
                        return self.reply(400, {"ok": False, "description": "Bad Request: invalid file_id"})
                    size = len(found[1])
                    if size > 20 << 20:
                        return self.reply(400, {"ok": False, "description": "Bad Request: file is too big"})
                    result = {"file_id": "x", "file_size": size, "file_path": found[0]}
                    return self.reply(200, {"ok": True, "result": result})
                api.sent.append({"method": method, **api.form(self.headers["Content-Type"], body)})
                return self.reply(200, {"ok": True, "result": []})

            def do_GET(self):
                api.asked.append("file")
                start = f"/file/bot{TOKEN}/"
                data = next((data for path, data in api.files.values() if self.path == start + path), None)
                if data is None:
                    return self.reply(404, {"ok": False, "description": "Not Found"})
                if not self.trouble(data):
                    self.reply(200, data)

            def trouble(self, data: bytes = b"") -> bool:
                what = api.next.pop(0) if api.next else None
                if what is None or what == "good":
                    return False
                if what == "slow":
                    api.release.wait(30)
                if what == "cut":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data[:len(data) // 2])
                if what in ("slow", "cut", "drop"):
                    self.close_connection = True
                    self.connection.close()
                else:
                    self.reply(*what)
                return True

            def reply(self, status: int, answer) -> None:
                data = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

            def handle_one_request(self):
                try:
                    super().handle_one_request()
                except (ValueError, OSError):   # the connection was closed on purpose
                    self.close_connection = True

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass
        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    @staticmethod
    def form(kind: str, body: bytes) -> dict:
        """Read by Python's own parser, so that a form that only we understand is noticed."""
        parts = BytesParser(policy=email.policy.HTTP).parsebytes(b"Content-Type: " + kind.encode() + b"\r\n\r\n" + body)
        out: dict = {"files": []}
        for part in parts.iter_parts():
            assert not part.defects, part.defects
            data = part.get_payload(decode=True)
            if part.get_filename() is None:
                out[part.get_param("name", header="content-disposition")] = data.decode()
            else:
                out["files"].append((part.get_filename(), data))
        if "media" in out:
            out["media"] = json.loads(out["media"])
        return out

    def names(self) -> list[list[str]]:
        """The names of the files in each message."""
        return [[name for name, _ in message["files"]] for message in self.sent]

    def add(self, file_id: str, data: bytes = b"x" * 1000, path: str | None = None) -> dict:
        """A file that lies at Telegram -> what the bot knows of it."""
        self.files[file_id] = (path or f"documents/file_{len(self.files)}.bin", data)
        return {"file_id": file_id, "name": f"{file_id}.bin", "size": len(data), "kind": "document",
                "at": int(time.time())}

    def close(self) -> None:
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
