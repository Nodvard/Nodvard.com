#!/usr/bin/env bash
set -euo pipefail

app_id=homarr
app_name='Homarr'
app_cores=2
app_memory=2048
app_disk=12
app_port=7575
app_path=/
app_first_step='Lege im Einrichtungsassistenten ein Administratorkonto an und erstelle dein erstes Board.'
app_compose=$(cat <<'COMPOSE'
services:
  homarr:
    image: ghcr.io/homarr-labs/homarr:v2.16.0@sha256:8f697d0d94c04170708d2ea0aa42420ace43ad741639dcb325e232bc1c8bcabc
    restart: unless-stopped
    ports:
      - "7575:7575"
    env_file:
      - credentials.env
    volumes:
      - ./data:/appdata
COMPOSE
)
app_init=$(cat <<'SETUP'
umask 077
printf 'SECRET_ENCRYPTION_KEY=%s\n' "$(ns_secret)" > credentials.env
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
