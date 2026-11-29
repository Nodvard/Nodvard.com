#!/usr/bin/env bash
set -euo pipefail

if [[ ${NS_MINECRAFT_EULA:-} != true ]]; then
  printf 'Fehler: Lies https://www.minecraft.net/eula und starte nur bei Zustimmung mit NS_MINECRAFT_EULA=true.\n' >&2
  exit 1
fi

app_id=minecraft
app_name='Minecraft Java Edition'
app_cores=4
app_memory=6144
app_disk=24
app_port=25565
app_scheme=minecraft
app_path=''
app_first_step='Füge die IP des LXC mit Port 25565 in Minecraft Java Edition als Mehrspielerserver hinzu. Die Welt bleibt im Docker-Volume world erhalten.'
app_compose=$(cat <<'COMPOSE'
services:
  minecraft:
    image: itzg/minecraft-server:2026.11.1-java25
    restart: unless-stopped
    ports:
      - "25565:25565"
    environment:
      EULA: "true"
      TYPE: VANILLA
      VERSION: "26.3"
      MEMORY: "2G"
      ENABLE_RCON: "false"
    volumes:
      - world:/data
    stop_grace_period: 1m
volumes:
  world:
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
