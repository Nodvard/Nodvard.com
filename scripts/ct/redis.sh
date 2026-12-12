#!/usr/bin/env bash
set -euo pipefail

app_id=redis
app_name='Redis'
app_cores=1
app_memory=1024
app_disk=8
app_port=6379
app_scheme=redis
app_path=''
app_first_step='Lies das Passwort in /opt/redis/credentials.env und verbinde deinen Redis-Client im internen Netz mit Port 6379.'
app_compose=$(cat <<'COMPOSE'
services:
  redis:
    image: redis:8.12.2-alpine@sha256:1393c3a0ca1888254b6129002eec13320610ba7ca96932c8681d2ecf0cfd4740
    restart: unless-stopped
    ports:
      - "6379:6379"
    command: ["redis-server", "/usr/local/etc/redis/redis.conf"]
    volumes:
      - ./redis.conf:/usr/local/etc/redis/redis.conf:ro
      - ./users.acl:/usr/local/etc/redis/users.acl:ro
      - ./data:/data
COMPOSE
)
app_init=$(cat <<'SETUP'
umask 077
password=$(ns_secret)
hash=$(printf '%s' "$password" | sha256sum)
printf 'REDIS_PASSWORD=%s\n' "$password" > credentials.env
printf 'user default reset on #%s ~* &* +@all\n' "${hash%% *}" > users.acl
cat > redis.conf <<'REDIS'
dir /data
appendonly yes
maxmemory 256mb
aclfile /usr/local/etc/redis/users.acl
REDIS
chmod 0644 redis.conf users.acl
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
