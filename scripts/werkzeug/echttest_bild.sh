#!/usr/bin/env bash
set -euo pipefail

ct=$1 url=$2 ziel=$3
werkzeug=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
datei="${ziel%/*}/.${ziel##*/}.png"

# Das innere Limit lässt Zeit für pct pull und die optionale Konvertierung auf dem Host.
pct exec "$ct" -- timeout --kill-after=5s 105s sh -ec '
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y --no-install-recommends chromium
  rm -f -- /tmp/bild.png
  url=$1
  profil=$(mktemp -d)
  set --
  case $url in https://*) set -- --ignore-certificate-errors ;; esac
  exec chromium --headless --no-sandbox --disable-dev-shm-usage \
    --disable-background-networking --no-first-run --no-proxy-server \
    --user-data-dir="$profil" --screenshot=/tmp/bild.png --window-size=1280,800 "$@" "$url"
' nodvard-bild "$url" >&2
pct pull "$ct" /tmp/bild.png "$datei" >&2
python3 -B "$werkzeug/echttest_bild.py" "$datei" "$ziel"
