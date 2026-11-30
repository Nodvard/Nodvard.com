#!/usr/bin/env bash
set -euo pipefail

app_id=mariadb
app_name='MariaDB'
app_cores=2
app_memory=2048
app_disk=16
app_port=3306
app_scheme=mysql
app_path=/nodvard
app_first_step='Verbinde dich mit der Datenbank nodvard als nodvard. Startpasswörter für nodvard und den lokalen root-Benutzer stehen im LXC unter /opt/mariadb/credentials.env.'
app_compose=$(cat <<'COMPOSE'
services:
  mariadb:
    image: mariadb:12.3.4@sha256:7a6c5d2070f93bb2b233ca818e46dc5ae2f25dd655f794e5216e36dba2d114a3
    restart: unless-stopped
    ports:
      - "3306:3306"
    env_file: credentials.env
    environment:
      MARIADB_DATABASE: nodvard
      MARIADB_USER: nodvard
      MARIADB_ROOT_HOST: localhost
    volumes:
      - data:/var/lib/mysql
    healthcheck:
      test: ["CMD", "healthcheck.sh", "--connect", "--innodb_initialized"]
      interval: 5s
      timeout: 3s
      retries: 15
      start_period: 30s
volumes:
  data:
COMPOSE
)
app_init=$(cat <<'SETUP'
umask 077
password=$(ns_secret)
root_password=$(ns_secret)
printf 'MARIADB_PASSWORD=%s\nMARIADB_ROOT_PASSWORD=%s\n' "$password" "$root_password" > credentials.env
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
