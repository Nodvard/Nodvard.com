#!/usr/bin/env bash
set -euo pipefail

app_id=postgres
app_name='PostgreSQL'
app_cores=2
app_memory=2048
app_disk=16
app_port=5432
app_scheme=postgresql
app_path=/nodvard
app_first_step='Verbinde dich mit der Datenbank nodvard als postgres. Das Startpasswort steht im LXC unter /opt/postgres/credentials.env. Lege für Anwendungen eigene Rollen mit passenden Rechten an.'
app_compose=$(cat <<'COMPOSE'
services:
  postgres:
    image: postgres:19.0@sha256:aaa10f7ba7328b4a221a6c3184d83eef885bd16bf1f6de864757863156b0a4d1
    restart: unless-stopped
    ports:
      - "5432:5432"
    env_file: credentials.env
    environment:
      POSTGRES_DB: nodvard
    volumes:
      - data:/var/lib/postgresql
    healthcheck:
      test: ["CMD", "pg_isready", "-h", "127.0.0.1", "-U", "postgres", "-d", "nodvard"]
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
printf 'POSTGRES_PASSWORD=%s\n' "$password" > credentials.env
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
