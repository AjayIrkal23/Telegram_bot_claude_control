"""GET over a unix socket: Docker's and snapd's. It blocks, so it runs in a thread."""
import http.client
import json
import socket


def get_json(path: str, url: str, timeout: float = 10):
    conn = http.client.HTTPConnection("local", timeout=timeout)
    conn.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        conn.sock.settimeout(timeout)
        conn.sock.connect(path)
        conn.request("GET", url)
        answer = conn.getresponse()
        if answer.status != 200:
            raise OSError(f"the answer was {answer.status}")
        return json.load(answer)
    finally:
        conn.close()
