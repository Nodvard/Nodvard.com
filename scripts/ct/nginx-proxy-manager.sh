#!/usr/bin/env bash
set -euo pipefail

app_id=nginx-proxy-manager
app_name='Nginx Proxy Manager'
app_cores=1
app_memory=1024
app_disk=10
app_port=81
app_path=/
app_first_step='Öffne die Verwaltung auf Port 81 und richte das Admin-Konto ein. Proxy-Verbindungen laufen auf Port 80 und 443.'
app_compose=$(cat <<'COMPOSE'
services:
  nginx-proxy-manager:
    image: jc21/nginx-proxy-manager:2.17.1
    restart: unless-stopped
    ports:
      - "80:80"
      - "81:81"
      - "443:443"
    volumes:
      - ./data:/data
      - ./certificates:/etc/letsencrypt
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
