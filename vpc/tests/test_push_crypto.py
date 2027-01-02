"""Encryption, signature and addresses of a notification (contracts 19.4). The other side is data/push/service.py, which
shares no line with the code under test."""

import json
import os
import ssl
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from vpc.common.protocol import b64u, unb64u
from vpc.root.push import address
from vpc.root.push.crypto import PushKey, encrypt
from vpc.root.push.sender import Answer, post
from vpc.tests.data.push import service

FCM = "https://fcm.googleapis.com/fcm/send/abc:APA91bF-x_y"
CURVE = ec.SECP256R1()

# RFC 8291, section 5 and appendix A
TEXT = b"When I grow up, I want to be a watermelon"
UA_PRIVATE = "q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"
UA_PUBLIC = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
AS_PRIVATE = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
AUTH, SALT = "BTBZMqHH6r4Tts7J_aSIgg", "DGv6ra1nlYgDCS1FRnbzlw"
BODY = (
    "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl"
    "7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
)


def private(text: str) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(unb64u(text), "big"), CURVE)


def test_the_bytes_of_the_example_in_rfc_8291():
    made = encrypt(TEXT, unb64u(UA_PUBLIC), unb64u(AUTH), block=1, own=private(AS_PRIVATE), salt=unb64u(SALT))
    assert b64u(made) == BODY


def test_what_the_browser_opens_is_the_text_and_every_length_looks_the_same():
    own, auth = ec.generate_private_key(CURVE), os.urandom(16)
    point = own.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    sizes = set()
    for text in (b"", b"x", b"short", b"y" * 511, "Ä€😀".encode() * 10):
        body = encrypt(text, point, auth)
        assert service.decrypt(body, own, auth) == (text, 512)
        sizes.add(len(body))
    assert len(sizes) == 1
    assert service.decrypt(encrypt(b"z" * 512, point, auth), own, auth) == (b"z" * 512, 1024)
    assert encrypt(b"x", point, auth) != encrypt(b"x", point, auth)  # a new key and salt for each


def test_the_signature_is_that_of_this_pc_and_names_the_service(tmp_path):
    key = PushKey(tmp_path / "push_key.pem")
    said, k = service.claims(
        f"vapid t={key.token('https://web.push.apple.com', 'https://pc.x', 1000.9)}, k={b64u(key.public)}"
    )
    assert said == {"aud": "https://web.push.apple.com", "exp": 1000, "sub": "https://pc.x"} and unb64u(k) == key.public
    other = PushKey(tmp_path / "other.pem")
    with pytest.raises(InvalidSignature):
        service.claims(f"vapid t={other.token('https://a', 'https://b', 1)}, k={b64u(key.public)}")


def test_the_key_is_kept_for_root_alone_and_a_broken_one_makes_place_for_a_new_one(tmp_path):
    path = tmp_path / "push_key.pem"
    first = PushKey(path)
    assert path.stat().st_mode & 0o777 == 0o600
    assert PushKey(path).public == first.public
    path.write_bytes(b"not a key")
    assert PushKey(path).public != first.public
    assert (tmp_path / "push_key.pem.broken").exists()


@pytest.mark.parametrize(
    "endpoint",
    [
        FCM,
        "https://fcm.googleapis.com/wp/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/gAAAAAB",
        "https://web.push.apple.com/QGuQyavXutnMR",
        "https://wns2-par02p.notify.windows.com/w/?token=BQYAAAD%2fx%3d",
    ],
)
def test_the_four_services_are_known(endpoint):
    assert address.known(endpoint)


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://127.0.0.1/fcm/send/x",
        "http://fcm.googleapis.com/fcm/send/x",
        "https://fcm.googleapis.com.example.net/fcm/send/x",
        "https://fcm.googleapis.com:8443/fcm/send/x",
        "https://fcm.googleapis.com:443/fcm/send/x",
        "https://x@fcm.googleapis.com/fcm/send/x",
        "https://x:y@fcm.googleapis.com/fcm/send/x",
        "https://fcm.googleapis.com/v1/projects/x",
        "https://fcm.googleapis.com/fcm/send/",
        "https://fcm.googleapis.com/fcm/send/../../v1/x",
        "https://fcm.googleapis.com/fcm/send/%2e%2e/%2e%2e/v1/x",
        "https://fcm.googleapis.com/fcm/send/..%2f..%2fv1",
        "https://fcm.googleapis.com/fcm/send/a\\b",
        "https://fcm.googleapis.com/fcm/send/a#b",
        "https://fcm.googleapis.com/fcm/send/a b",
        "https://fcm.googleapis.com/fcm/send/a\r\nHost: x",
        "https://fcm.googleapis.com/fcm/send/ä",
        "https://fcm.googleapis.com/fcm/send/x\n",
        "https://push.apple.com/x",
        "https://evilpush.apple.com/x",
        "https://web.push.apple.com.x.de/x",
        "https://web_push.apple.com/x",
        "https://notify.windows.com/x",
        "https://a/.notify.windows.com/x",
        "https://a?.push.apple.com/x",
        "https://updates.push.services.mozilla.com/other/x",
        "HTTPS://fcm.googleapis.com/fcm/send/x",
        "file:///etc/passwd",
        "",
        None,
        7,
        ["x"],
        FCM + "a" * 2048,
        "http://127.0.0.1:8080/send/x",
    ],
)
def test_no_other_address_is(endpoint):
    assert not address.known(endpoint)


def test_a_fake_service_counts_only_where_the_settings_name_one():
    assert address.known("http://127.0.0.1:81/send/x", "http://127.0.0.1:81")
    for endpoint in (
        "http://127.0.0.1:8181/send/x",
        "http://127.0.0.1:81",
        "http://127.0.0.1:81/",
        "http://127.0.0.1:81/a/../b",
    ):
        assert not address.known(endpoint, "http://127.0.0.1:81")


# one request


def test_a_redirect_is_an_answer_like_any_other_and_nobody_follows_it():
    with service.PushService() as fake:
        sub = fake.subscribe("")
        fake.answer(302)
        assert post(sub["endpoint"], {}, b"", 2) == Answer(400)  # nothing signed it, and the fake says so
        fake.answer(302)
        fake.take = lambda *_: (302, 0)
        assert post(sub["endpoint"], {}, b"", 2) == Answer(302)


def test_a_certificate_that_nobody_vouches_for_ends_it(tmp_path):
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-days",
            "1",
            "-keyout",
            tmp_path / "k",
            "-out",
            tmp_path / "c",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=DNS:localhost",
        ],
        check=True,
        capture_output=True,
    )
    got = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(self.path)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / "c", tmp_path / "k")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.handle_error = lambda *_: None
    Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    try:
        assert post(f"https://localhost:{server.server_port}/x", {}, b"secret", 2) == Answer() and got == []
    finally:
        server.shutdown()
        server.server_close()


def test_nobody_there_and_an_answer_that_is_none():
    assert post("http://127.0.0.1:1/x", {}, b"", 1) == Answer()
    assert post("http://127.0.0.1:1/x", {}, b"", 1, lambda: False) == Answer(404)  # locked: not even a connection

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            data = json.dumps({"reason": "Bad\nJwt"}).encode()
            self.send_response(429)
            self.send_header("Retry-After", "99999")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    try:
        answer = post(f"http://127.0.0.1:{server.server_port}/x", {}, b"1", 2)
    finally:
        server.shutdown()
        server.server_close()
    assert answer == Answer(429, "", 3600) and answer.again and not Answer(403, "BadJwtToken").again
