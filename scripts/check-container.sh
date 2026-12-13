#!/usr/bin/env bash
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
scratch=$(mktemp -d)
override="$scratch/compose.yml"
project="chat-smoke-${RANDOM}"
export JWT_SECRET_KEY
JWT_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')

cat > "$override" <<'YAML'
services:
  api:
    ports: !override
      - "127.0.0.1::8000"
    environment:
      OPENAI_API_KEY: ""
YAML
compose=(docker compose --project-name "$project" -f compose.yml -f "$override")
trap '"${compose[@]}" down --volumes >/dev/null 2>&1 || true; rm -rf -- "$scratch"' EXIT

docker build --secret id=build_ca,src=/etc/ssl/certs/ca-certificates.crt -t "$project-api" .
"${compose[@]}" up --no-build --detach --wait --wait-timeout 90
endpoint="http://$("${compose[@]}" port api 8000)"
python3 scripts/smoke_api.py "$endpoint" "$scratch/task.json"
"${compose[@]}" up --no-build --force-recreate --detach --wait --wait-timeout 90
endpoint="http://$("${compose[@]}" port api 8000)"
python3 scripts/smoke_api.py "$endpoint" "$scratch/task.json" --verify
