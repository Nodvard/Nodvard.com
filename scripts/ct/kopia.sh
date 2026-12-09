#!/usr/bin/env bash
set -euo pipefail

app_id=kopia
app_name='Kopia Repository Server'
app_cores=2
app_memory=2048
app_disk=32
app_port=51515
app_scheme=https
app_first_step='Melde dich in der Weboberfläche als nodvard an. Die Zugangsdaten stehen in /opt/kopia/credentials.env, das selbstsignierte TLS-Zertifikat in /opt/kopia/config/server.crt. Das Repository liegt in /opt/kopia/repository.'
app_compose=$(cat <<'COMPOSE'
services:
  kopia:
    image: kopia/kopia:0.23.1@sha256:89fd95ee2942880ca00eae964266958a394421ddbdf69bca62e38afc55f5900e
    restart: unless-stopped
    hostname: kopia
    entrypoint: ["/bin/sh", "-ec"]
    command:
      - |
        exec /bin/kopia server start --address=0.0.0.0:51515 \
          --tls-cert-file=/app/config/server.crt --tls-key-file=/app/config/server.key \
          --server-username=nodvard --server-password="$$KOPIA_WEB_PASSWORD"
    ports:
      - "51515:51515"
    env_file: credentials.env
    volumes:
      - ./config:/app/config
      - ./repository:/repository
      - ./data:/data:ro
      - cache:/app/cache
volumes:
  cache:
COMPOSE
)
app_init=$(cat <<'SETUP'
umask 077
install -d -m 0700 config repository data
repository_password=$(ns_secret)
web_password=$(ns_secret)
control_password=$(ns_secret)
printf 'KOPIA_PASSWORD=%s\nKOPIA_WEB_PASSWORD=%s\nKOPIA_SERVER_CONTROL_PASSWORD=%s\n' \
  "$repository_password" "$web_password" "$control_password" > credentials.env
openssl req -x509 -newkey rsa:3072 -noenc -days 365 -subj '/CN=Kopia Repository Server' \
  -addext "subjectAltName=IP:$1,DNS:$2" -keyout config/server.key -out config/server.crt
docker compose run --rm -T --no-deps --entrypoint /bin/kopia kopia repository create filesystem --path=/repository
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
