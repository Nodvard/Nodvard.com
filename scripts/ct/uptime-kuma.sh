#!/usr/bin/env bash
set -euo pipefail

app_id=uptime-kuma
app_name='Uptime Kuma'
app_cores=1
app_memory=1024
app_disk=10
app_port=3001
app_path=/
app_first_step='Lege im Browser ein Admin-Konto an und füge deinen ersten Monitor hinzu.'
app_compose=$(cat <<'COMPOSE'
services:
  uptime-kuma:
    image: louislam/uptime-kuma:2.5.12@sha256:8e4b6bef96417ec98a35dc103c99cc64fc229a01e584e56d95d9004d2003c02a
    restart: unless-stopped
    ports:
      - "3001:3001"
    volumes:
      - ./data:/app/data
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
if ! printf '%s  %s\n' 'bf9e82e75a58cb620e3adbff2ed13e3099daa1cd3c9f2fc8293610cbc0c0708e' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_main
