#!/usr/bin/env bash
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C

public_key='-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAf7Qlh+Dseja7mv2hr0KNZN7YP9BUet5L+Y6V+wH9tWM=
-----END PUBLIC KEY-----'
policy=/etc/nodvard-scripts/minimum-release
state=/var/lib/nodvard-scripts
origin=https://raw.githubusercontent.com/Nodvard/Nodvard.com

fail() { printf 'Nodvard Scripts: %s\n' "$*" >&2; exit 1; }

[[ $public_key == '-----BEGIN PUBLIC KEY-----'* ]] || fail 'Kein Freigabeschlüssel hinterlegt.'
[[ $# == 1 || $# == 2 ]] || fail 'Aufruf: bash start.sh <id> [install|update|sichern|entfernen]'
id=$1
action=${2:-install}
[[ $id =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]] || fail 'Ungültige Skript-ID.'
case $action in install|installieren) action=install ;; update|sichern|entfernen) ;; *) fail 'Unbekannte Aktion.' ;; esac
[[ ${NS_RELEASE_COMMIT:-} =~ ^[a-f0-9]{40}$ ]] || fail 'Ein vollständiger Release-Commit ist erforderlich.'
[[ ${NS_DRY_RUN:-0} =~ ^[01]$ ]] || fail 'NS_DRY_RUN muss 0 oder 1 sein.'
[[ $EUID == 0 ]] || fail 'Der Starter benötigt eine Root-Shell.'
[[ -f $policy && ! -L $policy && ! -L ${policy%/*} ]] \
  || fail 'Der unabhängig verteilte Release-Mindeststand fehlt.'
for path in "${policy%/*}" "$policy"; do
  read -r owner mode < <(stat -c '%u %a' -- "$path")
  [[ $owner == 0 && $mode =~ ^[0-7]{3,4}$ ]] && (( !(8#$mode & 022) )) \
    || fail 'Unsichere Datei für den Release-Mindeststand.'
done
minimum_release=$(< "$policy")
[[ $minimum_release =~ ^[1-9][0-9]{0,8}$ ]] || fail 'Ungültiger Release-Mindeststand.'

tmp=$(mktemp -d /tmp/nodvard-start.XXXXXXXX) || fail 'Temporäres Verzeichnis konnte nicht angelegt werden.'
cleanup() { rm -rf -- "$tmp"; }
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
cd -- "$tmp"
base="$origin/$NS_RELEASE_COMMIT/scripts"

download() {
  curl -q --fail --silent --show-error --location --max-redirs 5 \
    --proto '=https' --proto-redir '=https' --tlsv1.2 \
    --connect-timeout 10 --max-time 60 --max-filesize "$3" --output "$2" -- "$1" \
    || fail "Download fehlgeschlagen: $2"
}

download "$base/manifest.json" manifest.json 1048576
download "$base/manifest.json.sig" manifest.sig 64
printf '%s\n' "$public_key" > public.pem
key_der=$(openssl pkey -pubin -in public.pem -outform DER 2>/dev/null | od -An -v -tx1 | tr -d ' \n') \
  || fail 'Der öffentliche Freigabeschlüssel ist ungültig.'
[[ $key_der =~ ^302a300506032b6570032100[0-9a-f]{64}$ ]] \
  || fail 'Ein öffentlicher Ed25519-Schlüssel ist erforderlich.'
[[ $(wc -c < manifest.sig) == 64 ]] && \
  openssl pkeyutl -verify -pubin -inkey public.pem -rawin -in manifest.json -sigfile manifest.sig >/dev/null 2>&1 \
  || fail 'Die Ed25519-Signatur fehlt oder ist ungültig.'

python3 -I -X utf8 - "$id" "$action" "$minimum_release" > selected <<'PY' || exit 1
import json
import re
import sys
import time
from pathlib import Path

def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Doppelte Manifestfelder.')
    return result

try:
    data = json.loads(Path('manifest.json').read_bytes(), object_pairs_hook=unique)
    sid, action, minimum = sys.argv[1:]
    release = data['release']
    issued = data['issued']
    expires = data['expires']
    if data['schema'] != 2 or type(release) is not int or not int(minimum) <= release <= 999999999:
        raise ValueError('Ungültige oder zu alte Release-Nummer.')
    now = time.time()
    if (type(issued) is not int or type(expires) is not int or issued <= 0
            or issued > now + 86400 or not 0 < expires - issued <= 30 * 86400):
        raise ValueError('Ungültiger Freigabezeitraum.')
    if expires <= now:
        raise ValueError('Die Freigabe ist abgelaufen.')
    entry = data['entries'][sid]
    kind = entry['kind']
    if kind not in ('lxc', 'compose') or (kind != 'lxc' and action != 'install'):
        raise ValueError('Aktion für diesen Eintrag nicht verfügbar.')
    artifact = entry['sha256']
    library = data['lxc_sha256']
    if any(not re.fullmatch(r'[0-9a-f]{64}', value) for value in (artifact, library)):
        raise ValueError('Ungültige Prüfsumme im Manifest.')
    if kind == 'compose':
        images = set(entry['images'].values())
        if not images or any(not re.fullmatch(r'[a-z0-9][a-z0-9._/-]*:[A-Za-z0-9_.-]+@sha256:[a-f0-9]{64}', pin)
                             for pin in images):
            raise ValueError('Ungültiges Compose-Image-Inventar im Manifest.')
        Path('images').write_bytes(('\n'.join(sorted(images)) + '\n').encode('ascii'))
    sys.stdout.buffer.write(f'{release} {expires} {kind} {artifact} {library}\n'.encode('ascii'))
except KeyError:
    sys.exit('Nodvard Scripts: Kein freigegebener Eintrag oder unvollständiges Manifest.')
except (OSError, TypeError, ValueError) as error:
    sys.exit(f'Nodvard Scripts: Ungültiges Manifest. {error}')
PY
read -r release expires kind artifact_hash library_hash < selected

case $kind in
  lxc) download "$base/ct/$id.sh" installer.sh 1048576 ;;
  compose) download "$base/release/$id.yml" compose.yml 1048576 ;;
esac
download "$base/lib/lxc.sh" lxc.sh 1048576
artifact=installer.sh
[[ $kind != compose ]] || artifact=compose.yml
pruefe_hash() {
  local summe
  summe=$(sha256sum -- "$1") || fail "SHA-256-Prüfung fehlgeschlagen: $1"
  [[ ${summe%% *} == "$2" ]] || fail "SHA-256-Prüfung fehlgeschlagen: $1"
}
pruefe_hash "$artifact" "$artifact_hash"
pruefe_hash lxc.sh "$library_hash"

# Der Lock schützt Lesen, Vergleich und atomare Aktualisierung gemeinsam.
mkdir -m 0700 -- "$state" 2>/dev/null || [[ -d $state ]] || fail 'Release-Speicher nicht verfügbar.'
[[ ! -L $state && $(stat -c '%u:%a' -- "$state") == 0:700 ]] || fail 'Unsicherer Release-Speicher.'
[[ ! -L $state/lock ]] || fail 'Ungültige Release-Sperre.'
exec 9>"$state/lock"
flock -x 9 || fail 'Release-Speicher konnte nicht gesperrt werden.'
[[ ! -L $state/accepted ]] || fail 'Ungültiger gespeicherter Release-Stand.'
read -r manifest_hash _ < <(sha256sum manifest.json)
if [[ -e $state/accepted ]]; then
  read -r highest previous extra < "$state/accepted" || fail 'Release-Stand konnte nicht gelesen werden.'
  [[ $highest =~ ^[1-9][0-9]{0,8}$ && $previous =~ ^[a-f0-9]{64}$ && -z $extra ]] \
    || fail 'Ungültiger gespeicherter Release-Stand.'
  (( release >= highest )) || fail 'Älterer Release-Stand abgelehnt.'
  [[ $release != "$highest" || $manifest_hash == "$previous" ]] || fail 'Release-Nummer ist bereits anders belegt.'
fi
(( $(date +%s) < expires )) || fail 'Die Freigabe ist abgelaufen.'
file=$(mktemp "$state/.accepted.XXXXXXXX") || fail 'Release-Stand konnte nicht gespeichert werden.'
if ! printf '%s %s\n' "$release" "$manifest_hash" > "$file" || ! mv -fT -- "$file" "$state/accepted"; then
  rm -f -- "$file"
  fail 'Release-Stand konnte nicht gespeichert werden.'
fi
exec 9>&-

case $kind in
  lxc)
    [[ $action != install ]] || action=installieren
    export NS_LXC_LIB="$tmp/lxc.sh" NS_AKTION="$action"
    bash "$tmp/installer.sh"
    ;;
  compose)
    project="/opt/$id"
    if [[ ${NS_DRY_RUN:-0} == 1 ]]; then
      printf 'Würde Compose für %s unter %s starten.\n' "$id" "$project"
      cat "$tmp/compose.yml"
      exit 0
    fi
    mkdir -p -- "$project"
    [[ ! -L $project ]] || fail 'Ungültiges Compose-Projektverzeichnis.'
    compose() {
      env -i PATH="$PATH" HOME=/root docker compose --env-file /dev/null --project-name "$id" \
        --project-directory "$project" -f "$tmp/compose.yml" "$@"
    }
    compose config --images | sort -u > actual-images || fail 'Die Compose-Konfiguration ist ungültig.'
    cmp -s images actual-images || fail 'Die effektiven Images entsprechen nicht dem Release.'
    compose up -d
    ;;
esac
