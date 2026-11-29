#!/usr/bin/env bash
set -euo pipefail

app_id=jellyfin
app_name='Jellyfin'
app_cores=2
app_memory=4096
app_disk=32
app_port=8096
app_path=/
app_first_step='Lege im Assistenten ein Admin-Konto an und füge /media als Medienbibliothek hinzu. Die Mediendateien liegen im LXC unter /opt/jellyfin/media.'
app_compose=$(cat <<'COMPOSE'
services:
  jellyfin:
    image: ghcr.io/jellyfin/jellyfin:12.4
    restart: unless-stopped
    ports:
      - "8096:8096"
    volumes:
      - ./config:/config
      - ./cache:/cache
      - ./media:/media:ro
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
