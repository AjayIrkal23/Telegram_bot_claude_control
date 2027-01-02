"""Secrets out of command lines and action arguments (security.md 4.7, contracts 16). `EXAMPLE` is the secret
in every line here: it must never come out."""
import json
import time

import pytest

from vpc.common import mask, registry
from vpc.common.protocol import b64u

LONG = "EXAMPLEabcdefghijklmnopqrstuvwxyz012345"
SECRETS = [
    ["mysql", "-u", "root", "-pEXAMPLE", "shop"], ["mariadb-dump", "-p", "EXAMPLE"],
    ["sshpass", "-p", "EXAMPLE", "ssh", "u@h"], ["redis-cli", "-a", "EXAMPLE"],
    ["curl", "-u", "bob:EXAMPLE", "https://x"], ["curl", "--user=bob:EXAMPLE"],
    ["docker", "login", "-u", "bob", "-p", "EXAMPLE"], ["zip", "-P", "EXAMPLE", "a.zip", "f"],
    ["ipmitool", "-I", "lanplus", "-H", "10.0.0.1", "-U", "admin", "-P", "EXAMPLE", "power", "on"],
    ["app", "--password", "EXAMPLE"], ["app", "--password", "EXAMPLE with spaces"], ["app", "--password=EXAMPLE"],
    ["app", "--api-key", "EXAMPLE"], ["app", "--client-secret=EXAMPLE"], ["app", "-passin", "pass:EXAMPLE"],
    ["cloudflared", "tunnel", "run", "--token", "EXAMPLE"], ["app", "--pin", "EXAMPLE"], ["app", "--cookie=EXAMPLE"],
    ["env", "-i", "DB_PASS=Hun EXAMPLE", "HOME=/home/x", "zsh"], ["env", "MYSQL_PWD=EXAMPLE", "mysql"],
    "TOKEN=EXAMPLE run", "API_KEY=EXAMPLE", "PGPASSWORD=EXAMPLE psql", "AWS_SECRET_ACCESS_KEY=EXAMPLE aws s3 ls",
    "export ANTHROPIC_API_KEY=EXAMPLE && claude", "app --password EXAMPLE --port 80",
    "app --password 'My EXAMPLE x' -v", 'app --password="My EXAMPLE" -v', "app password = EXAMPLE",
    "app token: EXAMPLE",
    ["psql", "postgresql://app:EXAMPLE@db:5432/shop"], ["psql", "postgresql://app:Hu/EXAMPLE@db/shop"],
    ["git", "clone", "https://x-access-token:EXAMPLE@github.com/o/r.git"],
    ["git", "clone", "https://EXAMPLE@github.com/o/r"], ["rsync", "bob:EXAMPLE@host:/srv", "."],
    ["app", "--proxy=bob:EXAMPLE@10.0.0.1:3128"],
    ["curl", "https://api.example.com/x?access_token=EXAMPLE&page=2"], ["wget", "https://x/y?sig=EXAMPLE"],
    ["curl", "-H", "Authorization: Bearer EXAMPLE", "https://x"], ["curl", "-H", "X-Api-Key: EXAMPLE"],
    "curl -H 'Authorization: Bearer EXAMPLE' https://x", "curl -H Authorization:EXAMPLE https://x",
    'curl -H "Cookie: session=EXAMPLE" https://x', "curl --header Authorization: token EXAMPLE",
    ["curl", "-d", '{"user":"bob","password":"EXAMPLE"}'], ["app", '--json={"api_token": "EXAMPLE"}'],
    '{"password": "EXAMPLE", "user": "bob"}', ["curl", "-d", "user=bob&password=EXAMPLE"],
    ["sh", "-c", "echo EXAMPLE | sudo -S apt update"], "echo 'bob:EXAMPLE' | chpasswd",
    "sudo -S true <<< EXAMPLE", ["bash", "-lc", "printf %s EXAMPLE | docker login --password-stdin -u bob"],
    ["sh", "-c", "TOKEN=EXAMPLE ./run.sh"], ["nmcli", "dev", "wifi", "connect", "Home", "password", "EXAMPLE"],
    ["nmcli", "con", "modify", "x", "wifi-sec.psk", "EXAMPLE"], ["wpa_passphrase", "Home", "EXAMPLE"],
    ["htpasswd", "-b", "file", "bob", "EXAMPLE"], ["tmux", "-L", "claude-rc", "send-keys", "-l", "--", "EXAMPLE"],
    f"run 123456789:{LONG}", f"https://api.telegram.org/bot123456789:{LONG}/sendMessage",
    f"run ghp_{LONG}", f"run github_pat_{LONG}", f"run sk-ant-api03-{LONG}", f"run xoxb-{LONG}",
    f"run eyJ{LONG}.eyJ{LONG}.{LONG}", f"run {LONG}", "https://hooks.slack.com/services/T0/B0/EXAMPLE",
    "https://discord.com/api/webhooks/123/EXAMPLE", "-----BEGIN EXAMPLE PRIVATE KEY-----\nEXAMPLE\n",
    ["app\0--password\0EXAMPLE"], "sshd: x --token=EXAMPLE [listener]",
    ["app", "--header=Authorization: Bearer EXAMPLE"], "app --authorization=Bearer EXAMPLE",
    "curl -HAuthorization:Bearer EXAMPLE", ["curl", "-uEXAMPLE:x"],
    ["aws", "configure", "set", "aws_secret_access_key", "EXAMPLE"],
    ["npm", "config", "set", "//r/:_authToken", "EXAMPLE"],
    ["az", "login", "-u", "bob", "-p", "EXAMPLE"], ["helm", "registry", "login", "-p", "EXAMPLE", "host"],
    ["openssl", "passwd", "-6", "EXAMPLE"], ["mkpasswd", "-m", "yescrypt", "EXAMPLE"],
    ["sh", "-c", "echo EXAMPLE | sudo -kS true"], ["sh", "-c", "echo EXAMPLE | sudo tee /etc/x"],
    ["xdotool", "type", "EXAMPLE"], ["mount", "-o", "username=a,password=EXAMPLE,vers=3", "//h/s", "/mnt"],
    ["docker", "run", "-e", "POSTGRES_PASSWORD=two EXAMPLE", "postgres"], ["run", "--env=API_KEY=EXAMPLE"],
    "Server=db;Database=x;Pwd=EXAMPLE",
    ["xfreerdp", "/v:host", "/u:bob", "/p:EXAMPLE"], ["xfreerdp3", "/gp:EXAMPLE"], ["wlfreerdp", "/p:two EXAMPLE"],
    ["lftp", "-u", "bob,EXAMPLE", "ftp://h"], ["lftp", "-e", "open -u bob,EXAMPLE h; ls"],
    ["lftp", "--user", "bob,EXAMPLE"], ["mongo", "--eval", "db.auth('a','EXAMPLE')"],
    ["mongosh", "shop", "--eval=db.auth('a', 'EXAMPLE')"], "mongo --eval \"db.auth('a', 'EXAMPLE')\" --quiet",
    # the program hides behind a shell's separators, or inside the JSON of a saved command
    ["sh", "-c", "cd /srv&&mysql -uroot -pEXAMPLE shop"], "cd /x;mysql -pEXAMPLE", "echo $(mysql -pEXAMPLE db)",
    "echo `mysql -pEXAMPLE db`", "a&&sshpass -p EXAMPLE ssh h", "true||(redis-cli -a EXAMPLE ping)",
    '{"name": "x", "command": "mysql -pEXAMPLE"}', '[{"cmd":"curl -u a:EXAMPLE x"}]',
    ["redis-cli", "AUTH", "EXAMPLE"], ["redis-cli", "-h", "db", "auth", "bob", "EXAMPLE"],
    ["valkey-cli", "-a", "EXAMPLE"],
    ["redis-cli", "config", "set", "requirepass", "EXAMPLE"], ["redis-cli", "config", "set", "masterauth", "EXAMPLE"],
    ["ngrok", "config", "add-authtoken", "EXAMPLE"], ["ngrok", "authtoken", "EXAMPLE"],
    ["sqlcmd", "-S", "x", "-U", "sa", "-P", "EXAMPLE"], ["twine", "upload", "-u", "__token__", "-p", "EXAMPLE"],
    ["unrar", "x", "-pEXAMPLE", "a.rar"], ["rar", "a", "-hpEXAMPLE", "a.rar"],
    ["ldapmodify", "-D", "cn=a", "-w", "EXAMPLE"], ["ldappasswd", "-s", "EXAMPLE", "-x"],
    ["hydra", "-l", "a", "-p", "EXAMPLE", "ssh://h"],
    *(f"run {prefix}EXAMPLEabcdefghijklmnop" for prefix in
      ("pypi-AgE", "sk_live_", "rk_live_", "whsec_", "ya29.", "glsa_", "shpat_", "dop_v1_")),
]


@pytest.mark.parametrize("line", SECRETS, ids=lambda line: str(line)[:60])
def test_a_secret_never_comes_out(line):
    shown = mask.command(line)
    assert "EXAMPLE" not in shown and "***" in shown, shown


READABLE = [
    ["/usr/bin/python3", "bot.py"], ["systemctl", "--user", "status", "vpc-agent.service"], ["mkdir", "-p", "/tmp/x"],
    ["docker", "run", "-p", "8080:80", "nginx:1.25"], ["ssh", "docketrun@192.168.29.133"],
    ["ssh", "-i", "/home/x/.ssh/id"], ["git", "clone", "git@github.com:owner/repo.git"],
    ["cat", "/etc/passwd", "passwords.txt"],
    ["claude", "remote-control", "--spawn", "same-dir", "--name", "mercy", "--permission-mode", "bypassPermissions"],
    ["env", "SSH_AUTH_SOCK=/run/user/1000/keyring/ssh", "XAUTHORITY=/run/user/1000/gdm/Xauthority"],
    ["app", "--password-file", "/etc/app/pw", "--key-file=/etc/ssl/x.key", "--port", "80"],
    ["containerd-shim-runc-v2", "-namespace", "moby", "-id", "0123456789abcdef" * 4],
    ["chrome", "--type=renderer", "--field-trial-handle=3,i,1234567,262144", "--shared-files=v8_data:100"],
    ["curl", "http://localhost:3000/api/users?page=2&sort=name"], ["docker", "pull", "nginx:1.25@sha256:" + "a" * 64],
    ["gnome-shell", "--mode=ubuntu"], ["DOCKET-Flask_Application-5001"], ["apt-get", "install", "passwd"],
    ["sh", "-c", "echo hello | grep -c h"], ["ls", "-la", "/home/mercy/CODE_FILES/face_detect"],
    ["pytest", "test_token.py", "-q"], ["vim", "src/api/webhooks/handler.py"], ["journalctl", "-u", "ssh", "-n", "50"],
    ["ssh", "-L", "8080:localhost:3000", "host"], ["node", "server.js", "--max-old-space-size=4096"],
    ["loginctl", "show-session", "2", "-p", "Type"], ["openssl", "x509", "-in", "cert.pem", "-noout"],
    ["xdotool", "key", "ctrl+c"], ["rsync", "-a", "--exclude=.git", "src/", "dst/"],
    ["sh", "-c", "cd /srv;ls -la&&ssh -p 22 host"], ["redis-cli", "-p", "6380", "ping"], ["rar", "l", "a.rar"],
    ["pip", "install", "pypi-simple-index-helper"],
    # seen running on mercy: the X server's -auth names a file
    ["/usr/bin/Xwayland", ":0", "-rootless", "-auth", "/run/user/1000/.mutter-Xwaylandauth.Z2ML03"],
]


@pytest.mark.parametrize("argv", READABLE, ids=lambda argv: " ".join(argv)[:60])
def test_everything_else_stays_readable(argv):
    assert mask.command(argv) == " ".join(argv)


def test_text_keeps_its_shape_and_only_the_secret_goes():
    assert mask.command("run  --token EXAMPLE\t--port 80 ") == "run  --token ***\t--port 80 "
    title = "postgres: cvat cvat 172.18.0.5(40000) idle"
    assert mask.command(title) == title
    assert mask.command(["psql", "postgresql://app:EXAMPLE@db/shop"]) == "psql postgresql://***@db/shop"
    assert mask.command(["curl", "https://x/y?token=EXAMPLE&page=2"]) == "curl https://x/y?token=***&page=2"
    assert mask.command("") == "" and mask.command([]) == ""
    mask.command(["a\udcff\ud800"]).encode()                          # what comes out can always be sent


def test_args_go_without_secret_and_text():
    given = {"ssid": "SG9tZQ", "hidden": False, "secret": {"password": "EXAMPLE"}}
    assert mask.args("net.wifi.join", given) == {"ssid": "SG9tZQ", "hidden": False}
    assert mask.args("files.write", {"path": "/a", "text": "EXAMPLE", "sha256": "ab" * 32}) == {
        "path": "/a", "sha256": "ab" * 32}
    assert mask.args("term.root.paste", {"id": "t1", "text": "EXAMPLE"}) == {"id": "t1"}
    nested = {"opts": {"password": "EXAMPLE", "n": 1, "text": "EXAMPLE"}}
    assert mask.args("x.y", nested) == {"opts": {"password": "***", "n": 1}}


def test_one_time_numbers_and_pairing_values_are_hidden():
    assert mask.args("vpc.web.approve", {"number": "1234 5678"}) == {"number": "***"}
    given = {"ask": "a1", "ok": True, "value": "123456"}
    assert mask.args("bt.answer", given) == {"ask": "a1", "ok": True, "value": "***"}


def test_logins_in_addresses_and_secrets_in_values_are_hidden_in_args():
    shown = mask.args("apps.open", {"target": "https://u:EXAMPLE@h/p?token=EXAMPLE"})
    assert shown == {"target": "https://***@h/p?token=***"}
    proxy = mask.args("net.proxy.set", {"mode": "manual", "http": "http://u:EXAMPLE@p:3128"})
    assert proxy["http"] == "http://***@p:3128"
    custom = mask.args("settings.set", {"id": "custom", "value": '{"cmd": "a --token EXAMPLE"}'})
    assert "EXAMPLE" not in json.dumps(custom)
    assert mask.args("files.rename", {"path": "/a", "name": "password: EXAMPLE x"})["name"] == "password: ***"


def test_long_text_is_cut_at_200_and_a_list_at_5():
    shown = mask.args("files.delete", {"items": [f"/f{n}" for n in range(9)], "typed": "d" * 300})
    assert shown == {"items": ["/f0", "/f1", "/f2", "/f3", "/f4"], "typed": "d" * 200}
    late = mask.args("x.y", {"a": "x " * 150 + "--token EXAMPLE"})["a"]       # masked first, cut after
    assert len(late) == 200 and "EXAMPLE" not in late


def test_names_as_bytes_are_readable_and_can_be_written_to_the_log():
    shown = mask.args("files.trash", {"items": ["/a"], "items_b": [b64u(b"/b\xff")], "path_b": b64u(b"/c")})
    assert shown == {"items": ["/a", "/b?"], "path": "/c"}
    escaped = mask.args("files.stat", {"path": "/a\udcff"})
    json.dumps(escaped, ensure_ascii=False).encode()
    assert mask.args("files.stat", {"path_b": "!!"}) == {"path": "***"}
    assert mask.args("auth.lock", None) == {} and mask.args("no.such", ["EXAMPLE"]) == {}


def test_of_the_registry_only_the_two_one_time_values_are_hidden_besides_text():
    hidden = set()
    for action_id, entry in registry.load().items():
        given = {name: "plain" for name in entry["args"]}
        shown = mask.args(action_id, given)
        hidden |= {f"{action_id}.{name}" for name in given if name != "text" and shown.get(name) != "plain"}
    assert hidden == {"vpc.web.approve.number", "bt.answer.value"}


def test_numbers_and_switches_stay_what_they_are():
    assert mask.args("proc.signal", {"pid": 5, "start": 7, "sig": "term"}) == {"pid": 5, "start": 7, "sig": "term"}
    assert mask.args("sound.volume", {"value": 0.5, "kind": "sink", "ref": "x"})["value"] == 0.5


TYPESCRIPT = """import { useState } from "react";
export function LoginForm({ onSubmit }: { onSubmit: (password: string) => Promise<void> }) {
  const [password, setPassword] = useState("");
  const token = localStorage.getItem("token") ?? "";
  return <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />;
}
"""


@pytest.mark.parametrize("text", [
    "x\n-----BEGIN EXAMPLE PRIVATE KEY-----\nEXAMPLE\n", f'const BOT = "123456789:{LONG}";', f"key: ghp_{LONG}",
    f"const k = '{LONG}';",
])
def test_holds_secret_knows_a_key_a_bot_token_and_a_token_by_its_shape(text):
    assert mask.holds_secret("line\n" * 1000 + text) is True


def test_holds_secret_is_not_a_word_about_secrets_or_a_commit_id():
    assert mask.holds_secret(TYPESCRIPT) is False
    assert mask.holds_secret("fixes 8856e58fd24b705c8b67d1d1ae06876a57e4bc34, -----BEGIN here") is False
    assert mask.holds_secret("") is False
    started = time.process_time()
    for piece in ("a", "-----BEGIN ", "123456:", "eyJ."):
        mask.holds_secret(piece * (2_097_152 // len(piece)))
    assert time.process_time() - started < 5


# made up: the line of the server (contracts 27.2), the join secret in it, a bot token, a password of the web login
LINE = "vpc1." + b64u(json.dumps({"v": 1, "join": "0f9a" * 16}).encode())
JOIN, TOKEN, PASSWORD = "0f9a" * 16, f"123456789:{LONG}", "correct-horse-7staple"
AROUND = [
    lambda named, value: f"error: {named} {value} was not taken", lambda named, value: ["prog", f"--{named}", value],
    lambda named, value: ["prog", f"--{named}={value}"], lambda named, value: f"wss://a.example.in/x?{named}={value}&n=1",
    lambda named, value: json.dumps({named: value, "n": 1}), lambda named, value: json.dumps({"server": {named: value}}),
    lambda named, value: ["curl", "-d", json.dumps({named: value})],
    lambda named, value: f'{{"domain": "x", "{named}": "{value}", "cut', lambda named, value: f"{named.upper()}={value}",
    lambda named, value: f"curl -d '{{\\\"{named}\\\": \\\"{value}\\\"}}' u",
]


@pytest.mark.parametrize("named,value", [("join", JOIN), ("password", PASSWORD), ("line", LINE), ("token", TOKEN)])
def test_what_lets_a_pc_or_a_person_in_never_survives(named, value):
    for around in AROUND:
        line = around(named, value)
        assert value[-20:] not in mask.command(line), line
    for given in ({named: value}, {"server": {named: value}}, {"items": [f"{named}={value}"]}):
        assert value[-20:] not in json.dumps(mask.args("files.download", given)), given


@pytest.mark.parametrize("secret", [LINE, TOKEN])
def test_a_line_and_a_token_are_known_by_their_shape_alone(secret):
    for line in (secret, f"could not use {secret} here", ["vpc", "setup", secret], f"https://pc.example.in/#{secret}",
                 f"https://api.example.org/bot{secret}/getMe"):
        assert secret[-20:] not in mask.command(line), line
    assert secret[-20:] not in json.dumps(mask.args("files.download", {"name": f"x {secret} y"}))


def test_no_draft_is_kept_of_a_file_with_the_line_or_the_join_secret():
    assert mask.holds_secret(f"server\n{LINE}\n") is True
    assert mask.holds_secret(f'{{"front": {{\n  "join": "{JOIN}"\n}}}}') is True
    assert mask.holds_secret("vpc1 join, vpc1.txt, joined " + "0f" * 20) is False
    assert mask.command("sha256 " + JOIN) == "sha256 " + JOIN       # a checksum stays readable


HOSTILE = ["a", "=", ":", "@", "-", "1", "?", "&", "'", '"', "|", ".", "eyJ", "123456:", "://a:", "a@", "a ", "a:",
           "--password ", "password= ", "' ", "echo x | ", "a=&", "token:", "<<<", "-----BEGIN ", "x?key=&", "A1a-",
           ";", "((", '{"', "a;mysql ", "-hp", "vpc1.", "join=", "join                 "]


@pytest.mark.parametrize("piece", HOSTILE)
def test_hostile_long_input_stays_fast(piece):
    text = piece * (200_000 // len(piece))
    started = time.process_time()                     # not the clock on the wall: this PC may be busy with others
    for line in (text, [text], "https://" + text, "--password=" + text):
        mask.command(line)
    assert time.process_time() - started < 3          # a pattern that backtracks takes minutes here
