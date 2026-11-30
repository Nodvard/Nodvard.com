#!/usr/bin/env bash
set -euo pipefail

app_id=prometheus
app_name='Prometheus'
app_cores=2
app_memory=2048
app_disk=24
app_port=9090
app_path=/
app_check_path=/-/ready
app_first_step='Öffne /targets. Ergänze eigene Ziele in /opt/prometheus/prometheus.yml und lade die Konfiguration mit docker compose restart neu.'
app_compose=$(cat <<'COMPOSE'
services:
  prometheus:
    image: prom/prometheus:v3.16.0@sha256:e04987641b57704f408e31f6373ba4138ecf27cb4a165d24aabb6c38fddd0f06
    restart: unless-stopped
    ports:
      - "9090:9090"
    command:
      - --config.file=/etc/prometheus/prometheus.yml
      - --storage.tsdb.path=/prometheus
      - --storage.tsdb.retention.time=15d
      - --storage.tsdb.retention.size=12GB
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - data:/prometheus
volumes:
  data:
COMPOSE
)
app_init=$(cat <<'SETUP'
cat > prometheus.yml <<'YAML'
global:
  scrape_interval: 30s
scrape_configs:
  - job_name: prometheus
    static_configs:
      - targets: ["127.0.0.1:9090"]
YAML
# Prometheus läuft im Container nicht als root und muss die Konfiguration lesen können
chmod 0644 prometheus.yml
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
