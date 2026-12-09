#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
mkdir "$scratch/bin"
for command in curl pct pvesm pveam pvesh dpkg sleep flock vzdump docker; do
  cp -- "$root/tests/proxmox-attrappe.sh" "$scratch/bin/$command"
  chmod +x "$scratch/bin/$command"
done

export PATH="$scratch/bin:$PATH"
export NS_TEST_TMP="$scratch"
export NS_TEST_LOG="$scratch/commands"
export NS_TEST_PVE_VERSION="$scratch/pve-version"
touch -- "$NS_TEST_PVE_VERSION"
export NS_TEST_ARCH=amd64

lib_hash=$(sha256sum -- "$root/lib/lxc.sh")
lib_hash=${lib_hash%% *}
grep -qF '(( EUID == 0 ))' "$root/lib/lxc.sh"
grep -qF '/etc/pve/.version' "$root/lib/lxc.sh"
# Für die Attrappen werden nur die beiden Merkmale des Hosts ersetzt.
sed -e 's/(( EUID == 0 ))/(( \${NS_TEST_EUID:-0} == 0 ))/' \
  -e 's|/etc/pve/\.version|$NS_TEST_PVE_VERSION|' \
  -e 's|/run/nodvard-ct-|$NS_TEST_TMP/nodvard-ct-|' \
  "$root/lib/lxc.sh" > "$scratch/lxc.sh"
fixture_hash=$(sha256sum -- "$scratch/lxc.sh")
fixture_hash=${fixture_hash%% *}

out="$scratch/stdout"
err="$scratch/stderr"
cases=0

fail() {
  printf 'Test fehlgeschlagen: %s\n' "$*" >&2
  cat "$out" "$err" "$NS_TEST_LOG" >&2
  exit 1
}

assert_has() {
  grep -Fq -- "$2" "$1" || fail "Erwartet in ${1##*/}: $2"
}

assert_lacks() {
  if grep -Fq -- "$2" "$1"; then
    fail "Unerwartet in ${1##*/}: $2"
  fi
}

run_app() {
  local script=$1
  shift
  : > "$NS_TEST_LOG"
  env NS_TEST_LIB="$scratch/lxc.sh" NS_DRY_RUN=1 NS_REMOVE_ON_ERROR=0 \
    NS_IP= NS_GATEWAY= NS_DNS= NS_LXC_LIB= NS_CTID=123 NS_HOSTNAME='test-app.lan' NS_TEMPLATE_STORAGE=local NS_STORAGE=local-lvm \
    NS_QBITTORRENT_WEBUI_PORT= NS_MINECRAFT_EULA=true \
    NS_CORES=2 NS_MEMORY=2048 NS_DISK=16 NS_BRIDGE=vmbr0 "$@" \
    bash "$script" </dev/null >"$out" 2>"$err"
}

expect_error() {
  local script=$1 message=$2
  shift 2
  if run_app "$script" "$@"; then
    fail "Fehler erwartet: $message"
  fi
  assert_has "$err" "$message"
  cases=$((cases + 1))
}

for script in "$root"/ct/*.sh; do
  assert_has "$script" "$lib_hash"
  # Die unveränderte App prüft die unveränderte Bibliothek.
  expect_error "$script" 'NS_DRY_RUN muss 0 oder 1 sein' NS_TEST_LIB="$root/lib/lxc.sh" NS_DRY_RUN=2
  [[ $(cat "$NS_TEST_LOG") == 'curl -q' ]] || fail 'Unerwartete Zugriffe beim Laden der Bibliothek'

  app=${script##*/}
  app=${app%.sh}
  fixture="$scratch/$app.sh"
  sed "s/$lib_hash/$fixture_hash/" "$script" > "$fixture"
  run_app "$fixture" || fail "Trockenlauf für $app"
  actual=$(sed -n 's/^Würde ausführen: \([^ ]* [^ ]*\).*$/\1/p' "$out")
  expected=$'pveam update\npveam download\npct create\npct start\npct exec\npct exec'
  [[ $actual == "$expected" ]] || fail "Befehlsfolge für $app"
  assert_has "$out" 'pct create 123 local:vztmpl/debian-13-standard_13.0-10_amd64.tar.zst'
  assert_has "$out" '--hostname test-app.lan --unprivileged 1'
  assert_has "$out" '--features nesting=1'
  assert_has "$out" 'keyctl=1'
  assert_has "$out" '--cores 2 --memory 2048 --rootfs local-lvm:16'
  assert_has "$out" 'ip=dhcp'
  assert_has "$out" '--onboot 1 --start 0'
  assert_has "$out" 'pct exec 123 -- ip -4 -o addr show dev eth0 scope global'
  assert_has "$out" 'pct exec 123 -- bash -c'
  assert_has "$out" "nodvard-install $app"
  assert_has "$out" 'TMPDIR=/tmp LC_ALL=C.UTF-8'
  assert_has "$out" 'Trockenlauf beendet'
  for mutation in 'pveam update' 'pveam download' 'pct create' 'pct start' 'pct exec' 'pct destroy'; do
    assert_lacks "$NS_TEST_LOG" "$mutation"
  done
  cases=$((cases + 1))
done

fixture="$scratch/pihole.sh"
cat > "$scratch/falsch.sh" <<'SKRIPT'
touch -- "$NS_TEST_TMP/fremder-code"
SKRIPT
expect_error "$root/ct/pihole.sh" 'SHA-256-Prüfsumme' NS_TEST_LIB="$scratch/falsch.sh"
[[ $(cat "$NS_TEST_LOG") == 'curl -q' && ! -e "$scratch/fremder-code" ]] ||
  fail 'Falsche Prüfsumme muss vor dem Laden abbrechen'

expect_error "$fixture" 'als root' NS_TEST_EUID=1000
expect_error "$fixture" 'Kein Proxmox-VE-Knoten' NS_TEST_PVE_VERSION="$scratch/fehlt"
expect_error "$fixture" 'erreicht den Debian-Paketserver nicht' NS_TEST_OFFLINE=1
expect_error "$fixture" 'Setze NS_HOSTNAME' NS_HOSTNAME=
expect_error "$fixture" 'mindestens 100' NS_CTID=099
expect_error "$fixture" 'RFC 1123' NS_HOSTNAME='test..lan'
expect_error "$fixture" 'RFC 1123' NS_HOSTNAME='test.lan.'
expect_error "$fixture" 'positive ganze Zahlen' NS_MEMORY=0
expect_error "$fixture" 'Netzwerkbrücke ist ungültig' NS_BRIDGE='vmbr0,firewall=0'
expect_error "$fixture" "Vorlagenspeicher 'fremd'" NS_TEMPLATE_STORAGE=fremd
expect_error "$fixture" "Containerspeicher 'offline'" NS_STORAGE=offline
expect_error "$fixture" 'ist bereits belegt' NS_TEST_OCCUPIED=1
expect_error "$fixture" 'Keine Debian-13-Standardvorlage' NS_TEST_ARCH=riscv64
assert_lacks "$NS_TEST_LOG" 'pct create'

# shellcheck source=../lib/lxc.sh
source "$root/lib/lxc.sh"
[[ $(ns_next_id) == 237 ]] || fail 'Nächste freie CT-ID als JSON-String'
[[ $(NS_TEST_NEXT_ID=573 ns_next_id) == 573 ]] || fail 'Nächste freie CT-ID als JSON-Zahl'
if NS_TEST_NEXT_ID='{"error":123}' ns_next_id; then
  fail 'Ungültige Antwort von pvesh wurde angenommen'
fi
cases=$((cases + 1))

run_app "$fixture" NS_TEST_ARCH=arm64 NS_TEST_CACHED=1 || fail 'ARM64-Trockenlauf'
assert_has "$out" 'pct create 123 local:vztmpl/debian-13-standard_13.0-10_arm64.tar.zst'
assert_lacks "$out" 'pveam download'
cases=$((cases + 1))

assert_guest_modes() {
  local etc=$1 mode=$2 file
  for file in resolv.conf hosts hostname; do
    [[ -f $etc/$file ]] || fail "Gastdatei fehlt: $file"
    # Git Bash auf NTFS bildet die Linux-Dateimodi nicht zuverlässig ab.
    if [[ $OSTYPE != cygwin && $OSTYPE != msys* && $(stat -c %a -- "$etc/$file") != "$mode" ]]; then
      fail "Erwarteter Gastdateimodus für $file: $mode"
    fi
  done
}

# Die ursprünglichen direkten pct-Aufrufe erben die Maske des Starters.
mkdir -- "$scratch/alte-proxmox-dateien"
(
  umask 077
  export NS_TEST_TMP="$scratch/alte-proxmox-dateien"
  pct create 123
  pct start 123
)
[[ $(cat "$scratch/alte-proxmox-dateien/pct-umask") == $'create 0077\nstart 0077' ]] ||
  fail 'Direkte pct-Aufrufe müssen die Starter-umask erben'
assert_guest_modes "$scratch/alte-proxmox-dateien/gast-etc" 600
cases=$((cases + 1))

(umask 077; run_app "$fixture" NS_DRY_RUN=0) || fail 'Simulierte Installation mit Starter-umask'
[[ $(cat "$scratch/pct-umask") == $'create 0022\nstart 0022\ninstall 0077' ]] ||
  fail 'Die umask 022 muss auf pct create und pct start begrenzt bleiben'
assert_guest_modes "$scratch/gast-etc" 644
assert_has "$NS_TEST_LOG" 'pct start'
bash -n "$scratch/install" || fail 'Bash-Syntax des Installationsbefehls im Container'
assert_has "$scratch/install" 'docker compose --env-file "$env_file" --project-directory "$PWD" -f "$PWD/compose.yml" up -d --wait'
assert_has "$scratch/install" 'unset COMPOSE_FILE'
assert_has "$scratch/compose.yml" '    restart: unless-stopped'
assert_has "$scratch/compose.yml" '"53:53/tcp"'
assert_has "$scratch/compose.yml" '"53:53/udp"'
assert_has "$scratch/app" 'pihole'
assert_has "$out" 'http://192.0.2.10:80/admin/'
assert_has "$out" 'pct enter 123'
assert_has "$out" '/opt/pihole'
assert_lacks "$NS_TEST_LOG" 'pct destroy'
cases=$((cases + 1))

# Führe den Anfang des echten Gastbefehls mit verzögertem DNS und ohne DNS aus.
sed -e '/^systemctl /,$d' \
  -e 's|/etc/\([a-z.]*\)|"$NS_TEST_TMP/gast-etc/\1"|g' \
  "$scratch/install" > "$scratch/pakete.sh"
mkdir "$scratch/gast"
for command in timeout runuser sleep apt-get; do
  cp -- "$root/tests/proxmox-attrappe.sh" "$scratch/gast/$command"
  chmod +x "$scratch/gast/$command"
done
: > "$NS_TEST_LOG"
chmod 0600 -- "$scratch/gast-etc/"{resolv.conf,hosts,hostname}
PATH="$scratch/gast:$PATH" bash "$scratch/pakete.sh" >"$out" 2>"$err" || fail 'Verzögerte DNS-Auflösung'
assert_guest_modes "$scratch/gast-etc" 644
expected=$'timeout 60s\nrunuser -u\nsleep 2\nrunuser -u\napt-get -o\napt-get -o'
[[ $(cat "$NS_TEST_LOG") == "$expected" ]] || fail 'DNS muss vor beiden APT-Aufrufen funktionieren'
assert_has "$scratch/apt" 'update'
assert_has "$scratch/apt" 'install -y ca-certificates curl docker.io docker-compose'
cases=$((cases + 1))

: > "$NS_TEST_LOG"
if PATH="$scratch/gast:$PATH" NS_TEST_DNS_OFFLINE=1 bash "$scratch/pakete.sh" >"$out" 2>"$err"; then
  fail 'DNS-Zeitüberschreitung muss abbrechen'
fi
assert_has "$err" 'deb.debian.org innerhalb von 60 Sekunden'
assert_lacks "$NS_TEST_LOG" 'apt-get'
cases=$((cases + 1))

expect_error "$fixture" 'konnte nicht installiert' NS_DRY_RUN=0 NS_REMOVE_ON_ERROR=1 NS_TEST_INSTALL_FAILS=1
[[ $(tail -n 2 "$NS_TEST_LOG") == $'pct stop\npct destroy' ]] || fail 'Aufräumen bei Installationsfehler'
assert_has "$err" 'wurde entfernt'

expect_error "$fixture" 'bleibt zur Fehlersuche erhalten' NS_DRY_RUN=0 NS_TEST_INSTALL_FAILS=1
assert_lacks "$NS_TEST_LOG" 'pct destroy'
expect_error "$fixture" 'konnte nicht angelegt werden' NS_DRY_RUN=0 NS_REMOVE_ON_ERROR=1 NS_TEST_CREATE_FAILS=1
assert_lacks "$NS_TEST_LOG" 'pct destroy'

run_app "$fixture" NS_IP=192.0.2.10/24 NS_GATEWAY=192.0.2.1 NS_DNS=198.51.100.53 ||
  fail 'Statische IPv4 mit DNS'
assert_has "$out" 'ip=192.0.2.10/24\,gw=192.0.2.1'
assert_has "$out" '--nameserver 198.51.100.53'
assert_lacks "$out" 'ip=dhcp'
cases=$((cases + 1))

run_app "$fixture" NS_IP=192.0.2.10/31 NS_GATEWAY=192.0.2.11 || fail 'Punkt-zu-Punkt-Subnetz'
assert_lacks "$out" '--nameserver'
cases=$((cases + 1))

run_app "$fixture" NS_DRY_RUN=0 NS_IP=192.0.2.10/24 NS_GATEWAY=192.0.2.1 ||
  fail 'Installation mit fester IPv4 und passender Gastadresse'
assert_has "$out" 'http://192.0.2.10:80/admin/'
cases=$((cases + 1))

expect_error "$fixture" 'keine IPv4-Adresse (192.0.2.11/24)' NS_DRY_RUN=0 \
  NS_IP=192.0.2.11/24 NS_GATEWAY=192.0.2.1
assert_lacks "$NS_TEST_LOG" 'pct destroy'

expect_error "$fixture" 'setzen NS_IP voraus' NS_GATEWAY=192.0.2.1
expect_error "$fixture" 'setzen NS_IP voraus' NS_DNS=192.0.2.53
for ip in 192.0.2.10 192.0.2.10/0 192.0.2.10/32 192.0.2.10/99 \
    192.000.2.10/24 192.0.256.10/24 224.0.2.10/24 127.0.0.2/24 \
    '192.0.2.10/24,firewall=0' $'192.0.2.10/24\n' 2001:db8::1/64; do
  expect_error "$fixture" 'NS_IP muss eine IPv4-Adresse' NS_IP="$ip" NS_GATEWAY=192.0.2.1
  assert_lacks "$NS_TEST_LOG" 'pct create'
done
expect_error "$fixture" 'NS_GATEWAY muss eine gültige IPv4-Adresse' NS_IP=192.0.2.10/24
expect_error "$fixture" 'NS_GATEWAY muss eine gültige IPv4-Adresse' \
  NS_IP=192.0.2.10/24 NS_GATEWAY='192.0.2.1,type=veth'
for gateway in 192.0.2.10 192.0.3.1; do
  expect_error "$fixture" 'andere Adresse im selben Subnetz' NS_IP=192.0.2.10/24 NS_GATEWAY="$gateway"
done
for address in 192.0.2.0 192.0.2.255; do
  expect_error "$fixture" 'Hostadressen im Subnetz' NS_IP="$address/24" NS_GATEWAY=192.0.2.1
  expect_error "$fixture" 'Hostadressen im Subnetz' NS_IP=192.0.2.10/24 NS_GATEWAY="$address"
done
expect_error "$fixture" 'NS_DNS muss eine gültige IPv4-Adresse' \
  NS_IP=192.0.2.10/24 NS_GATEWAY=192.0.2.1 NS_DNS='192.0.2.53 192.0.2.54'
assert_lacks "$NS_TEST_LOG" 'pct create'

run_app "$root/ct/pihole.sh" NS_LXC_LIB="$root/lib/lxc.sh" NS_DRY_RUN=2 &&
  fail 'Testlauf mit echtem Hash und lokaler Bibliothek muss bei NS_DRY_RUN abbrechen'
assert_has "$err" 'NS_DRY_RUN muss 0 oder 1 sein'
[[ ! -s $NS_TEST_LOG ]] || fail 'Lokale Bibliothek hat Netzwerkzugriff ausgelöst'
expect_error "$root/ct/pihole.sh" 'SHA-256-Prüfsumme' NS_LXC_LIB="$scratch/falsch.sh"
[[ ! -s $NS_TEST_LOG && ! -e "$scratch/fremder-code" ]] || fail 'Falsche lokale Bibliothek'
cases=$((cases + 1))

for app in homepage paperless-ngx nextcloud grafana prometheus mosquitto node-red qbittorrent kopia postgres mariadb traefik; do
  run_app "$scratch/$app.sh" NS_DRY_RUN=0 || fail "Simulierte Installation für $app"
  [[ -s "$scratch/setup" ]] || fail "Fehlender Einrichtungsschritt für $app"
  bash -n "$scratch/setup" || fail "Bash-Syntax der Einrichtung für $app"
  assert_has "$scratch/address" '192.0.2.10'
  assert_has "$scratch/hostname" 'test-app.lan'
  cases=$((cases + 1))
done

expect_error "$scratch/minecraft.sh" 'NS_MINECRAFT_EULA=true' NS_MINECRAFT_EULA=
[[ ! -s $NS_TEST_LOG ]] || fail 'Der Abbruch wegen der EULA muss vor dem Laden der Bibliothek erfolgen'
expect_error "$scratch/minecraft.sh" 'NS_MINECRAFT_EULA=true' NS_MINECRAFT_EULA=TRUE
[[ ! -s $NS_TEST_LOG ]] || fail 'Die EULA verlangt die ausdrücklich gesetzte Zeichenfolge true'

run_app "$scratch/qbittorrent.sh" NS_DRY_RUN=0 NS_QBITTORRENT_WEBUI_PORT=9080 || fail 'Eigener qBittorrent-Webport'
assert_has "$scratch/compose.yml" '"9080:9080"'
assert_has "$scratch/compose.yml" 'WEBUI_PORT: "9080"'
assert_has "$out" 'http://192.0.2.10:9080/'
cases=$((cases + 1))
for port in 0 08080 6881 65536 '8080:8080'; do
  expect_error "$scratch/qbittorrent.sh" 'NS_QBITTORRENT_WEBUI_PORT muss' NS_QBITTORRENT_WEBUI_PORT="$port"
  [[ ! -s $NS_TEST_LOG ]] || fail 'Ein ungültiger Webport muss vor dem Laden der Bibliothek abbrechen'
done

run_app "$scratch/traefik.sh" NS_DRY_RUN=0 || fail 'Traefik-Installation'
assert_has "$scratch/compose.yml" '--entrypoints.dashboard.address=127.0.0.1:8080'
assert_lacks "$scratch/compose.yml" 'api.insecure'
assert_has "$out" 'http://127.0.0.1:8080/dashboard/'
cases=$((cases + 1))

# Nextcloud schreibt TRUSTED_DOMAINS in Anführungszeichen in die .env. Die Prüfung beim Update muss das annehmen.
assert_has "$root/ct/nextcloud.sh" "TRUSTED_DOMAINS='%s %s'"
env_probe=$(mktemp -d)
(
  cd "$env_probe" || exit 1
  eval "$(sed -n '/^pruefe_env() {/,/^}/p' "$root/lib/lxc.sh")"
  printf "DB_PASSWORD=%s\nADMIN_PASSWORD=%s\nTRUSTED_DOMAINS='%s %s'\n" abc def 192.0.2.10 test-app.lan > .env
  pruefe_env .env 'DB_PASSWORD ADMIN_PASSWORD TRUSTED_DOMAINS' > /dev/null
) || fail 'Update-Prüfung lehnt die .env von Nextcloud ab'
printf "TRUSTED_DOMAINS='a;b'\n" > "$env_probe/.env"
(
  cd "$env_probe" || exit 1
  eval "$(sed -n '/^pruefe_env() {/,/^}/p' "$root/lib/lxc.sh")"
  pruefe_env .env 'TRUSTED_DOMAINS' > /dev/null 2>&1
) && fail 'Update-Prüfung muss Sonderzeichen in TRUSTED_DOMAINS ablehnen'
rm -rf "$env_probe"
cases=$((cases + 1))

mkdir -p "$scratch/opt/pihole"
compose="$scratch/opt/pihole/compose.yml"
run_app "$fixture" NS_DRY_RUN=0 || fail 'Pi-hole-Compose für Wartungsfälle'
sed 's|pihole/pihole:2026.11.0[^ ]*|pihole/pihole:2026.10.0 # bisher|' "$scratch/compose.yml" > "$scratch/compose-alt.yml"
cp "$scratch/compose-alt.yml" "$compose"
wartung=(NS_DRY_RUN=0 NS_TEST_WARTUNG=ok)

expect_error "$fixture" 'gültige CT-ID' "${wartung[@]}" NS_AKTION=update NS_CTID=
expect_error "$fixture" 'gültige CT-ID' "${wartung[@]}" NS_AKTION=update NS_CTID=099
expect_error "$fixture" 'nicht gefunden' "${wartung[@]}" NS_AKTION=update NS_TEST_WARTUNG=unbekannt
expect_error "$fixture" 'muss installieren' "${wartung[@]}" NS_AKTION=andere
expect_error "$fixture" 'NS_BACKUP_STORAGE' "${wartung[@]}" NS_AKTION=sichern NS_BACKUP_STORAGE=
assert_lacks "$NS_TEST_LOG" 'vzdump '
expect_error "$fixture" 'genauen CT-ID' "${wartung[@]}" NS_AKTION=entfernen NS_BESTAETIGEN=124
assert_lacks "$NS_TEST_LOG" 'pct stop'
assert_lacks "$NS_TEST_LOG" 'pct destroy'

sed 's@pihole/pihole@nginx/nginx@' "$scratch/compose-alt.yml" > "$compose"
for action in update sichern entfernen; do
  expect_error "$fixture" 'passen nicht zum Nodvard-Skript' "${wartung[@]}" NS_AKTION="$action" NS_BESTAETIGEN=123 NS_BACKUP_STORAGE=backup-test
  assert_lacks "$NS_TEST_LOG" 'pct snapshot'
  assert_lacks "$NS_TEST_LOG" 'vzdump '
  assert_lacks "$NS_TEST_LOG" 'pct destroy'
done
mv "$compose" "$scratch/compose-fremd.yml"
expect_error "$fixture" 'compose.yml fehlt' "${wartung[@]}" NS_AKTION=update
assert_lacks "$NS_TEST_LOG" 'pct snapshot'
cp "$scratch/compose-alt.yml" "$compose"

run_app "$fixture" "${wartung[@]}" NS_AKTION=update || fail 'Update mit Snapshot'
assert_has "$NS_TEST_LOG" 'pct snapshot'
assert_has "$NS_TEST_LOG" 'gast update'
assert_has "$NS_TEST_LOG" 'docker compose'
assert_has "$NS_TEST_LOG" 'curl -q'
diff -u "$scratch/compose.yml" "$compose" || fail 'Update muss die geprüfte Vorlage verwenden'
assert_has "$compose" '2026.11.0@sha256:'
assert_lacks "$compose" '# bisher'
cases=$((cases + 1))

cp "$scratch/compose-alt.yml" "$compose"
run_app "$fixture" "${wartung[@]}" NS_AKTION=update NS_TEST_WARTUNG=kein_snapshot || fail 'Update auf Speicher ohne Snapshots'
assert_has "$err" 'ohne neuen Snapshot'
assert_has "$compose" '2026.11.0@sha256:'
assert_lacks "$compose" '# bisher'
cases=$((cases + 1))

printf '\n# Lokale Ergänzung\nname: anderes-projekt\n' >> "$compose"
printf 'BEISPIEL_UMGEBUNG=abweichend\n' > "$scratch/opt/pihole/.env"
run_app "$fixture" "${wartung[@]}" NS_AKTION=update COMPOSE_PROFILES=test ||
  fail 'Update mit lokaler, nicht freigegebener Compose-Einstellung'
diff -u "$scratch/compose.yml" "$compose" || fail 'Lokale Compose-Einstellungen übernommen'
assert_lacks "$NS_TEST_LOG" '--env-file .env'
assert_has "$NS_TEST_LOG" '--env-file /dev/null'
expect_error "$fixture" 'effektiven Images passen nicht' "${wartung[@]}" NS_AKTION=update NS_TEST_WARTUNG=digest_fehler
assert_lacks "$NS_TEST_LOG" ' pull'
assert_lacks "$NS_TEST_LOG" ' up -d'
cases=$((cases + 1))

cp "$scratch/compose-alt.yml" "$compose"
expect_error "$fixture" 'Snapshot konnte nicht angelegt' "${wartung[@]}" NS_AKTION=update NS_TEST_WARTUNG=snapshot_fehler
assert_lacks "$NS_TEST_LOG" 'gast update'
expect_error "$fixture" 'pct rollback 123 nodvard-' "${wartung[@]}" NS_AKTION=update NS_TEST_WARTUNG=pull_fehler
cmp "$scratch/compose-alt.yml" "$compose" || fail 'Fehler beim Pull darf die Compose-Datei nicht ändern'
expect_error "$fixture" 'Dienst antwortet nach' "${wartung[@]}" NS_AKTION=update NS_TEST_WARTUNG=dienst_fehler
assert_has "$err" 'pct rollback 123 nodvard-'

run_app "$fixture" "${wartung[@]}" NS_AKTION=sichern NS_BACKUP_STORAGE=backup-test || fail 'Backup'
assert_has "$NS_TEST_LOG" 'vzdump 123'
expect_error "$fixture" 'Nodvard-Kennung' "${wartung[@]}" NS_AKTION=entfernen NS_TEST_STATUS=stopped NS_BESTAETIGEN=123
run_app "$fixture" "${wartung[@]}" NS_AKTION=sichern NS_BACKUP_STORAGE=backup-test NS_TEST_STATUS=stopped NS_TEST_TAGS='test;nodvard-pihole' || fail 'Backup bei gestopptem CT'
run_app "$fixture" "${wartung[@]}" NS_AKTION=entfernen NS_BESTAETIGEN=123 || fail 'Entfernen mit Bestätigung'
[[ $(tail -n 2 "$NS_TEST_LOG") == $'pct stop\npct destroy' ]] || fail 'CT muss vor dem Löschen gestoppt werden'
run_app "$fixture" "${wartung[@]}" NS_AKTION=entfernen NS_BESTAETIGEN=123 NS_DRY_RUN=1 || fail 'Trockenlauf für Entfernen'
assert_lacks "$NS_TEST_LOG" 'pct destroy'
assert_has "$out" 'pct destroy 123 --purge 1'
cases=$((cases + 4))

printf '%s Testfälle bestanden.\n' "$cases"
