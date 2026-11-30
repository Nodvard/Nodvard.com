#!/usr/bin/env bash
set -euo pipefail

app_id=mosquitto
app_name='Eclipse Mosquitto'
app_cores=1
app_memory=512
app_disk=8
app_port=1883
app_scheme=mqtt
app_check_scheme=http
app_check_port=9883
app_path=''
app_first_step='Verbinde deinen MQTT-Client als nodvard. Das Startpasswort steht im LXC unter /opt/mosquitto/.mqtt-password. Die HTTP-Diagnose ist im LXC auf 127.0.0.1:9883 erreichbar.'
app_compose=$(cat <<'COMPOSE'
services:
  mosquitto:
    image: eclipse-mosquitto:2.1.4-alpine@sha256:fa12172a051310efe5bcb7a6a11b77bd5faacb82cbacd7742aa758bf024fd8e4
    restart: unless-stopped
    network_mode: host
    volumes:
      - ./config:/mosquitto/config
      - data:/mosquitto/data
volumes:
  data:
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0755 config
cat > config/mosquitto.conf <<'CONF'
listener 1883
allow_anonymous false
password_file /mosquitto/config/passwd
persistence true
persistence_location /mosquitto/data/
log_dest stdout

listener 9883 127.0.0.1
protocol http_api
http_dir /usr/share/mosquitto/dashboard
CONF
password=$(ns_secret)
(umask 077; printf '%s\n' "$password" > .mqtt-password)
docker compose run --rm -T --no-deps --entrypoint mosquitto_passwd \
  mosquitto -c -b /mosquitto/config/passwd nodvard "$password"
chown 1883:1883 config/passwd
chmod 0600 config/passwd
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
if ! printf '%s  %s\n' 'faa30335dc36d822d32b6a84a0b2a1f7bc01465e22d9761a60dae2b3706c65be' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_main
