#!/usr/bin/env bash
set -euo pipefail

app_id=sftpgo
app_name='SFTPGo'
app_cores=1
app_memory=512
app_disk=12
app_port=8080
app_path=/web/admin
app_first_step='Öffne /web/admin und erstelle ein Administratorkonto. Lege anschließend einen SFTP-Benutzer an und verbinde ihn über Port 2022.'
app_compose=$(cat <<'COMPOSE'
services:
  sftpgo:
    image: drakkan/sftpgo:v2.8.0@sha256:0696fa76dce518256ab2defbe64be3a2cc8ec3c64e419069ba35a877cc3f236a
    restart: unless-stopped
    ports:
      - "8080:8080"
      - "2022:2022"
    volumes:
      - ./files:/srv/sftpgo
      - ./state:/var/lib/sftpgo
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0750 -o 1000 -g 1000 files/data files/backups state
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
