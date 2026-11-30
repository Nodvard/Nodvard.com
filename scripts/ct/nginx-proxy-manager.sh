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
    image: jc21/nginx-proxy-manager:2.17.1@sha256:04a9d0835560b9719ab577275f84fe1f713298a1c1e2bdefa034b87f10e062e1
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
