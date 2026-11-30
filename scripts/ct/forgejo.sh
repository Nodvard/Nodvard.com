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
    image: codeberg.org/forgejo/forgejo:17.0.2@sha256:879f4f10a98e3e167b32cde5f7ae3af0163d50bfacf567559a27a0e95a95670c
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
if [[ -n ${NS_LXC_LIB:-} ]]; then
  cp -- "$NS_LXC_LIB" "$lib" || exit 1
elif ! curl -q -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2 --connect-timeout 10 --max-time 30 \
  -o "$lib" https://nodvard.com/scripts/lib/lxc.sh; then
  printf 'Fehler: Die LXC-Bibliothek konnte nicht geladen werden.\n' >&2
  exit 1
fi
if ! printf '%s  %s\n' 'faa30335dc36d822d32b6a84a0b2a1f7bc01465e22d9761a60dae2b3706c65be' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_main
