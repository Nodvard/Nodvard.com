#!/usr/bin/env bash
set -euo pipefail

if (( $# == 0 )); then
  printf 'Aufruf: bash %s ERGEBNISVERZEICHNIS [APP ...]\n' "$0" >&2
  exit 2
fi
if (( EUID != 0 )) || [[ ! -r /etc/pve/.version ]]; then
  printf 'Der Echttest muss als root auf dem Proxmox-Knoten laufen.\n' >&2
  exit 1
fi

ct=198
umask 077
werkzeug=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ziel=$1
shift
exec 9>/run/lock/nodvard-echttest-198.lock
if ! flock -n 9; then
  printf 'Ein Echttest für CT %s läuft bereits auf diesem Knoten.\n' "$ct" >&2
  exit 1
fi
mkdir -p -- "$ziel"
lauf=$(mktemp -d -- "$ziel/echttest.XXXXXXXX")
python3 -B "$werkzeug/echttest_daten.py" plan "$lauf" "$@"

frei() {
  timeout 15s pvesh get /cluster/nextid --vmid "$ct" >/dev/null 2>&1
}

gehoert_uns() {
  local config
  config=$(timeout 15s pct config "$ct" 2>/dev/null) &&
    grep -Fxq -- "hostname: $hostname" <<< "$config"
}

entfernen() {
  if gehoert_uns; then
    timeout 40s pct stop "$ct" || true
    timeout 90s pct destroy "$ct" --purge 1 || return 1
  fi
  frei
}

aktiv=0
trap 'if (( aktiv )); then entfernen >>"$log" 2>&1 || printf "CT %s konnte nicht bereinigt werden. Siehe %s.\n" "$ct" "$log" >&2; fi' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

dienst_pruefen() {
  local port=$1 pfad=$2 pruefziel=$3 protokoll=$4 versuch ip code=000 antwort
  local -a befehl tls=()
  # Der HTTPS-Echttest sendet keine Zugangsdaten und akzeptiert selbstsignierte Zertifikate.
  if [[ $protokoll == https ]]; then
    tls=(--insecure)
  fi
  for ((versuch = 0; versuch < 30; versuch++)); do
    befehl=()
    if [[ $pruefziel == loopback ]]; then
      ip=127.0.0.1
      befehl=(timeout 8s pct exec "$ct" --)
    else
      ip=$(timeout 8s pct exec "$ct" -- ip -4 -o addr show dev eth0 scope global 2>/dev/null |
        awk 'NR == 1 {sub(/\/.*/, "", $4); print $4}') || ip=''
    fi
    if [[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]]; then
      if [[ $protokoll == tcp ]]; then
        if "${befehl[@]}" timeout 5s bash -c 'exec 3<>"/dev/tcp/$1/$2"' nodvard-tcp "$ip" "$port" 2>>"$log"; then
          printf '1\n'
          return 0
        fi
      elif antwort=$("${befehl[@]}" curl -q --noproxy '*' -sS -o /dev/null -w '%{http_code}' \
          "${tls[@]}" --max-time 5 "$protokoll://$ip:$port$pfad" 2>>"$log") && [[ $antwort =~ ^[0-9]{3}$ ]]; then
        code=$antwort
      else
        code=000
      fi
      case $code in
        2[0-9][0-9]|3[0-9][0-9]|401) printf '%s\n' "$code"; return 0 ;;
      esac
    fi
    sleep 6
  done
  printf '%s\n' "$code"
  return 1
}

fehler=0
nummer=0
while IFS=$'\t' read -r app cores memory disk port pfad pruefziel script_hash lib_hash protokoll; do
  log="$lauf/$app.log"
  : > "$log"
  nummer=$((nummer + 1))
  hostname="ns-${lauf##*.}-$nummer"
  start=$SECONDS
  rc=125 vorher=000 nachher=000 neustart=0 cleanup=0 status=ok
  if [[ $app == qbittorrent ]]; then
    port=${NS_QBITTORRENT_WEBUI_PORT:-$port}
  fi
  if ! frei; then
    status=ct_id_nicht_verfuegbar
  else
    aktiv=1
    if (
      # Proxmox übernimmt die Dateimaske des Installers beim Anlegen des Gasts.
      umask 022
      NS_DRY_RUN=0 NS_REMOVE_ON_ERROR=0 NS_CTID="$ct" NS_HOSTNAME="$hostname" \
        NS_CORES="$cores" NS_MEMORY="$memory" NS_DISK="$disk" \
        NS_TEMPLATE_STORAGE="${NS_TEMPLATE_STORAGE:-local}" NS_STORAGE="${NS_STORAGE:-local-lvm}" \
        NS_BRIDGE="${NS_BRIDGE:-vmbr0}" NS_LXC_LIB="$lauf/installer/lxc.sh" \
        timeout --kill-after=30s 1500s bash "$lauf/installer/$app.sh"
    ) </dev/null >>"$log" 2>&1; then
      rc=0
    else
      rc=$?
    fi

    if (( rc != 0 )) || ! gehoert_uns; then
      status=installation
    elif ! vorher=$(dienst_pruefen "$port" "$pfad" "$pruefziel" "$protokoll"); then
      status=$protokoll
    elif ! timeout 120s pct reboot "$ct" --timeout 60 >>"$log" 2>&1; then
      status=neustart
    else
      neustart=1
      if ! nachher=$(dienst_pruefen "$port" "$pfad" "$pruefziel" "$protokoll"); then
        status=${protokoll}_nach_neustart
      fi
    fi
    if entfernen >>"$log" 2>&1; then
      cleanup=1
    else
      status=aufraeumen
    fi
    aktiv=0
  fi
  python3 -B "$werkzeug/echttest_daten.py" ergebnis "$lauf" "$ct" "$app" \
    "$script_hash" "$lib_hash" "$rc" "$vorher" "$nachher" "$neustart" "$cleanup" "$((SECONDS - start))" "$status" "$protokoll"
  printf '%s: %s (%s %s/%s)\n' "$app" "$status" "${protokoll^^}" "$vorher" "$nachher" >&2
  if [[ $status != ok ]]; then
    fehler=1
  fi
  if (( ! cleanup )); then
    break
  fi
done < "$lauf/plan.tsv"
printf '%s\n' "$lauf/ergebnis.json"
exit "$fehler"
