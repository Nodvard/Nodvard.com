#!/usr/bin/env bash
set -euo pipefail

app_id=esphome
app_name='ESPHome'
app_cores=2
app_memory=2048
app_disk=16
app_port=6052
app_path=/
app_first_step='Melde dich als admin mit dem Passwort aus /opt/esphome/credentials.env an. Flashe ein neues Gerät am PC per USB und nutze danach seine IP-Adresse für Aktualisierungen.'
app_compose=$(cat <<'COMPOSE'
services:
  esphome:
    image: esphome/esphome:2026.11.2@sha256:2e8e5bb3a266ec0878bcfb84ee7fbb14f277017549b1908369675ee8965966c0
    restart: unless-stopped
    ports:
      - "6052:6052"
    env_file:
      - credentials.env
    environment:
      ESPHOME_USERNAME: admin
      ESPHOME_DASHBOARD_USE_PING: "true"
    volumes:
      - ./config:/config
COMPOSE
)
app_init=$(cat <<'SETUP'
umask 077
printf 'ESPHOME_PASSWORD=%s\n' "$(ns_secret)" > credentials.env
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
