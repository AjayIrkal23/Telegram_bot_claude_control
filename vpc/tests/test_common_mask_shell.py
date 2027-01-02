"""Secrets as people really type them: in quotes, behind clustered flags, through pipes, in addresses with odd
characters, and as JSON. `EXAMPLE` is the secret in every line here."""
import json
import time

import pytest

from vpc.common import mask

LONG = "EXAMPLEabcdefghijklmnopqrstuvwxyz012345"


@pytest.mark.parametrize("line,shown", [
    ("mysql -u root -p'two EXAMPLE' shop", "mysql -u root -p*** shop"),
    ('mysql -p"two EXAMPLE" shop', "mysql -p*** shop"),
    ("mysql -ptwo\\ EXAMPLE shop", "mysql -p*** shop"),
    ("xfreerdp /p:'two EXAMPLE' /v:h", "xfreerdp /p:*** /v:h"),
    ("mongo --eval=\"db.auth('a', 'EXAMPLE')\" -q", "mongo --eval=*** -q"),
    ("app --password 'it'\\''s EXAMPLE' -v", "app --password *** -v"),
    ('app --password "a\\" EXAMPLE" -v', "app --password *** -v"),
    ("app --password $'two EXAMPLE' -v", "app --password *** -v"),
    ("app --password two\\ EXAMPLE -v", "app --password *** -v"),
    ("app --password=pre'two EXAMPLE' -v", "app --password=*** -v"),
    ("PASSWORD='it'\\''s EXAMPLE' run", "PASSWORD=*** run"),
    ("PASSWORD=two\\ EXAMPLE run", "PASSWORD=*** run"),
    ('{"password": "a\\" EXAMPLE", "user": "bob"}', '{"password": "***", "user": "bob"}'),
    ('x {"password": "a\\" EXAMPLE", "user": "bob"}', 'x {"password": *** "user": "bob"}'),
    ("curl -H 'X-Key:EXAMPLE' https://x", "curl -H 'X-Key:*** https://x"),
    ("curl -H 'X-Key:two EXAMPLE' https://x", "curl -H 'X-Key:*** https://x"),
    ('sh -c "run {\\"password\\":\\"two EXAMPLE\\"}" next', 'sh -c "run {\\"password\\":*** next'),
    # the password of an address with a space in it
    ("ffmpeg -i 'rtsp://admin:two EXAMPLE@10.0.0.5/s' out.mp4", "ffmpeg -i 'rtsp://*** out.mp4"),
    ('ffmpeg -i "rtsp://admin:p@ss EXAMPLE@10.0.0.5/s" out.mp4', 'ffmpeg -i "rtsp://*** out.mp4'),
    ("ffmpeg -i 'rtsp://admin:a/b EXAMPLE@10.0.0.5/s' out.mp4", "ffmpeg -i 'rtsp://*** out.mp4"),
    ("ffmpeg -i 'rtsp://admin: EXAMPLE@10.0.0.5/s' out.mp4", "ffmpeg -i 'rtsp://*** out.mp4"),
    ("ffmpeg -i 'rtsp://admin:a://b EXAMPLE@10.0.0.5/s' out.mp4", "ffmpeg -i 'rtsp://*** out.mp4"),
    ("ffmpeg -i rtsp://admin:two\\ EXAMPLE@10.0.0.5/s out.mp4", "ffmpeg -i rtsp://*** out.mp4"),
    ("app --url='rtsp://admin:two EXAMPLE@h' -v", "app --url='rtsp://*** -v"),
    ("app --password='x://a:two EXAMPLE' -v", "app --password=*** -v"),
])
def test_a_quoted_secret_goes_whole_and_what_follows_stays(line, shown):
    assert mask.command(line) == shown


@pytest.mark.parametrize("line", [
    # "://" inside the password
    "ffmpeg -i rtsp://admin:EXAMPLE://x@10.0.0.5/ch1", ["curl", "https://bob:EXAMPLE://x@nas/x"],
    ["ffmpeg", "-i", "rtsp://admin:a://EXAMPLE://y@10.0.0.5/ch1"], "curl http://bob:12://EXAMPLE@nas/x",
    "curl rtsp://bob:12@EXAMPLE://y@nas/x",
    # on the web: "@" and "/" together, or digits and then "/"
    "curl http://bob:p@EXAMPLE/w@10.0.0.5/x", ["curl", "https://bob:a@b/EXAMPLE@nas/x"],
    "curl http://bob:12/EXAMPLE@10.0.0.5/x", ["curl", "http://bob:12/x@EXAMPLE/@scope@10.0.0.5"],
    # a space that no quote holds together
    "open rtsp://admin:two EXAMPLE@10.0.0.5/ch1 now", "open rtsp://admin:EXAMPLE two@10.0.0.5/ch1 now",
    "open rtsp://admin:two EXAMPLE@[fe80::1]/ch1", "see 'rtsp://cam rtsp://admin:two EXAMPLE@h' there",
    "curl https://bob:12 EXAMPLE@host", "curl --url=https://bob:two EXAMPLE@host",
    ["curl", "http://bob:12/EXAMPLE two@10.0.0.5/x"],
    # digits and then a space, in quotes
    'curl "https://bob:12 EXAMPLE@10.0.0.5/x" -v', "curl 'http://bob:12 EXAMPLE@h' -v",
], ids=lambda line: str(line)[:60])
def test_no_part_of_a_password_in_an_address_shows(line):
    shown = mask.command(line)
    assert "EXAMPLE" not in shown and "***" in shown, shown


@pytest.mark.parametrize("line", [          # an address with a port and a later "@" swallow no word that announces
    "run http://web:3000 sshpass bob@h -p EXAMPLE", "run http://web:3000 redis-cli -h bob@x AUTH EXAMPLE",
    "run http://web:3000 redis-cli AUTH bob@corp.com EXAMPLE", "run http://web:3000 password a@EXAMPLE",
])
def test_what_follows_an_address_is_still_read(line):
    assert "EXAMPLE" not in mask.command(line)


@pytest.mark.parametrize("line", [
    "curl 'rtsp://admin: @h'", ["sh", "-c", 'curl "http://u:\t@h" x'], "open rtsp://admin: @h", "a://b: @c",
])
def test_an_empty_password_of_spaces_does_not_break_the_log(line):
    assert "***" in mask.command(line)


@pytest.mark.parametrize("line,shown", [
    # an "@" in the path of a real host is no end of a login
    ("npm i https://u:EXAMPLE@r.example.com/@scope/pkg", "npm i https://***@r.example.com/@scope/pkg"),
    ("curl http://u:EXAMPLE@nas/@eaDir/x", "curl http://***@nas/@eaDir/x"),
    ("app http://localhost:8080,http://u:EXAMPLE@h/x", "app http://localhost:8080,http://***@h/x"),
])
def test_the_path_behind_a_login_stays(line, shown):
    assert mask.command(line) == shown


@pytest.mark.parametrize("line", [
    "curl http://10.0.0.5:3000/users/bob@example.com", "curl http://localhost:4873/@types/node",
    "curl http://web:3000/@scope/pkg", "open http://localhost:3000 and mail bob@example.com",
    "curl http://web:3000 && ssh bob@h", "docker login http://registry:5000 -u bob@corp.com",
    "see http://cam.local:554 then ask bob@example.com",
])
def test_an_address_with_a_port_is_not_taken_for_a_login(line):
    assert mask.command(line) == line


SECRETS = [
    # the name of another program among the arguments does not switch the first one's flags off
    ["curl", "https://x.example/api/login", "-u", "bob:EXAMPLE"], ["mysql", "-u", "curl", "-pEXAMPLE"],
    ["curl", "-o", "zip", "-u", "bob:EXAMPLE", "https://x"], ["redis-cli", "-h", "login", "AUTH", "EXAMPLE"],
    # called by its whole path, as the process list shows it
    ["/usr/bin/mysqldump", "-pEXAMPLE", "shop"], "/usr/bin/curl -u bob:EXAMPLE https://x",
    # several short flags in one word
    ["curl", "-sSLu", "bob:EXAMPLE", "https://x"], ["curl", "-subob:EXAMPLE", "https://x"],
    ["zip", "-rP", "EXAMPLE", "a.zip", "d"], ["unzip", "-oP", "EXAMPLE", "a.zip"], ["ldapsearch", "-xw", "EXAMPLE"],
    ["ldapsearch", "-xwEXAMPLE"], ["mysql", "-uroot", "-NBpEXAMPLE"], ["ssh-keygen", "-qN", "EXAMPLE"],
    # more programs of the same families
    ["mysqlcheck", "-pEXAMPLE"], ["mysqlimport", "-p", "EXAMPLE"], ["mongoexport", "-p", "EXAMPLE"],
    ["mariadb-check", "-pEXAMPLE"], ["mariadb-admin", "-pEXAMPLE"], ["rdesktop", "-u", "bob", "-p", "EXAMPLE", "h"],
    ["ipmitool", "user", "set", "password", "2", "EXAMPLE"], ["snmpwalk", "-v3", "-A", "EXAMPLE", "h"],
    ["xfreerdp3", "/gateway:g:h,u:bob,p:EXAMPLE"], ["gh", "secret", "set", "X", "--body", "EXAMPLE"],
    # typed keys and the clipboard
    ["tmux", "send", "-t", "x", "EXAMPLE", "Enter"], ["tmux", "set-buffer", "EXAMPLE"], ["wl-copy", "EXAMPLE"],
    # what is handed over on the input
    "(echo EXAMPLE; echo EXAMPLE) | passwd bob", "echo EXAMPLE | tee /dev/null | sudo -S true",
    "echo 'a|EXAMPLE' | sudo -S true", "echo 'a;EXAMPLE' | sudo -S true", "echo 'EXAMPLE<<' | sudo -S true",
    "app --password='x://y?EXAMPLE' -v", "echo\tEXAMPLE | sudo -S true",
    "echo EXAMPLE | cryptsetup open /dev/x y", "echo EXAMPLE | gpg --batch --passphrase-fd 0 -d x",
    "echo EXAMPLE | su bob -c id", "echo EXAMPLE | kinit bob", "echo EXAMPLE | openssl enc -pass stdin",
    "echo EXAMPLE | xclip -sel clip",
    "sudo -S true <<EOF\nEXAMPLE\nEOF", ["bash", "-c", "cd /x\nsudo tee /etc/x <<'EOF'\nEXAMPLE\nEOF\nls"],
    # names
    "API_KEY2=EXAMPLE", "DB_PASS1=EXAMPLE", ["nmcli", "con", "modify", "x", "wifi-sec.wep-key0", "EXAMPLE"],
    ["app", "--passcode", "EXAMPLE"], "curl -b PHPSESSID=EXAMPLE https://x",
    "Authorization: Negotiate EXAMPLE", "Authorization: Bot EXAMPLE", "Authorization: Key EXAMPLE",
    # a password with characters that end the name of a host
    "ffmpeg -i rtsp://admin:Adm@in#EXAMPLE@10.0.0.5:554/ch1", "ffmpeg -i rtsp://admin:12#EXAMPLE@10.0.0.5/ch1",
    "ffmpeg -i rtsp://admin:12/EXAMPLE@10.0.0.5/ch1", "ffmpeg -i rtsp://admin:12?EXAMPLE@10.0.0.5/ch1",
    "ffmpeg -i rtsp://admin:a@b?EXAMPLE@10.0.0.5/ch1", "curl http://admin:12#EXAMPLE@10.0.0.5/x",
    ["python3", "x.py", "rtsp://admin:two EXAMPLE@10.0.0.5/ch1"],
    ["python3", "x.py", "rtsp://admin:a/b EXAMPLE@10.0.0.5/ch1"],
    # a key behind its certificate, and tokens by their beginning
    "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n-----BEGIN EXAMPLE PRIVATE KEY-----\nEXAMPLE\n",
    "run 123456789:AAEXAMPLE-abc_defghi-jklmnopq_rstuv",                       # a bot token, as they look today
    "run ASIAEXAMPLEABCDEFGH1", f"run xapp-1-{LONG}", "run tskey-auth-EXAMPLEabcdefghijk",
    "run sk_test_EXAMPLEabcdefghij", "run GOCSPX-EXAMPLEabcdefghij", "run SG.EXAMPLEabcdefghijk.EXAMPLEabc",
]


@pytest.mark.parametrize("line", SECRETS, ids=lambda line: str(line)[:60])
def test_a_secret_never_comes_out(line):
    shown = mask.command(line)
    assert "EXAMPLE" not in shown and "***" in shown, shown


@pytest.mark.parametrize("argv", [
    ["sh", "-c", "echo start; ls /srv | grep x"], ["curl", "-sSL", "https://x/login"], ["zip", "-r", "a.zip", "d"],
    ["curl", "-XPUT", "http://localhost:9200/x"], ["curl", "-fsSLo", "/tmp/x", "https://h/f"], ["unzip", "-q", "a.zip"],
    ["chrome", "http://localhost:3000/@vite/client"], ["pip", "install", "git+https://github.com/o/r@v1#egg=r"],
    ["sh", "-c", "cat > /tmp/x <<EOF\nhello\nEOF"], ["tmux", "-L", "claude-rc", "new-session", "-d", "-s", "rc-x"],
    ["ssh-keygen", "-lf", "/etc/ssh/id.pub"], ["mongod", "--config", "/etc/mongod.conf"], ["mysqld", "--port=3306"],
    ["sh", "-c", "printf 'it is %s' done"], ["gh", "pr", "list"], ["ffmpeg", "-i", "rtsp://10.0.0.5:554/ch1"],
    ["sh", "-c", 'echo "http://localhost:8080 is up"; curl "http://h:80/a b" "https://h/a:b c"'],
], ids=lambda argv: " ".join(argv)[:60])
def test_everything_else_stays_readable(argv):
    assert mask.command(argv) == " ".join(argv)


def test_a_command_inside_json_is_masked_like_the_command_alone():
    rows = [{"name": "a", "command": "mysql -p'two EXAMPLE' shop", "binding": "<Super>e"},
            {"name": "b", "command": "curl -u me:EXAMPLE https://x"}]
    shown = mask.args("settings.set", {"id": "custom", "value": json.dumps(rows)})["value"]
    assert json.loads(shown) == [{"name": "a", "command": "mysql -p*** shop", "binding": "<Super>e"},
                                 {"name": "b", "command": "curl -u *** https://x"}]
    assert mask.args("x.y", {"a": '{"password": "EXAMPLE"}'}) == {"a": '{"password": "***"}'}
    assert mask.args("x.y", {"a": "[not json --token EXAMPLE"}) == {"a": "[not json --token ***"}


def test_a_token_at_the_place_where_a_text_is_cut_is_hidden_before():
    shown = mask.args("x.y", {"a": "x" * 185 + " ghp_EXAMPLEabcdefghijklmnopqrstuvwxyz"})["a"]
    assert shown == "x" * 185 + " ***"


def test_endless_nesting_is_hidden_and_does_not_break_the_log():
    deep: dict = {"a": "EXAMPLE"}
    for _ in range(100_000):
        deep = {"a": deep}
    assert "EXAMPLE" not in json.dumps(mask.args("x.y", deep))
    assert "EXAMPLE" not in json.dumps(mask.args("x.y", {"a": "[" * 100_000 + '"--token EXAMPLE"'}))


@pytest.mark.parametrize("piece", ["\\", "\\ ", '\\"', "\"'", "p='", 'p="a ', "p=\\", "<<", "<<a ", "<<a\n",
                                   "echo |sudo ", "echo \n<<a sudo", "://a:1/", "://a:b?c@", "curl -s", "-ssssu ",
                                   "[", '{"a":', "x'", "a://b:c d@", " a://b:", ".a"])
def test_hostile_long_input_stays_fast(piece):
    text = piece * (200_000 // len(piece))
    started = time.process_time()                     # not the clock on the wall: this PC may be busy with others
    for line in (text, [text], "https://" + text, "--password=" + text, "curl -s" + text, "password: '" + text):
        mask.command(line)
    mask.args("x.y", {"a": text})
    assert time.process_time() - started < 8          # a pattern that backtracks takes minutes here
