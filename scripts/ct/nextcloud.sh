#!/usr/bin/env bash
set -euo pipefail

app_id=nextcloud
app_name='Nextcloud'
app_cores=2
app_memory=3072
app_disk=32
app_port=80
app_path=/
app_check_path=/status.php
app_first_step='Melde dich als admin an. Das Admin-Passwort steht im LXC unter /opt/nextcloud/.env bei ADMIN_PASSWORD.'
app_compose=$(cat <<'COMPOSE'
services:
  nextcloud:
    image: nextcloud:35.0.3-apache@sha256:f22d1dd63844bd15bbf6c2019149653c3d1c775ba48b173b56c3c6ad5f386196
    restart: unless-stopped
    ports:
      - "80:80"
    environment:
      MYSQL_HOST: db
      MYSQL_DATABASE: nextcloud
      MYSQL_USER: nextcloud
      MYSQL_PASSWORD: "${DB_PASSWORD:?}"
      NEXTCLOUD_ADMIN_USER: admin
      NEXTCLOUD_ADMIN_PASSWORD: "${ADMIN_PASSWORD:?}"
      NEXTCLOUD_TRUSTED_DOMAINS: "${TRUSTED_DOMAINS:?}"
    depends_on:
      db:
        condition: service_healthy
    volumes:
      - html:/var/www/html
  db:
    image: mariadb:11.8.10@sha256:73c35e8483b56390cc98f8d6d9840244bd03c929aea7109490641b9389a18088
    restart: unless-stopped
    command: ["--transaction-isolation=READ-COMMITTED", "--binlog-format=ROW"]
    environment:
      MARIADB_DATABASE: nextcloud
      MARIADB_USER: nextcloud
      MARIADB_PASSWORD: "${DB_PASSWORD:?}"
      MARIADB_RANDOM_ROOT_PASSWORD: "1"
    healthcheck:
      test: ["CMD", "healthcheck.sh", "--connect", "--innodb_initialized"]
      interval: 5s
      timeout: 3s
      retries: 24
    volumes:
      - database:/var/lib/mysql
volumes:
  html:
  database:
COMPOSE
)
app_init=$(cat <<'SETUP'
umask 077
printf "DB_PASSWORD=%s\nADMIN_PASSWORD=%s\nTRUSTED_DOMAINS='%s %s'\n" \
  "$(ns_secret)" "$(ns_secret)" "$1" "$2" > .env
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
if ! printf '%s  %s\n' '457b2c7c77342d847d7dcb4f47263dc4565895ca9c00e1bb6e6c6ec065110411' "$lib" | sha256sum --check --status; then
  printf 'Fehler: Die SHA-256-Prüfsumme der LXC-Bibliothek stimmt nicht.\n' >&2
  exit 1
fi

# shellcheck source=../lib/lxc.sh
source "$lib"
rm -f -- "$lib"
trap - EXIT
ns_main
