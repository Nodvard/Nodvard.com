#!/usr/bin/env bash

# Werte aus dem jeweiligen App-Skript.
declare app_id app_name app_cores app_memory app_disk app_port app_compose app_first_step

ns_fail() {
  printf 'Fehler: %s\n' "$*" >&2
  exit 1
}

ns_check_host() {
  (( EUID == 0 )) || ns_fail 'Starte den Installer als root in der Shell des Proxmox-Knotens.'
  local command
  for command in pct pvesm pveam pvesh dpkg curl; do
    command -v "$command" >/dev/null || ns_fail "Proxmox-Voraussetzung fehlt: $command."
  done
  [[ -r /etc/pve/.version ]] || ns_fail 'Kein Proxmox-VE-Knoten erkannt.'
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
docker compose up -d --wait --wait-timeout 180
INSTALL
  )
  ns_run pct exec "$NS_CTID" -- bash -c "$command" nodvard-install "$app_id" "$app_compose" \
    "${app_init:-}" "$1" "$NS_HOSTNAME"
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
    --onboot 1 --start 0 || ns_fail "Container $NS_CTID konnte nicht angelegt werden."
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
