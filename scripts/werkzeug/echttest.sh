#!/usr/bin/env bash
set -euo pipefail

if (( $# < 2 )); then
  printf 'Aufruf: bash %s INVENTAR_COMMIT ERGEBNISVERZEICHNIS [APP ...]\n' "$0" >&2
  exit 2
fi
if (( EUID != 0 )) || [[ ! -r /etc/pve/.version ]]; then
  printf 'Der Echttest muss als root auf dem Proxmox-Knoten laufen.\n' >&2
  exit 1
fi

ct=198
umask 077
export GIT_NO_REPLACE_OBJECTS=1
unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
unset PYTHONPATH PYTHONHOME
datei=$(realpath -e -- "${BASH_SOURCE[0]}")
repo=$(git -C "$(dirname -- "$datei")" rev-parse --show-toplevel)
stand=$(git -C "$repo" rev-parse HEAD)
if ! git -C "$repo" merge-base --is-ancestor "$stand" refs/remotes/origin/main; then
  printf 'Der Echttest-Werkzeugstand muss von origin/main erreichbar sein.\n' >&2
  exit 1
fi
if [[ ! "$repo/scripts/werkzeug/echttest.sh" -ef "$datei" ]] ||
    ! git -C "$repo" show "$stand:scripts/werkzeug/echttest.sh" | cmp -s -- "$datei" -; then
  printf 'Die Arbeitskopie des Echttest-Runners weicht vom Werkzeugstand ab.\n' >&2
  exit 1
fi
inventar=$1
if [[ ! $inventar =~ ^[a-f0-9]{40}$ ]] ||
    ! git -C "$repo" merge-base --is-ancestor "$inventar" refs/remotes/origin/web/fabrik; then
  printf 'Der vollständige Inventar-Commit muss von origin/web/fabrik erreichbar sein.\n' >&2
  exit 1
fi
ziel=$2
shift 2
exec 9>/run/lock/nodvard-echttest-198.lock
if ! flock -n 9; then
  printf 'Ein Echttest für CT %s läuft bereits auf diesem Knoten.\n' "$ct" >&2
  exit 1
fi
mkdir -p -- "$ziel"
lauf=$(mktemp -d -- "$ziel/echttest.XXXXXXXX")
werkzeug="$lauf/scripts/werkzeug"
git -C "$repo" archive "$stand" -- scripts/werkzeug/echttest_daten.py scripts/werkzeug/katalog_daten.py \
  scripts/werkzeug/echttest_bild.sh scripts/werkzeug/echttest_bild.py | tar -xf - -C "$lauf"
python3 -B -E "$werkzeug/echttest_daten.py" plan "$repo" "$inventar" "$lauf" "$@"
proxmox=$(pveversion 2>/dev/null) || proxmox=''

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

ct_ip() {
  timeout 8s pct exec "$ct" -- ip -4 -o addr show dev eth0 scope global 2>/dev/null |
    awk 'NR == 1 {sub(/\/.*/, "", $4); print $4}'
}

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
      ip=$(ct_ip) || ip=''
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

verbrauch_messen() {
  sleep 120
  local bytes docker_ids
  # cgroup v2: anonymer Speicher und Kernel-Speicher, ohne Datei-Cache.
  bytes=$(timeout 8s pct exec "$ct" -- cat /sys/fs/cgroup/memory.stat |
    awk '$1 == "anon" && $2 ~ /^[0-9]+$/ {anon = $2}
         $1 == "kernel" && $2 ~ /^[0-9]+$/ {kernel = $2}
         END {if (anon != "" && kernel != "") printf "%.0f\n", anon + kernel}') || bytes=''
  if [[ $bytes =~ ^[0-9]{1,15}$ ]]; then
    ram=$(((bytes + 1048575) / 1048576))
    ram_methode=cgroup_anon_kernel
  else
    # Ältere CTs: Die Spalte "used" von free -m im Gast verwenden.
    ram=$(timeout 8s pct exec "$ct" -- env LC_ALL=C free -m | awk '$1 == "Mem:" {print $3}') || ram=''
    if [[ $ram =~ ^[0-9]+$ ]]; then ram_methode=free_used; fi
  fi
  platte=$(timeout 8s pct exec "$ct" -- env LC_ALL=C df -BM --output=used / |
    awk 'NR == 2 {sub(/M$/, "", $1); print $1}') || platte=''
  if docker_ids=$(timeout 15s pct exec "$ct" -- env -u COMPOSE_FILE docker compose \
    --project-directory "/opt/$app" -f "/opt/$app/compose.yml" ps -q); then
    [[ -z $docker_ids ]] || container_anzahl=$(wc -l <<< "$docker_ids")
  fi
}

fehler=0
nummer=0
while IFS=$'\t' read -r app cores memory disk port pfad pruefziel script_hash lib_hash bild_pfad version protokoll; do
  log="$lauf/$app.log"
  : > "$log"
  nummer=$((nummer + 1))
  hostname="ns-${lauf##*.}-$nummer"
  rc=125 vorher=000 nachher=000 neustart=0 cleanup=0 status=ok
  ram='' ram_methode='' platte='' container_anzahl='' sek_bis_bereit='' sek_nach_neustart='' bild=''
  start=$SECONDS
  if [[ $app == qbittorrent ]]; then
    port=${NS_QBITTORRENT_WEBUI_PORT:-$port}
  fi
  if ! frei; then
    status=ct_id_nicht_verfuegbar
  else
    aktiv=1
    start=$SECONDS
    if (
      # Proxmox übernimmt die Dateimaske des Installers beim Anlegen des Gasts.
      umask 022
      NS_AKTION=installieren NS_DRY_RUN=0 NS_REMOVE_ON_ERROR=0 NS_CTID="$ct" NS_HOSTNAME="$hostname" \
        NS_CORES="$cores" NS_MEMORY="$memory" NS_DISK="$disk" \
        NS_TEMPLATE_STORAGE="${NS_TEMPLATE_STORAGE:-local}" NS_STORAGE="${NS_STORAGE:-local-lvm}" \
        NS_BRIDGE="${NS_BRIDGE:-vmbr0}" NS_LXC_LIB="$lauf/installer/lxc.sh" \
        timeout --kill-after=30s 1500s bash "$lauf/installer/$app.sh" 9>&-
    ) </dev/null >>"$log" 2>&1; then
      rc=0
    else
      rc=$?
    fi

    if (( rc != 0 )) || ! gehoert_uns; then
      status=installation
    elif ! vorher=$(dienst_pruefen "$port" "$pfad" "$pruefziel" "$protokoll"); then
      status=$protokoll
    else
      sek_bis_bereit=$((SECONDS - start))
      verbrauch_messen >>"$log" 2>&1
      if [[ $bild_pfad != - ]]; then
        if ! bild=$(timeout --kill-after=5s 420s bash "$werkzeug/echttest_bild.sh" \
          "$ct" "$protokoll://127.0.0.1:$port$bild_pfad" "$lauf/$app" </dev/null 2>>"$log"); then
          bild=''
          printf 'Echttest-Bild fehlt oder hat das Zeitlimit erreicht.\n' >>"$log"
        fi
        rm -f -- "$lauf/.$app.png" "$lauf/.$app.webp" 2>>"$log" || true
      fi
      reboot_start=$SECONDS
      if ! timeout 120s pct reboot "$ct" --timeout 60 >>"$log" 2>&1; then
        status=neustart
      else
        neustart=1
        if nachher=$(dienst_pruefen "$port" "$pfad" "$pruefziel" "$protokoll"); then
          sek_nach_neustart=$((SECONDS - reboot_start))
        else
          status=${protokoll}_nach_neustart
        fi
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
    "$script_hash" "$lib_hash" "$rc" "$vorher" "$nachher" "$neustart" "$cleanup" "$((SECONDS - start))" "$status" "$protokoll" \
    "$version" "$proxmox" "$ram" "$platte" "$container_anzahl" "$sek_bis_bereit" "$sek_nach_neustart" "$bild" "$ram_methode"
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
