"""What app.js sends, with the checks that it makes of the answers. No tests in here."""
import base64
import hashlib
import hmac
import http.client
import json

from test_install_bench import PASSWORD, PIN
from test_install_world import TOKEN

from vpc.install import session


class Page:
    def __init__(self, app, url: str):
        self.app, self.port = app, app.port
        key = base64.urlsafe_b64decode(url.partition("#")[2] + "==")
        self.open_key, self.proof, self.cookie = session.b64u(key[:16]), key[16:], ""

    def raw(self, method: str, path: str, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        base = {"Host": f"127.0.0.1:{self.port}"}
        if self.cookie:
            base["Cookie"] = self.cookie
        if method == "POST":
            base |= {"X-Setup": "1", "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}
        connection.request(method, path, json.dumps(body).encode() if body is not None else None,
                           base | (headers or {}))
        answer = connection.getresponse()
        data = answer.read()
        found = answer.status, dict(answer.getheaders()), data
        connection.close()
        return found

    def ask(self, method: str, path: str, body=None):
        status, headers, data = self.raw(method, path, body)
        assert headers["X-Proof"] == session.b64u(
            hmac.new(self.proof, path.encode() + b"\n" + data, hashlib.sha256).digest()), path
        assert TOKEN.encode() not in data and PASSWORD.encode() not in data and PIN.encode() not in data, path
        if "Set-Cookie" in headers:
            self.cookie = headers["Set-Cookie"].partition(";")[0]
            assert "HttpOnly" in headers["Set-Cookie"] and "SameSite=Strict" in headers["Set-Cookie"]
        found = json.loads(data)
        return found["data"] if found["ok"] else found

    def open(self):
        return self.ask("POST", "/api/open", {"key": self.open_key})

    def post(self, name: str, **body):
        return self.ask("POST", f"/api/{name}", body)

    def get(self, name: str):
        return self.ask("GET", f"/api/{name}")
