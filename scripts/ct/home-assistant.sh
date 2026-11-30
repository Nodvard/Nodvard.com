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
    image: ghcr.io/home-assistant/home-assistant:2026.11.3@sha256:24e541ddae5818bf8eb27898b9ba00d0c344a655aa5097e9e9bd4b19356be847
    restart: unless-stopped
    network_mode: host
    stop_grace_period: 60s
    volumes:
      - ./config:/config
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
if ! printf '%s  %s\n' '457b2c7c77342d847d7dcb4f47263dc4565895ca9c00e1bb6e6c6ec065110411' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_main
