#!/usr/bin/env bash

# Werte aus dem jeweiligen App-Skript.
declare app_id app_name app_cores app_memory app_disk app_port app_compose app_first_step

ns_fail() {
  printf 'Fehler: %s\n' "$*" >&2
  exit 1
}

ns_require_proxmox() {
  (( EUID == 0 )) || ns_fail 'Starte den Installer als root in der Shell des Proxmox-Knotens.'
  [[ -r /etc/pve/.version ]] || ns_fail 'Kein Proxmox-VE-Knoten erkannt.'
  command -v pct >/dev/null || ns_fail 'Proxmox-Voraussetzung fehlt: pct.'
}

ns_check_host() {
  ns_require_proxmox
  local command
  for command in pvesm pveam pvesh dpkg curl; do
    command -v "$command" >/dev/null || ns_fail "Proxmox-Voraussetzung fehlt: $command."
  done
  curl -q -fsSI --max-time 15 https://deb.debian.org/debian/dists/trixie/Release >/dev/null ||
    ns_fail 'Der Proxmox-Knoten erreicht den Debian-Paketserver nicht.'
}

ns_next_id() {
  local id
  id=$(pvesh get /cluster/nextid --output-format json) || return 1
  if [[ $id == \"*\" ]]; then
    id=${id:1:-1}
  fi
  [[ $id =~ ^[1-9][0-9]{2,8}$ ]] || return 1
  printf '%s\n' "$id"
}

ns_ask() {
  local key=$1 question=$2 default=$3 answer
  [[ -z ${!key:-} ]] || return 0
  [[ -t 0 ]] || ns_fail "Setze $key für einen Lauf ohne Rückfragen."
  read -r -p "$question [$default]: " answer || ns_fail 'Eingabe abgebrochen.'
  printf -v "$key" '%s' "${answer:-$default}"
}

ns_valid_hostname() {
  local hostname=$1 label
  local -a labels
  [[ ${#hostname} -le 253 && $hostname != *. ]] || return 1
  IFS=. read -r -a labels <<< "$hostname"
  for label in "${labels[@]}"; do
    [[ ${#label} -le 63 && $label =~ ^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$ ]] || return 1
  done
  # Der ganze Wert darf keinen Zeilenumbruch enthalten.
  [[ $hostname =~ ^[a-zA-Z0-9.-]+$ ]]
}

ns_storages() {
  LC_ALL=C pvesm status --enabled 1 --content "$1" | awk 'NR > 1 && $3 == "active" {print $1}'
}

ns_ipv4_number() {
  local octet number=0
  local -a octets
  [[ $1 =~ ^(0|[1-9][0-9]{0,2})(\.(0|[1-9][0-9]{0,2})){3}$ ]] || return 1
  IFS=. read -r -a octets <<< "$1"
  for octet in "${octets[@]}"; do
    (( octet <= 255 )) || return 1
    number=$((number * 256 + octet))
  done
  (( octets[0] > 0 && octets[0] != 127 && octets[0] < 224 )) || return 1
  printf '%s\n' "$number"
}

ns_network() {
  local ip=${NS_IP:-} gateway=${NS_GATEWAY:-} dns=${NS_DNS:-}
  local prefix address router host_mask
  ns_net0="name=eth0,bridge=$NS_BRIDGE,ip=dhcp,type=veth"
  ns_dns_args=()
  if [[ -z $ip ]]; then
    [[ -z $gateway && -z $dns ]] || ns_fail 'NS_GATEWAY und NS_DNS setzen NS_IP voraus.'
    return
  fi
  prefix=${ip#*/}
  [[ $ip == */* && $prefix =~ ^([1-9]|[12][0-9]|3[01])$ ]] &&
    address=$(ns_ipv4_number "${ip%/*}") || ns_fail 'NS_IP muss eine IPv4-Adresse mit CIDR-Präfix /1 bis /31 sein.'
  router=$(ns_ipv4_number "$gateway") || ns_fail 'NS_GATEWAY muss eine gültige IPv4-Adresse sein.'
  host_mask=$(((1 << (32 - prefix)) - 1))
  (( ((address ^ router) & ~host_mask) == 0 && address != router )) ||
    ns_fail 'NS_GATEWAY muss eine andere Adresse im selben Subnetz sein.'
  if (( prefix < 31 )); then
    (( (address & host_mask) != 0 && (address & host_mask) != host_mask &&
       (router & host_mask) != 0 && (router & host_mask) != host_mask )) ||
      ns_fail 'NS_IP und NS_GATEWAY müssen Hostadressen im Subnetz sein.'
  fi
  ns_net0="name=eth0,bridge=$NS_BRIDGE,ip=$ip,gw=$gateway,type=veth"
  if [[ -n $dns ]]; then
    ns_ipv4_number "$dns" >/dev/null || ns_fail 'NS_DNS muss eine gültige IPv4-Adresse sein.'
    ns_dns_args=(--nameserver "$dns")
  fi
}

ns_configure() {
  local next_id='' templates root_disks
  if [[ -z ${NS_CTID:-} && -t 0 ]]; then
    next_id=$(ns_next_id) || ns_fail 'Die nächste freie CT-ID konnte nicht ermittelt werden.'
  fi
  ns_ask NS_CTID 'CT-ID' "$next_id"
  ns_ask NS_HOSTNAME 'Hostname' "$app_id"
  templates=$(ns_storages vztmpl) || ns_fail 'Vorlagenspeicher konnten nicht abgefragt werden.'
  root_disks=$(ns_storages rootdir) || ns_fail 'Containerspeicher konnten nicht abgefragt werden.'
  [[ -n $templates ]] || ns_fail 'Kein aktiver Vorlagenspeicher verfügbar.'
  [[ -n $root_disks ]] || ns_fail 'Kein aktiver Containerspeicher verfügbar.'
  ns_ask NS_TEMPLATE_STORAGE 'Speicher für die Debian-Vorlage' "${templates%%$'\n'*}"
  ns_ask NS_STORAGE 'Speicher für den Container' "${root_disks%%$'\n'*}"
  ns_ask NS_CORES 'CPU-Kerne' "$app_cores"
  ns_ask NS_MEMORY 'Arbeitsspeicher in MiB' "$app_memory"
  ns_ask NS_DISK 'Plattengröße in GiB' "$app_disk"
  ns_ask NS_BRIDGE 'Netzwerkbrücke' 'vmbr0'

  [[ $NS_CTID =~ ^[1-9][0-9]{2,8}$ ]] || ns_fail 'Die CT-ID muss 3 bis 9 Stellen haben und mindestens 100 sein.'
  ns_valid_hostname "$NS_HOSTNAME" || ns_fail 'Der Hostname ist nach RFC 1123 ungültig.'
  local value
  for value in "$NS_CORES" "$NS_MEMORY" "$NS_DISK"; do
    [[ $value =~ ^[1-9][0-9]*$ ]] || ns_fail 'Kerne, RAM und Plattengröße müssen positive ganze Zahlen sein.'
  done
  [[ $NS_BRIDGE =~ ^[a-zA-Z][a-zA-Z0-9_.-]{0,14}$ ]] || ns_fail 'Die Netzwerkbrücke ist ungültig.'
  ns_network
  if [[ ! $NS_TEMPLATE_STORAGE =~ ^[a-zA-Z0-9_.-]+$ ]] ||
     ! grep -Fxq -- "$NS_TEMPLATE_STORAGE" <<< "$templates"; then
    ns_fail "Der Vorlagenspeicher '$NS_TEMPLATE_STORAGE' ist nicht verfügbar."
  fi
  if [[ ! $NS_STORAGE =~ ^[a-zA-Z0-9_.-]+$ ]] ||
     ! grep -Fxq -- "$NS_STORAGE" <<< "$root_disks"; then
    ns_fail "Der Containerspeicher '$NS_STORAGE' ist nicht verfügbar."
  fi
  if pct status "$NS_CTID" >/dev/null 2>&1; then
    ns_fail "Die CT-ID $NS_CTID ist bereits belegt."
  fi
}

ns_run() {
  if [[ $NS_DRY_RUN == 1 ]]; then
    printf 'Würde ausführen:'
    printf ' %q' "$@"
    printf '\n'
  else
    "$@"
  fi
}

ns_template() {
  local arch
  arch=$(dpkg --print-architecture) || return 1
  [[ $arch =~ ^[a-z0-9]+$ ]] || return 1
  pveam available --section system |
    awk -v arch="$arch" '$2 ~ ("^debian-13-standard_[0-9][0-9.+~-]*_" arch "[.]tar[.](zst|xz|gz)$") {print $2}' |
    sort -V | tail -n 1
}

ns_cleanup() {
  local result=$? remove=${NS_REMOVE_ON_ERROR:-}
  (( result != 0 && ns_created == 1 )) || return "$result"
  if [[ -z $remove && -t 0 ]]; then
    read -r -p "Fehlgeschlagenen Container $NS_CTID entfernen? [j/N]: " remove || remove=0
  fi
  if [[ $remove =~ ^(1|[jJ]([aA])?)$ ]]; then
    pct stop "$NS_CTID" >/dev/null 2>&1 || true
    if pct destroy "$NS_CTID" --purge 1; then
      printf 'Container %s wurde entfernt.\n' "$NS_CTID" >&2
      return "$result"
    fi
    printf 'Container %s konnte nicht entfernt werden.\n' "$NS_CTID" >&2
  fi
  printf 'Container %s bleibt zur Fehlersuche erhalten.\n' "$NS_CTID" >&2
  return "$result"
}

ns_wait_for_address() {
  local addresses address attempt
  for ((attempt = 0; attempt < 30; attempt++)); do
    if addresses=$(pct exec "$NS_CTID" -- ip -4 -o addr show dev eth0 scope global 2>/dev/null) &&
       [[ -n $addresses ]]; then
      address=$(awk -v wanted="${NS_IP:-}" 'wanted == "" || $4 == wanted {sub(/\/.*/, "", $4); print $4; exit}' <<< "$addresses")
      if [[ -n $address ]]; then
        printf '%s\n' "$address"
        return
      fi
    fi
    sleep 2
  done
  return 1
}

ns_start_app() {
  local command
  command=$(cat <<'INSTALL'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive TMPDIR=/tmp LC_ALL=C.UTF-8 LANG=C.UTF-8
if ! timeout 60s bash -c 'until runuser -u _apt -- getent ahostsv4 deb.debian.org >/dev/null 2>&1; do sleep 2; done'; then
  printf 'Fehler: Im Container konnte _apt deb.debian.org innerhalb von 60 Sekunden nicht per DNS auflösen. Prüfe Gateway und Nameserver.\n' >&2
  exit 1
fi
apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
apt-get -o Acquire::Retries=3 install -y ca-certificates curl docker.io docker-compose
systemctl enable --now docker
install -d -m 0750 "/opt/$1"
cd "/opt/$1"
printf '%s\n' "$2" > compose.yml
if [[ -n $3 ]]; then
  ns_secret() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }
  export -f ns_secret
  bash -euo pipefail -c "$3" nodvard-setup "$4" "$5"
fi
if [[ -n $6 ]]; then
  (umask 077; set -o noclobber; printf '%s\n' "$6" > .nodvard.env)
fi
unset COMPOSE_FILE COMPOSE_ENV_FILES COMPOSE_PROFILES
env_file=/dev/null
[[ ! -f .env ]] || env_file="$PWD/.env"
docker compose --env-file "$env_file" --project-directory "$PWD" -f "$PWD/compose.yml" up -d --wait --wait-timeout 180
INSTALL
  )
  ns_run pct exec "$NS_CTID" -- bash -c "$command" nodvard-install "$app_id" "$app_compose" \
    "${app_init:-}" "$1" "$NS_HOSTNAME" "${app_env:-}"
}

ns_install() {
  local template volume cache address='' ns_net0
  local -a ns_dns_args
  NS_DRY_RUN=${NS_DRY_RUN:-0}
  [[ $NS_DRY_RUN =~ ^[01]$ ]] || ns_fail 'NS_DRY_RUN muss 0 oder 1 sein.'
  [[ ${NS_REMOVE_ON_ERROR:-} =~ ^[01]?$ ]] ||
    ns_fail 'NS_REMOVE_ON_ERROR muss 0 oder 1 sein.'
  ns_check_host
  ns_configure

  ns_run pveam update || ns_fail 'Der Vorlagenkatalog konnte nicht aktualisiert werden.'
  template=$(ns_template) || ns_fail 'Der Debian-Vorlagenkatalog konnte nicht gelesen werden.'
  [[ -n $template ]] || ns_fail 'Keine Debian-13-Standardvorlage für die Architektur des Knotens gefunden.'
  volume="$NS_TEMPLATE_STORAGE:vztmpl/$template"
  cache=$(pveam list "$NS_TEMPLATE_STORAGE") || ns_fail 'Der Vorlagenspeicher konnte nicht gelesen werden.'
  if ! awk -v volume="$volume" 'NR > 1 && $1 == volume {found = 1} END {exit !found}' <<< "$cache"; then
    ns_run pveam download "$NS_TEMPLATE_STORAGE" "$template" || ns_fail 'Die Debian-Vorlage konnte nicht geladen werden.'
  fi

  ns_created=0
  trap ns_cleanup EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  ns_run pct create "$NS_CTID" "$volume" --hostname "$NS_HOSTNAME" --unprivileged 1 \
    --features nesting=1,keyctl=1 --cores "$NS_CORES" --memory "$NS_MEMORY" \
    --rootfs "$NS_STORAGE:$NS_DISK" --net0 "$ns_net0" "${ns_dns_args[@]}" \
    --tags "nodvard-$app_id" --onboot 1 --start 0 || ns_fail "Container $NS_CTID konnte nicht angelegt werden."
  if [[ $NS_DRY_RUN == 0 ]]; then
    ns_created=1
  fi
  ns_run pct start "$NS_CTID" || ns_fail "Container $NS_CTID konnte nicht gestartet werden."
  if [[ $NS_DRY_RUN == 1 ]]; then
    ns_run pct exec "$NS_CTID" -- ip -4 -o addr show dev eth0 scope global
  else
    if ! address=$(ns_wait_for_address) || [[ -z $address ]]; then
      ns_fail "Container $NS_CTID hat innerhalb von 60 Sekunden keine IPv4-Adresse (${NS_IP:-DHCP}) erhalten."
    fi
  fi
  ns_start_app "$address" || ns_fail "$app_name konnte nicht installiert oder gestartet werden."

  if [[ $NS_DRY_RUN == 1 ]]; then
    printf 'Trockenlauf beendet. Proxmox und die Container wurden nicht verändert.\n'
  else
    printf '%s (CT %s) – Adresse: %s://%s:%s%s\n' "$app_name" "$NS_CTID" "${app_scheme:-http}" "${app_host:-$address}" "$app_port" "${app_path-/}"
    printf '%s\n' "$app_first_step"
    printf 'Container öffnen: pct enter %s\nCompose-Verzeichnis: /opt/%s\n' "$NS_CTID" "$app_id"
  fi
}

ns_wartung_compose() {
  local command
  command=$(cat <<'WARTUNG'
set -euo pipefail
[[ ! -L /opt/$1 ]] && cd "/opt/$1" 2>/dev/null && [[ -f compose.yml && ! -L compose.yml ]] || {
  printf 'Fehler: /opt/%s/compose.yml fehlt oder ist kein reguläres Compose-Dokument.\n' "$1" >&2
  exit 1
}

render() {
  # Prüft die Zuordnung von Compose-Dienst und Image-Repository. Andere Zeilen bleiben erhalten.
  awk '
    function repo(ref) { sub(/@sha256:[0-9a-f]+$/, "", ref); sub(/:[^/:]+$/, "", ref); return ref }
    /^services:[[:blank:]]*$/ { in_services = 1; if (FILENAME != "-") print; next }
    /^[^[:blank:]#]/ { in_services = 0 }
    in_services && /^  [a-zA-Z0-9_.-]+:[[:blank:]]*$/ {
      service = $1; sub(/:$/, "", service)
      if (FILENAME != "-" && !(service in target)) mismatch = 1
    }
    in_services && /^    image:[[:blank:]]+/ {
      if (FILENAME == "-") { target[service] = $2; next }
      if (!(service in target) || repo($2) != repo(target[service]) || seen[service]++) {
        mismatch = 1
      } else {
        sub(/image:[[:blank:]]+[^[:blank:]]+/, "image: " target[service])
      }
    }
    FILENAME != "-" { print }
    END {
      for (service in target) if (!seen[service]) mismatch = 1
      if (!length(target) || mismatch) exit 1
    }
  ' - compose.yml <<< "$2"
}

render "$@" >/dev/null || {
  printf 'Fehler: Dienste und Image-Repositories passen nicht zum Nodvard-Skript.\n' >&2
  exit 1
}
[[ $3 == update ]] || exit 0

# Die Datei liegt im Projektverzeichnis, damit relative Mounts und .env erhalten bleiben.
tmp=$(mktemp .nodvard-compose.XXXXXXXX.yml)
trap 'rm -f -- "$tmp"' EXIT
render "$@" > "$tmp"
chmod --reference=compose.yml "$tmp"
chown --reference=compose.yml "$tmp"
unset COMPOSE_FILE COMPOSE_ENV_FILES COMPOSE_PROFILES
env_file=/dev/null
[[ ! -f .env ]] || env_file="$PWD/.env"
compose() { docker compose --env-file "$env_file" --project-directory "$PWD" "$@"; }
compose -f "$tmp" pull
mv -f -- "$tmp" compose.yml
compose -f compose.yml up -d --wait --wait-timeout 180

port=$4 scheme=$5 path=$6
if [[ $1 == qbittorrent ]]; then
  port=$(compose -f compose.yml config | awk '$1 == "WEBUI_PORT:" {gsub(/"/, "", $2); print $2}')
fi
[[ $port =~ ^[1-9][0-9]{0,4}$ ]] && (( port <= 65535 )) || exit 1
headers=()
if [[ $1 == homepage ]]; then headers=(-H "Host: $(hostname):$port"); fi
for ((attempt = 0; attempt < 30; attempt++)); do
  if [[ $scheme == tcp ]]; then
    if timeout 5s bash -c 'exec 3<>"/dev/tcp/$1/$2"' nodvard-tcp 127.0.0.1 "$port"; then exit 0; fi
  else
    tls=()
    if [[ $scheme == https ]]; then tls=(--insecure); fi
    code=$(curl -q --noproxy '*' "${tls[@]}" "${headers[@]}" --max-time 5 -sS -o /dev/null -w '%{http_code}' \
      "$scheme://127.0.0.1:$port$path") || code=000
    case $code in 2[0-9][0-9]|3[0-9][0-9]|401) exit 0 ;; esac
  fi
  sleep 2
done
printf 'Fehler: Der Dienst antwortet nach der Aktualisierung nicht.\n' >&2
exit 1
WARTUNG
  )
  local scheme=${app_check_scheme:-${app_scheme:-http}} port=${app_check_port:-$app_port} path=${app_check_path:-${app_path:-/}}
  case $scheme in http|https) ;; *) scheme=tcp ;; esac
  pct exec "$NS_CTID" -- bash -c "$command" nodvard-wartung "$app_id" "$app_compose" "$1" "$port" "$scheme" "$path"
}

ns_wartung() {
  local action=$1 state config snapshot='' response confirm lock
  [[ ${NS_CTID:-} =~ ^[1-9][0-9]{2,8}$ ]] || ns_fail 'Setze NS_CTID auf eine gültige CT-ID ab 100.'
  ns_require_proxmox
  exec {lock}>>"/run/nodvard-ct-$NS_CTID.lock" || ns_fail 'CT-Sperre konnte nicht geöffnet werden.'
  flock -n "$lock" || ns_fail "Für CT $NS_CTID läuft bereits eine Nodvard-Wartung."
  if [[ $action == entfernen ]]; then
    confirm=${NS_BESTAETIGEN:-}
    if [[ -t 0 ]]; then
      read -r -p "Tippe zum Löschen die CT-ID $NS_CTID ein: " confirm || ns_fail 'Eingabe abgebrochen.'
    fi
    [[ $confirm == "$NS_CTID" ]] || ns_fail "Bestätige mit der genauen CT-ID $NS_CTID (ohne Terminal: NS_BESTAETIGEN=$NS_CTID)."
  fi
  state=$(pct status "$NS_CTID") || ns_fail "CT $NS_CTID wurde auf diesem Knoten nicht gefunden."
  case $state in
    'status: running') ns_wartung_compose pruefen || ns_fail "CT $NS_CTID passt nicht zu $app_id." ;;
    'status: stopped')
      [[ $action != update ]] || ns_fail "Starte CT $NS_CTID vor der Aktualisierung."
      config=$(pct config "$NS_CTID") || ns_fail "CT $NS_CTID konnte nicht geprüft werden."
      grep -Eq "^tags: ([[:alnum:]_.-]+;)*nodvard-$app_id(;[[:alnum:]_.-]+)*$" <<< "$config" ||
        ns_fail "Starte CT $NS_CTID zur Prüfung der Installation. Die Nodvard-Kennung für $app_id fehlt."
      ;;
    *) ns_fail "Status von CT $NS_CTID konnte nicht ermittelt werden." ;;
  esac

  case $action in
    update)
      snapshot="nodvard-${EPOCHSECONDS}-${BASHPID}"
      if [[ $NS_DRY_RUN == 1 ]]; then
        ns_run pct snapshot "$NS_CTID" "$snapshot"
        printf 'Würde die Image-Tags in CT %s aktualisieren, Compose starten und den Dienst prüfen.\n' "$NS_CTID"
        return
      fi
      if ! response=$(LC_ALL=C pct snapshot "$NS_CTID" "$snapshot" 2>&1); then
        case ${response,,} in
          *'snapshot feature is not available'*|*'does not support snapshots'*)
            printf 'Der Speicher unterstützt keine Snapshots. Die Aktualisierung läuft ohne neuen Snapshot.\n' >&2
            snapshot=''
            ;;
          *) ns_fail "Snapshot konnte nicht angelegt werden: $response" ;;
        esac
      fi
      if ! ns_wartung_compose update; then
        if [[ -n $snapshot ]]; then
          printf 'Rückweg zum Snapshot: pct rollback %s %s\n' "$NS_CTID" "$snapshot" >&2
        else
          printf 'Für den Rückweg kannst du eine vorhandene CT-Sicherung verwenden.\n' >&2
        fi
        ns_fail "Aktualisierung von $app_name fehlgeschlagen."
      fi
      ;;
    sichern)
      [[ ${NS_BACKUP_STORAGE:-} =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]] || ns_fail 'Setze NS_BACKUP_STORAGE auf einen Proxmox-Speicher für Sicherungen.'
      ns_run vzdump "$NS_CTID" --storage "$NS_BACKUP_STORAGE" || ns_fail "Sicherung von CT $NS_CTID fehlgeschlagen."
      ;;
    entfernen)
      if [[ $state == 'status: running' ]]; then
        ns_run pct stop "$NS_CTID" || ns_fail "CT $NS_CTID konnte nicht gestoppt werden."
      fi
      ns_run pct destroy "$NS_CTID" --purge 1 || ns_fail "CT $NS_CTID konnte nicht gelöscht werden."
      ;;
  esac
}

ns_main() {
  NS_DRY_RUN=${NS_DRY_RUN:-0}
  [[ $NS_DRY_RUN =~ ^[01]$ ]] || ns_fail 'NS_DRY_RUN muss 0 oder 1 sein.'
  case ${NS_AKTION:-installieren} in
    installieren) ns_install ;;
    update|sichern|entfernen) ns_wartung "$NS_AKTION" ;;
    *) ns_fail 'NS_AKTION muss installieren, update, sichern oder entfernen sein.' ;;
  esac
}
