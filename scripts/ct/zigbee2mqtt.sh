#!/usr/bin/env bash
set -euo pipefail

app_id=zigbee2mqtt
app_name='Zigbee2MQTT'
app_cores=1
app_memory=1024
app_disk=10
app_port=8080
app_path=/
app_first_step='Wähle im Assistenten den Adaptertyp und den Ethernet-Koordinator mit tcp://IP:PORT. Trage den MQTT-Broker und seine Zugangsdaten ein.'
app_compose=$(cat <<'COMPOSE'
services:
  zigbee2mqtt:
    image: ghcr.io/koenkk/zigbee2mqtt:2.14.3
    restart: unless-stopped
    ports:
      - "8080:8080"
    volumes:
      - ./data:/app/data
COMPOSE
)

lib=$(mktemp /tmp/nodvard-lxc.XXXXXXXX)
trap 'rm -f -- "$lib"' EXIT
if [[ -n ${NS_LXC_LIB:-} ]]; then
  cp -- "$NS_LXC_LIB" "$lib" || exit 1
elif ! curl -q -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 10 --max-time 30 \
  -o "$lib" https://nodvard.com/scripts/lib/lxc.sh; then
  printf 'Fehler: Die LXC-Bibliothek konnte nicht geladen werden.\n' >&2
  exit 1
fi
if ! printf '%s  %s\n' '4e4bdaddb3db454cb4e2174ef61dbca13cdf2e4bba3f897ed79add6aecfad66d' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_install
