#!/usr/bin/env bash
set -euo pipefail

app_id=vaultwarden
app_name='Vaultwarden'
app_cores=1
app_memory=1024
app_disk=8
app_port=80
app_path=/
app_first_step='Richte HTTPS über einen Reverse Proxy auf Port 80 dieses LXC ein und setze DOMAIN in Compose auf die HTTPS-Adresse. Webtresor und Browser-Erweiterungen benötigen HTTPS.'
app_compose=$(cat <<'COMPOSE'
services:
  vaultwarden:
    image: vaultwarden/server:1.37.5
    restart: unless-stopped
    ports:
      - "80:80"
    volumes:
      - ./data:/data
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
