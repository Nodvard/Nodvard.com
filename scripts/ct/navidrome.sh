#!/usr/bin/env bash
set -euo pipefail

app_id=navidrome
app_name='Navidrome'
app_cores=1
app_memory=1024
app_disk=16
app_port=4533
app_path=/
app_first_step='Lege das Admin-Konto an und kopiere Musik nach /opt/navidrome/music. Der nächste Scan nimmt die Dateien in die Bibliothek auf.'
app_compose=$(cat <<'COMPOSE'
services:
  navidrome:
    image: deluan/navidrome:0.64.2
    restart: unless-stopped
    ports:
      - "4533:4533"
    volumes:
      - ./data:/data
      - ./music:/music:ro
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
