#!/usr/bin/env bash
set -euo pipefail

app_id=lychee
app_name='Lychee'
app_cores=2
app_memory=3072
app_disk=20
app_port=8000
app_path=/
app_check_path=/up
app_first_step='Öffne Lychee im Browser, richte das erste Administratorkonto ein und lade ein Testbild in ein neues Album hoch.'
app_compose=$(cat <<'COMPOSE'
services:
  lychee:
    image: lycheeorg/lychee:v7.13.1@sha256:836e3bb22f02295180b92d382191954845df9993bb73f81e71d394bf0dd0ece1
    restart: unless-stopped
    ports:
      - "8000:8000"
    env_file:
      - lychee.env
    environment:
      DB_CONNECTION: sqlite
      DB_DATABASE: /data/database.sqlite
      QUEUE_CONNECTION: sync
    volumes:
      - ./data:/data
      - ./uploads:/app/public/uploads
      - ./logs:/app/storage/logs
      - ./tmp:/app/storage/tmp
COMPOSE
)
app_init=$(cat <<'SETUP'
umask 077
install -d -m 0750 data
touch data/database.sqlite
app_key=$(openssl rand -base64 32)
printf 'APP_URL=http://%s:8000\nAPP_KEY=base64:%s\n' "$1" "$app_key" > lychee.env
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
