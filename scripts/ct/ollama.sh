#!/usr/bin/env bash
set -euo pipefail

app_id=ollama
app_name='Ollama + Open WebUI'
app_cores=4
app_memory=8192
app_disk=40
app_port=8080
app_first_step='Lege das erste Admin-Konto an und lade ein zur RAM-Größe passendes Modell. Ollama läuft auf der CPU. GPU-Betrieb erfordert die Gerätefreigabe in Proxmox und eine passende Docker-Konfiguration.'
app_compose=$(cat <<'COMPOSE'
services:
  ollama:
    image: ollama/ollama:0.40.19
    restart: unless-stopped
    volumes:
      - models:/root/.ollama
  open-webui:
    image: ghcr.io/open-webui/open-webui:v0.13.5-slim
    restart: unless-stopped
    depends_on:
      - ollama
    ports:
      - "8080:8080"
    environment:
      OLLAMA_BASE_URL: http://ollama:11434
    volumes:
      - webui:/app/backend/data
volumes:
  models:
  webui:
COMPOSE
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
