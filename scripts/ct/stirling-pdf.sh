#!/usr/bin/env bash
set -euo pipefail

app_id=stirling-pdf
app_name='Stirling PDF'
app_cores=2
app_memory=3072
app_disk=16
app_port=8080
app_path=/
app_first_step='Melde dich als admin mit dem Startpasswort aus /opt/stirling-pdf/credentials.env an und ändere das Passwort.'
app_compose=$(cat <<'COMPOSE'
services:
  stirling-pdf:
    image: stirlingtools/stirling-pdf:3.5.0@sha256:f5a38801f2dd551c26d0089ee3ea48d86a565e3adb414cb31e974bc9562cb48a
    restart: unless-stopped
    ports:
      - "8080:8080"
    env_file:
      - credentials.env
    environment:
      SECURITY_ENABLELOGIN: "true"
      SECURITY_INITIALLOGIN_USERNAME: admin
    volumes:
      - ./config:/configs
      - ./storage:/storage
      - ./custom-files:/customFiles
      - ./pipeline:/pipeline
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0750 -o 1000 -g 1000 config storage custom-files pipeline
umask 077
printf 'SECURITY_INITIALLOGIN_PASSWORD=%s\n' "$(ns_secret)" > credentials.env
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
