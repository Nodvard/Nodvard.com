#!/usr/bin/env bash
set -euo pipefail

app_id=actualbudget
app_name='Actual Budget'
app_cores=1
app_memory=1024
app_disk=8
app_port=5006
app_path=/
app_first_step='Richte für Port 5006 einen HTTPS-Reverse-Proxy ein. Setze dort im Browser das Serverpasswort und erstelle eine Budgetdatei.'
app_compose=$(cat <<'COMPOSE'
services:
  actualbudget:
    image: actualbudget/actual-server:26.12.0@sha256:8d54b6672b0f006b24280899baa16feb84f68b4e79b14040aaaed4227ebe3316
    restart: unless-stopped
    ports:
      - "5006:5006"
    volumes:
      - ./data:/data
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0750 -o 1001 -g 1001 data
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
