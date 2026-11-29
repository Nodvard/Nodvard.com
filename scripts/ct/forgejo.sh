#!/usr/bin/env bash
set -euo pipefail

app_id=forgejo
app_name='Forgejo'
app_cores=2
app_memory=2048
app_disk=20
app_port=3000
app_path=/
app_first_step='Wähle im Assistenten SQLite und lege unter Administratoreinstellungen ein Admin-Konto an. Git über SSH ist auf Port 2222 erreichbar.'
app_compose=$(cat <<'COMPOSE'
services:
  forgejo:
    image: codeberg.org/forgejo/forgejo:17.0.2
    restart: unless-stopped
    ports:
      - "3000:3000"
      - "2222:22"
    environment:
      FORGEJO__server__SSH_PORT: "2222"
    volumes:
      - ./data:/data
COMPOSE
)

lib=$(mktemp /tmp/nodvard-lxc.XXXXXXXX)
trap 'rm -f -- "$lib"' EXIT
curl -q -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 10 --max-time 30 \
  -o "$lib" https://nodvard.com/scripts/lib/lxc.sh || {
  printf 'Fehler: Die LXC-Bibliothek konnte nicht geladen werden.\n' >&2
  exit 1
}
if ! printf '%s  %s\n' '40cef5dead94384f93dcd0d54ec0436814b839b0b30d96a114172d93834870eb' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_install
