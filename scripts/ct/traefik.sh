#!/usr/bin/env bash
set -euo pipefail

app_id=traefik
app_name='Traefik'
app_cores=1
app_memory=1024
app_disk=8
app_port=8080
app_host=127.0.0.1
app_path=/dashboard/
app_first_step='Rufe das Dashboard im LXC auf 127.0.0.1:8080 auf. Lege eigene Router und TLS-Einstellungen in /opt/traefik/dynamic/ ab. Die öffentlichen Einstiegspunkte heißen web (80) und websecure (443).'
app_compose=$(cat <<'COMPOSE'
services:
  traefik:
    image: traefik:v3.8.0@sha256:cd3078e07dfe0c551b1df6fca2697c52f35da0a18c7bd81da4d3b1f012405098
    restart: unless-stopped
    network_mode: host
    command:
      - --api=true
      - --entrypoints.web.address=:80
      - --entrypoints.web.asdefault=true
      - --entrypoints.websecure.address=:443
      - --entrypoints.websecure.asdefault=true
      - --entrypoints.dashboard.address=127.0.0.1:8080
      - --providers.file.directory=/etc/traefik/dynamic
    volumes:
      - ./dynamic:/etc/traefik/dynamic:ro
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0755 dynamic
cat > dynamic/dashboard.yml <<'YAML'
http:
  routers:
    dashboard:
      entryPoints: [dashboard]
      rule: PathPrefix(`/api`) || PathPrefix(`/dashboard`)
      service: api@internal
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
if ! printf '%s  %s\n' 'bf9e82e75a58cb620e3adbff2ed13e3099daa1cd3c9f2fc8293610cbc0c0708e' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_main
