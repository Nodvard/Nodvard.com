#!/usr/bin/env bash
set -euo pipefail

app_id=caddy
app_name='Caddy'
app_cores=1
app_memory=512
app_disk=8
app_port=80
app_path=/
app_check_scheme=tcp
app_first_step='Trage deine Domains und Ziele in /opt/caddy/config/Caddyfile ein. Lade die Datei aus /opt/caddy mit docker compose exec caddy caddy reload --config /etc/caddy/Caddyfile neu.'
app_compose=$(cat <<'COMPOSE'
services:
  caddy:
    image: caddy:2.11.9@sha256:05d7be1eb161002c57802c6e55758fb833decec4de0ad085a91306d42c7dba41
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
      - "443:443/udp"
    volumes:
      - ./config:/etc/caddy:ro
      - ./data:/data
      - ./runtime:/config
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0755 config
cat > config/Caddyfile <<'CADDYFILE'
:80 {
    respond "Caddy ist bereit."
}
CADDYFILE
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
