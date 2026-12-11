#!/usr/bin/env bash
set -euo pipefail

app_id=pairdrop
app_name='PairDrop'
app_cores=1
app_memory=512
app_disk=8
app_port=3000
app_path=/
app_first_step='Richte einen HTTPS-Reverse-Proxy mit WebSocket-Weiterleitung und X-Forwarded-For ein. Öffne PairDrop auf zwei Geräten im selben Netz und sende eine Testdatei.'
app_compose=$(cat <<'COMPOSE'
services:
  pairdrop:
    image: ghcr.io/schlagmichdoch/pairdrop:v1.11.3@sha256:14f2f9da12c7c26708b0077ca1c425a2bef799c333408baf0540ca4d7a9f0205
    restart: unless-stopped
    ports:
      - "3000:3000"
    env_file:
      - pairdrop.env
COMPOSE
)
app_init=$(cat <<'SETUP'
printf 'PORT=3000\n' > pairdrop.env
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
