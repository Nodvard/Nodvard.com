#!/usr/bin/env bash
set -euo pipefail

app_id=homepage
app_name='Homepage'
app_cores=1
app_memory=512
app_disk=8
app_port=3000
app_path=/
app_first_step='Bearbeite unter /opt/homepage/config die Datei services.yaml. Ergänze bei DNS-Namen oder geänderter DHCP-Adresse die erlaubten Hosts in /opt/homepage/.env und starte Compose neu.'
app_compose=$(cat <<'COMPOSE'
services:
  homepage:
    image: ghcr.io/gethomepage/homepage:v2.8.0@sha256:019d8f063a7299e7c1c51ee4a70b692291809af3244894fbec2c2ac7d1f71b18
    restart: unless-stopped
    ports:
      - "3000:3000"
    environment:
      HOMEPAGE_ALLOWED_HOSTS: "${HOMEPAGE_ALLOWED_HOSTS:?}"
    volumes:
      - ./config:/app/config
COMPOSE
)
app_init=$(cat <<'SETUP'
printf 'HOMEPAGE_ALLOWED_HOSTS=%s:3000,%s:3000\n' "$1" "$2" > .env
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
if ! printf '%s  %s\n' 'd5d8566e4789f10045bdc2a3cb2fbae9e6a70ac74572ed4ab81db01bbad95e34' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_main
