#!/usr/bin/env bash
set -euo pipefail

app_id=duplicati
app_name='Duplicati'
app_cores=2
app_memory=1024
app_disk=12
app_port=8200
app_path=/
app_first_step='Lies das Startpasswort in /opt/duplicati/credentials.env. Lege zu sichernde Dateien unter /opt/duplicati/source ab und richte einen Auftrag mit einem externen Sicherungsziel ein.'
app_compose=$(cat <<'COMPOSE'
services:
  duplicati:
    image: duplicati/duplicati:2.4.1.2@sha256:c0bd06e8175b40ace43c3bfe1a4ba3e2f4e37127a27bd91a1b92846a35946937
    restart: unless-stopped
    ports:
      - "8200:8200"
    env_file:
      - credentials.env
    volumes:
      - ./data:/data
      - ./source:/source:ro
COMPOSE
)
app_init=$(cat <<'SETUP'
umask 077
install -d -m 0700 data
mkdir -p source
printf 'SETTINGS_ENCRYPTION_KEY=%s\nDUPLICATI__WEBSERVICE_PASSWORD=%s\n' "$(ns_secret)" "$(ns_secret)" > credentials.env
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
