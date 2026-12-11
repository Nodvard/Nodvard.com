#!/usr/bin/env bash
set -euo pipefail

app_id=privatebin
app_name='PrivateBin'
app_cores=1
app_memory=512
app_disk=8
app_port=8080
app_path=/
app_first_step='Richte einen HTTPS-Reverse-Proxy auf Port 8080 des LXC ein. Öffne PrivateBin über HTTPS und erstelle einen Testtext.'
app_compose=$(cat <<'COMPOSE'
services:
  privatebin:
    image: privatebin/nginx-fpm-alpine:2.1.1@sha256:432163f3560adcb2179a2d73a4f94c9665fa17d8e2f73ea98e895bd5a459c83d
    restart: unless-stopped
    ports:
      - "8080:8080"
    volumes:
      - ./data:/srv/data
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0700 -o 65534 -g 82 data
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
