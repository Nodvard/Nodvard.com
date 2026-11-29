#!/usr/bin/env bash
set -euo pipefail

app_id=home-assistant
app_name='Home Assistant'
app_cores=2
app_memory=3072
app_disk=24
app_port=8123
app_path=/
app_first_step='Lege im Browser das Besitzerkonto an und richte deine erste Integration ein.'
app_compose=$(cat <<'COMPOSE'
services:
  home-assistant:
    image: ghcr.io/home-assistant/home-assistant:2026.11.3
    restart: unless-stopped
    network_mode: host
    stop_grace_period: 60s
    volumes:
      - ./config:/config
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
