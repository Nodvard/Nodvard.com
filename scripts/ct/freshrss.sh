#!/usr/bin/env bash
set -euo pipefail

app_id=freshrss
app_name='FreshRSS'
app_cores=1
app_memory=512
app_disk=8
app_port=80
app_path=/
app_first_step='Wähle im Einrichtungsassistenten SQLite und lege ein Konto an. Füge einen Feed hinzu oder importiere deine Abonnements als OPML.'
app_compose=$(cat <<'COMPOSE'
services:
  freshrss:
    image: ghcr.io/freshrss/freshrss:1.31.0@sha256:31b0acfcb8e11600aa6ce697ff8d9d7ea620c85d766e5e764f487b433d20d066
    restart: unless-stopped
    ports:
      - "80:80"
    environment:
      CRON_MIN: "*/20"
    volumes:
      - ./data:/var/www/FreshRSS/data
      - ./extensions:/var/www/FreshRSS/extensions
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0750 -o 33 -g 33 data extensions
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
