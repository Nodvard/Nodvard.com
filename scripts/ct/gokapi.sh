#!/usr/bin/env bash
set -euo pipefail

app_id=gokapi
app_name='Gokapi'
app_cores=1
app_memory=512
app_disk=12
app_port=53842
app_path=/setup
app_check_path=/
app_first_step='Öffne /setup, lege das Administratorkonto an und prüfe die öffentliche URL. Lade danach eine Testdatei hoch und öffne ihren Downloadlink.'
app_compose=$(cat <<'COMPOSE'
services:
  gokapi:
    image: f0rc3/gokapi:v2.2.4@sha256:43cd93b9e1f02d760923f67f6e74e1c4d4a9cccb9b08fa42ad60770333f231eb
    restart: unless-stopped
    ports:
      - "53842:53842"
    volumes:
      - ./data:/app/data
      - ./config:/app/config
COMPOSE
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
