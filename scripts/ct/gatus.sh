#!/usr/bin/env bash
set -euo pipefail

app_id=gatus
app_name='Gatus'
app_cores=1
app_memory=512
app_disk=8
app_port=8080
app_path=/
app_first_step='Trage deine Dienste in /opt/gatus/config.yaml ein und starte Gatus aus /opt/gatus mit docker compose restart neu.'
app_compose=$(cat <<'COMPOSE'
services:
  gatus:
    image: ghcr.io/twin/gatus:v5.38.0@sha256:085ed63da963728965d00a3c78aa6167e3bf135218485b893201758e079e8415
    restart: unless-stopped
    ports:
      - "8080:8080"
    volumes:
      - ./config.yaml:/config/config.yaml:ro
      - ./data:/data
COMPOSE
)
app_init=$(cat <<'SETUP'
cat > config.yaml <<'YAML'
storage:
  type: sqlite
  path: /data/gatus.db
endpoints:
  - name: Gatus
    url: http://127.0.0.1:8080/health
    interval: 60s
    conditions:
      - "[STATUS] == 200"
YAML
SETUP
)

lib=$(mktemp /tmp/nodvard-lxc.XXXXXXXX)
trap 'rm -f -- "$lib"' EXIT
if [[ -n ${NS_LXC_LIB:-} ]]; then
  cp -- "$NS_LXC_LIB" "$lib" || exit 1
elif ! curl -q -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2 --connect-timeout 10 --max-time 30 \
  -o "$lib" https://nodvard.com/scripts/lib/lxc.sh; then
  printf 'Fehler: Die LXC-Bibliothek konnte nicht geladen werden.\n' >&2
  exit 1
fi
if ! printf '%s  %s\n' 'd5d8566e4789f10045bdc2a3cb2fbae9e6a70ac74572ed4ab81db01bbad95e34' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_main
