#!/usr/bin/env bash
set -euo pipefail

app_id=qbittorrent
app_name='qBittorrent'
app_cores=1
app_memory=1024
app_disk=32
app_port=${NS_QBITTORRENT_WEBUI_PORT:-8080}
if [[ ! $app_port =~ ^[1-9][0-9]{0,4}$ ]] || (( app_port > 65535 || app_port == 6881 )); then
  printf 'Fehler: NS_QBITTORRENT_WEBUI_PORT muss zwischen 1 und 65535 liegen. Port 6881 ist für BitTorrent reserviert.\n' >&2
  exit 1
fi
app_first_step='Melde dich als admin mit dem temporären Passwort aus docker compose logs qbittorrent an und setze ein eigenes Passwort. Downloads liegen im LXC unter /opt/qbittorrent/downloads.'
app_compose=$(cat <<COMPOSE
services:
  qbittorrent:
    image: ghcr.io/linuxserver/qbittorrent:5.3.1@sha256:1fa2f9692501f27ce51c4fffd771d63ec38f1163cb648941c324344b7c5a3915
    restart: unless-stopped
    ports:
      - "$app_port:$app_port"
      - "6881:6881/tcp"
      - "6881:6881/udp"
    environment:
      PUID: "1000"
      PGID: "1000"
      WEBUI_PORT: "$app_port"
      TORRENTING_PORT: "6881"
    volumes:
      - ./config:/config
      - ./downloads:/downloads
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0750 -o 1000 -g 1000 config downloads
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
if ! printf '%s  %s\n' 'bf9e82e75a58cb620e3adbff2ed13e3099daa1cd3c9f2fc8293610cbc0c0708e' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_main
