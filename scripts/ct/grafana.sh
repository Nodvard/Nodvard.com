#!/usr/bin/env bash
set -euo pipefail

app_id=grafana
app_name='Grafana'
app_cores=1
app_memory=1024
app_disk=12
app_port=3000
app_path=/
app_first_step='Melde dich als admin mit GF_ADMIN_PASSWORD aus /opt/grafana/.env an und füge Prometheus oder eine andere Datenquelle hinzu.'
app_compose=$(cat <<'COMPOSE'
services:
  grafana:
    image: grafana/grafana:13.3.2
    restart: unless-stopped
    ports:
      - "3000:3000"
    environment:
      GF_SECURITY_ADMIN_PASSWORD: "${GF_ADMIN_PASSWORD:?}"
      GF_USERS_ALLOW_SIGN_UP: "false"
    volumes:
      - data:/var/lib/grafana
volumes:
  data:
COMPOSE
)
app_init=$(cat <<'SETUP'
umask 077
printf 'GF_ADMIN_PASSWORD=%s\n' "$(ns_secret)" > .env
SETUP
)

lib=$(mktemp /tmp/nodvard-lxc.XXXXXXXX)
trap 'rm -f -- "$lib"' EXIT
if [[ -n ${NS_LXC_LIB:-} ]]; then
  cp -- "$NS_LXC_LIB" "$lib" || exit 1
elif ! curl -q -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 10 --max-time 30 \
  -o "$lib" https://nodvard.com/scripts/lib/lxc.sh; then
  printf 'Fehler: Die LXC-Bibliothek konnte nicht geladen werden.\n' >&2
  exit 1
fi
if ! printf '%s  %s\n' '4e4bdaddb3db454cb4e2174ef61dbca13cdf2e4bba3f897ed79add6aecfad66d' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_install
