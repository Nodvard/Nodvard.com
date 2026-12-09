#!/usr/bin/env bash
set -euo pipefail

app_id=vaultwarden
app_name='Vaultwarden'
app_cores=1
app_memory=1024
app_disk=8
app_port=80
app_path=/
app_first_step='Richte HTTPS über einen Reverse Proxy auf Port 80 dieses LXC ein und trage die HTTPS-Adresse als DOMAIN in /opt/vaultwarden/.env ein und starte mit docker compose up -d neu. Webtresor und Browser-Erweiterungen benötigen HTTPS.'
app_compose=$(cat <<'COMPOSE'
services:
  vaultwarden:
    image: vaultwarden/server:1.37.5@sha256:4fe17f415f90087377d37c755e0ea3cf189dcc6794e49cdd2a9adbb4937d9e1f
    restart: unless-stopped
    ports:
      - "80:80"
    environment:
      DOMAIN: "${DOMAIN:?}"
    volumes:
      - ./data:/data
COMPOSE
)
app_init=$(cat <<'SETUP'
printf 'DOMAIN=http://%s\n' "$1" > .env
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
