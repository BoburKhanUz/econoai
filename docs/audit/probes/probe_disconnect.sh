#!/usr/bin/env bash
# Probe: does a client that leaves a non-streaming methodology request stop the Ollama generation?
# Real stack (overnight/integration), real Ollama model. Temporary user, deleted at the end.
set -u
cd "$(dirname "$0")/../../.."  # repository root
# Usage: [BASE=http://localhost:8000] bash docs/audit/probes/probe_disconnect.sh [seconds]
EMAIL="probe-$(date +%s)@example.invalid"
PW="probe-$(openssl rand -hex 12)"
JAR=$(mktemp)
log() { echo "[$(date -u +%H:%M:%S)] $*"; }
printf '%s\n' "$PW" | docker compose -p econoai exec -T api python -m app.cli create-user --email "$EMAIL" --name Probe --password-stdin >/dev/null
curl -s -c "$JAR" -H 'content-type: application/json' -d "{\"email\":\"$EMAIL\",\"password\":\"$PW\"}" \
  http://localhost:3000/api/auth/login -o /dev/null -w 'login %{http_code}\n'
START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
log "methodology request, client gives up after ${1:-45} s (base ${BASE:-http://localhost:3000})"
curl -s -b "$JAR" -H 'content-type: application/json' --max-time "${1:-45}" \
  -d '{"question":"Hududlarda investitsiyalar YHM o‘sishiga qanday ta’sir qiladi? Qaysi usul mos?"}' \
  ${BASE:-http://localhost:3000}/api/research/methodology -o /dev/null -w 'curl http=%{http_code}\n'
log "curl exit=$? (28 = our timeout)"
sleep 20
log "api log since $START:"
docker compose -p econoai logs --since "$START" api 2>&1 | grep -iE 'disconnect|methodology|cancel' | cut -c1-220
log "ollama log since $START:"
docker logs --since "$START" econoai-ollama 2>&1 | grep -E 'POST +"/api/chat"' | cut -c1-160
log "llama-server CPU now:"; ps -eo pcpu,comm | grep -E 'llama|ollama' | head -3
docker compose -p econoai exec -T api python -m app.cli delete-user --email "$EMAIL" >/dev/null && log "temporary user deleted"
rm -f "$JAR"
