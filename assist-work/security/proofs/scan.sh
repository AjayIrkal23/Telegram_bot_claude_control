#!/bin/bash
cd ~/.cache/assist-work/security/tree || exit 1
scan() { local name=$1; shift
  timeout 280 semgrep scan --metrics=off --disable-version-check -j 2 --max-memory 700 --config p/owasp-top-ten --config p/secrets --json -o ../semgrep-$name.json "$@" >/dev/null 2>../semgrep-$name.err; echo "$name exit $?"; }
rm -f ../semgrep-*
scan go front vpc/door
scan root vpc/root
