#!/usr/bin/env bash
set -euo pipefail

app_id=influxdb
app_name='InfluxDB'
app_cores=2
app_memory=2048
app_disk=24
app_port=8086
app_path=/
app_check_path=/health
app_first_step='Lege im Webassistenten Benutzer, Organisation und Bucket an. Erzeuge anschließend ein API-Token für deine Datenquelle.'
app_compose=$(cat <<'COMPOSE'
services:
  influxdb:
    image: influxdb:2.9.1@sha256:05d6fb735bc22449c401094d42846123a24e3325d3a6e092242a45bfd68fff21
    restart: unless-stopped
    ports:
      - "8086:8086"
    volumes:
      - data:/var/lib/influxdb2
      - config:/etc/influxdb2
volumes:
  data:
  config:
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
