#!/usr/bin/env bash
set -euo pipefail

app_id=syncthing
app_name='Syncthing'
app_cores=1
app_memory=1024
app_disk=16
app_port=8384
app_path=/
app_first_step='Setze in den GUI-Einstellungen Benutzername und Passwort. Füge danach ein Gerät und einen Ordner hinzu.'
app_compose=$(cat <<'COMPOSE'
services:
  syncthing:
    image: syncthing/syncthing:2.1.7
    restart: unless-stopped
    network_mode: host
    volumes:
      - ./data:/var/syncthing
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
if ! printf '%s  %s\n' '5c929c8756c87c2dd45019e2b475bf61c07cc87c5f0514c5acdc7a18f4e88974' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_install
