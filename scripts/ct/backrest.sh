#!/usr/bin/env bash
set -euo pipefail

app_id=backrest
app_name='Backrest'
app_cores=2
app_memory=1024
app_disk=12
app_port=9898
app_path=/
app_first_step='Richte im Browser die Anmeldung ein. Lege zu sichernde Dateien unter /opt/backrest/source ab und erstelle einen Plan mit einem externen restic-Repository.'
app_compose=$(cat <<'COMPOSE'
services:
  backrest:
    image: garethgeorge/backrest:v1.14.1@sha256:b852979754281026230cc69fb11428e6d57c9a97784ab4a444ffc7934c53a215
    restart: unless-stopped
    ports:
      - "9898:9898"
    environment:
      BACKREST_DATA: /data
      BACKREST_CONFIG: /config/config.json
      XDG_CACHE_HOME: /cache
      BACKREST_PORT: "0.0.0.0:9898"
    volumes:
      - ./data:/data
      - ./config:/config
      - ./cache:/cache
      - ./source:/source:ro
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0750 source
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
