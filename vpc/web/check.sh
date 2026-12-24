#!/usr/bin/env bash
# Checks one or more areas against the core: ./check.sh <area>...   (none: the core alone)
# Types of the core and of the areas that were named, then their tests. Ends with an error when either fails, or when an area has
# no test. Other areas are not looked at, and several of these may run at the same time: each writes a tsconfig of its own.
set -euo pipefail
cd "$(dirname "$0")"

paths=()
for area in "$@"; do
  if [[ ! $area =~ ^[a-z][a-z0-9_-]*$ || ! -f src/areas/$area/index.tsx ]]; then
    echo "there is no src/areas/$area/index.tsx" >&2
    exit 2
  fi
  paths+=("src/areas/$area")
done

config=$(mktemp ./.tsconfig.check.XXXXXX.json)
trap 'rm -f "$config"' EXIT
{
  printf '{ "extends": "./tsconfig.json", "exclude": ["src/core/loadAreas.ts"], "include": ["src/core"'
  for path in "${paths[@]}"; do printf ', "%s"' "$path"; done
  printf '] }\n'
} >"$config"

npx tsc --noEmit -p "$config"
if ((${#paths[@]})); then
  # With a slash at the end, "files" does not also run "files-more".
  npx vitest run --maxWorkers=2 "${paths[@]/%//}"
else
  npx vitest run --maxWorkers=2 src/core/
fi
