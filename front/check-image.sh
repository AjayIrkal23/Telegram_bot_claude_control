#!/usr/bin/env bash
# Builds the image, starts it with a throwaway certificate and asks /healthz as Coolify will: with wget inside the container.
# Prints "ok". Its container and its image are removed again, also after an error; no port is opened on this machine.
set -euo pipefail
cd "$(dirname "$0")"

name="vpc-front-check-$$"
work=$(mktemp -d)
clean() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker rmi "$name" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap clean EXIT
trap 'exit 1' HUP INT TERM # caught, so that bash waits for the docker command that runs: else its image comes after the cleaning

docker build --quiet --tag "$name" . >/dev/null
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 1 -subj /CN=vpc-link \
  -keyout "$work/key.pem" -out "$work/cert.pem" 2>/dev/null
key_hash=$(openssl rand -hex 32 | tr -d '\n' | sha256sum | cut -d ' ' -f 1)

docker run --detach --name "$name" --network none --memory 256m --cpus 1 \
  --env "PC_KEYS=pc.docketrun.in=$key_hash" \
  --env "LINK_CERT=$(base64 -w 0 "$work/cert.pem")" \
  --env "LINK_KEY=$(base64 -w 0 "$work/key.pem")" \
  "$name" >/dev/null

answer=
for _ in $(seq 40); do
  answer=$(docker exec "$name" wget -q -O - http://localhost:8080/healthz 2>/dev/null) && break
  sleep 0.25
done
user=$(docker exec "$name" id -u 2>/dev/null) || true # it may have ended
if [ "$answer" != ok ] || [ "$user" != 10001 ]; then
  echo "the container answered '$answer' as user $user; its log:" >&2
  docker logs "$name" >&2
  exit 1
fi

# A new version replaces it with SIGTERM: it has to go at once and without an error.
docker stop -t 5 "$name" >/dev/null
code=$(docker inspect --format '{{.State.ExitCode}}' "$name")
if [ "$code" != 0 ]; then
  echo "the container ended with $code after SIGTERM; its log:" >&2
  docker logs "$name" >&2
  exit 1
fi
echo ok
