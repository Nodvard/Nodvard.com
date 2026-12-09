#!/usr/bin/env bash
set -euo pipefail

app_id=node-red
app_name='Node-RED'
app_cores=1
app_memory=1024
app_disk=12
app_port=1880
app_path=/
app_first_step='Melde dich als admin mit dem Passwort aus /opt/node-red/.admin-password an. Erstelle einen Flow mit Inject und Debug und klicke Deploy.'
app_compose=$(cat <<'COMPOSE'
services:
  node-red:
    image: nodered/node-red:5.0.10@sha256:3622786c15b6f57f61bf1d0ece59d06a18b742c5c8955f588d189b6bee8dc97d
    restart: unless-stopped
    ports:
      - "1880:1880"
    volumes:
      - ./data:/data
COMPOSE
)
app_init=$(cat <<'SETUP'
install -d -m 0750 -o 1000 -g 1000 data
password=$(ns_secret)
(umask 077; printf '%s\n' "$password" > .admin-password)
hash=$(docker compose run --rm -T --no-deps --entrypoint node node-red \
  -e 'const req = require("module").createRequire(require.resolve("@node-red/editor-api/package.json"));
console.log(req("bcryptjs").hashSync(require("fs").readFileSync(0, "utf8").trim(), 12));' < .admin-password)
[[ $hash == '$2b$12$'* && ${#hash} == 60 ]]
cat > data/settings.js <<SETTINGS
module.exports = {
  flowFile: "flows.json",
  credentialSecret: "$(ns_secret)",
  adminAuth: {
    type: "credentials",
    users: [{ username: "admin", password: "$hash", permissions: "*" }]
  }
};
SETTINGS
chown 1000:1000 data/settings.js
chmod 0600 data/settings.js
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
