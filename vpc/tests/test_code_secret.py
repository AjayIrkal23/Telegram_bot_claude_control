"""Of which further files no draft is kept (contracts 23.1): env files that carry a project's name, and settings that stand in one
line. The other cases are in test_code_text.py."""
import time

import pytest

from vpc.agent.code.secret import is_secret


@pytest.mark.parametrize("path, text, secret", [
    ("/p/server.env", "", True), ("/p/coolify-all.env", "A=1", True), ("/p/APP.ENV", "", True), ("/p/.envrc", "", True),
    ("/p/example.env", "A=1", False), ("/p/app.sample.env", "", False), ("/p/env.ts", "", False), ("/p/environment.yml", "a: 1", False),
    ("/p/config.json", '{"name":"x","dbPassword":"hunter22"}', True), ("/p/a.yaml", "db: {user: a, password: hunter22}", True),
    ("/p/config.json", '{"dbPassword":"$DB_PASSWORD","keyboard":"abcdef123"}', False),
    ("/p/package.json", '{"scripts":{"test":"vitest run"},"dependencies":{"react":"^19.0.0"}}', False),
    # a copy of an env file or of settings, made before something was changed
    ("/p/server.env.bak", "", True), ("/p/worker.env.bak-20261015-020416", "", True), ("/p/.env-prod", "", True), ("/p/.env~", "", True),
    ("/p/env.local", "", True), ("/p/env", "", True), ("/p/env.example", "", False), ("/p/vite-env.d.ts", "", False), ("/p/env.d.ts", "", False),
    ("/p/app.yaml.bak", "password: hunter22\n", True), ("/p/app.json~", '{"password": "hunter22"}', True), ("/p/a.jsonc", '{"password": "hunter22"}', True),
])
def test_an_env_file_and_one_long_line(path, text, secret):
    assert is_secret(path, text) is secret


@pytest.mark.parametrize("text, secret", [
    ('password: "my dog ate it"', True), ("password: 'my dog ate it'", True), ("password: my dog ate it", True), ("password: ab,cdefgh", True),
    ("password: it's hunter", True), (r'"password": "a\"bcdefgh"', True), ("\ufeffpassword: hunter22", True), ("password: |\n  hunter22", True),
    ("url: postgres://app:hunter22@db/app", True), ("url: https://app.example.org:8443/a@b", False), ("url: postgres://app:$DB_PASSWORD@db/app", False),
    ('password: "x1 y"', False), ("password: x1    # short, for the tests only", False), ("password:   # comes from the vault", False),
    ("{password: x1, user: somebody else}", False), ("auth: {user: somebody}", False), ("auth: {user: a, pass: hunter22}", True),
    ("keys: [a, b, c, d]", False), ("passwords: [hunter22, x]", True), ("password: ${DB PASSWORD}", False), ("password: ''", False),
    ('password: "/run/secrets/db password"', False), ("title: the password: hunter22", False), ('"primaryKey": false,', False),
])
def test_a_value_counts_as_long_as_it_is(text, secret):
    """Six characters or more, whatever they are: a blank, a comma or a quote does not end it."""
    assert is_secret("/p/a.yaml", f"a: 1\n{text}\nb: 2\n" if text[0] != "\ufeff" else text) is secret


def test_a_link_may_be_called_anything(tmp_path):
    (tmp_path / "app.yaml").write_text("password: hunter22\n")
    (tmp_path / "settings").symlink_to("app.yaml")
    assert is_secret(str(tmp_path / "settings"), "password: hunter22\n") is True


@pytest.mark.parametrize("piece, times", [("{ ", 500_000), (", ", 500_000), (" ", 1_000_000), ("{a", 500_000), ("\n", 1_000_000), (",pin:", 200_000),
                                          (",a:", 300_000), ('{pin:"', 150_000), ("://a:", 200_000), ("a", 1_000_000), ('\\"', 500_000), ("[", 1_000_000)])
def test_a_file_made_to_be_slow_is_looked_through_in_its_length(piece, times):
    for begin in ("", ",", "://", 'a: "'):
        began = time.monotonic()
        assert is_secret("/p/a.json", begin + piece * times) is False
        assert time.monotonic() - began < 6         # 1 s at most on a quiet PC; one that goes over it again and again takes minutes
