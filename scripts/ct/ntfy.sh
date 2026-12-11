#!/usr/bin/env bash
set -euo pipefail

app_id=ntfy
app_name='ntfy'
app_cores=1
app_memory=512
app_disk=8
app_port=80
app_path=/
app_check_path=/v1/health
app_first_step='Lege in /opt/ntfy mit docker compose exec ntfy ntfy user add --role=admin NAME ein Konto an. Melde dich an und abonniere ein Test-Topic.'
app_compose=$(cat <<'COMPOSE'
services:
  ntfy:
    image: binwiederhier/ntfy:v2.38.4@sha256:921f9adcb8687d2e72904519b572f7dafdcba51fc37984d0df5466c88ec15559
    restart: unless-stopped
    ports:
      - "80:80"
    command: ["serve"]
    volumes:
      - ./server.yml:/etc/ntfy/server.yml:ro
      - ./data:/var/cache/ntfy
COMPOSE
)
app_init=$(cat <<'SETUP'
cat > server.yml <<YAML
base-url: http://$1
cache-file: /var/cache/ntfy/cache.db
auth-file: /var/cache/ntfy/user.db
auth-default-access: deny-all
YAML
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
