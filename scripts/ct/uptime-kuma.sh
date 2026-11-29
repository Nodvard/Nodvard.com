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
    image: louislam/uptime-kuma:2.5.12
    restart: unless-stopped
    ports:
      - "3001:3001"
    volumes:
      - ./data:/app/data
COMPOSE
)

lib=$(mktemp /tmp/nodvard-lxc.XXXXXXXX)
trap 'rm -f -- "$lib"' EXIT
curl -q -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 10 --max-time 30 \
  -o "$lib" https://nodvard.com/scripts/lib/lxc.sh || {
  printf 'Fehler: Die LXC-Bibliothek konnte nicht geladen werden.\n' >&2
  exit 1
}
if ! printf '%s  %s\n' '40cef5dead94384f93dcd0d54ec0436814b839b0b30d96a114172d93834870eb' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_install
