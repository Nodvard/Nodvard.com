#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
mkdir -p "$scratch/bin" "$scratch/zustand"
export NS_TEST_PYTHON=${NS_TEST_PYTHON:-$(command -v python3)}
export NS_TEST_STATE="$scratch/zustand"
export PATH="$scratch/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
unset NS_IP NS_GATEWAY NS_DNS NS_QBITTORRENT_WEBUI_PORT

for command in pct pvesh pveversion curl timeout sleep flock; do
  cp "$root/tests/echttest-attrappe.sh" "$scratch/bin/$command"
  chmod +x "$scratch/bin/$command"
done
cat > "$scratch/bin/python3" <<'SH'
#!/usr/bin/env bash
exec "$NS_TEST_PYTHON" "$@"
SH
chmod +x "$scratch/bin/python3"
python3 -B - "$NS_TEST_STATE/bild.png" <<'PY'
import struct
import sys
import zlib
from pathlib import Path

def chunk(art, daten):
    return struct.pack('>I', len(daten)) + art + daten + struct.pack('>I', zlib.crc32(art + daten))

png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1280, 800, 8, 0, 0, 0, 0))
png += chunk(b'IDAT', zlib.compress(bytes(1281 * 800))) + chunk(b'IEND', b'')
Path(sys.argv[1]).write_bytes(png)
PY
# Eine vorhandene Host-Installation darf das PNG-Fallback des Tests nicht verändern.
cat > "$scratch/bin/cwebp" <<'SH'
#!/usr/bin/env bash
exit 1
SH
chmod +x "$scratch/bin/cwebp"
# Der Runner prüft weiterhin UID, Proxmox-Kennung, Katalog und die echten SHA-256-Werte.
mkdir "$scratch/scripts"
cp -r "$root/ct" "$root/lib" "$root/katalog.json" "$root/werkzeug" "$scratch/scripts/"
touch "$scratch/pve-version"
sed -e 's/(( EUID != 0 ))/(( 0 != 0 ))/' \
  -e 's|/etc/pve/\.version|$NS_TEST_STATE/../pve-version|' \
  -e 's|/run/lock/nodvard-echttest-198.lock|$NS_TEST_STATE/lock|' \
  "$root/werkzeug/echttest.sh" > "$scratch/scripts/werkzeug/echttest.sh"

anwendung="$scratch/scripts/werkzeug/echttest.sh"
git -C "$scratch" init -q
git -C "$scratch" config user.name Test
git -C "$scratch" config user.email test@example.invalid
git -C "$scratch" config core.autocrlf false
git -C "$scratch" add scripts
git -C "$scratch" commit -qm Werkzeug
basis=$(git -C "$scratch" rev-parse HEAD)
git -C "$scratch" update-ref refs/remotes/origin/main "$basis"
python3 -B - "$scratch/scripts" <<'PY'
import json
import sys
from pathlib import Path

scripts = Path(sys.argv[1])
katalog = json.loads((scripts / "katalog.json").read_bytes())
lokal = [e for e in katalog["skripte"] if e["skript"].startswith("/scripts/ct/")]
inventar = {"schema": 1, "lib_sha256": lokal[0]["lib_sha256"],
            "installer": {e["id"]: e["sha256"] for e in lokal}}
(scripts / "echttest-inventar.json").write_text(json.dumps(inventar), encoding="utf-8")
PY
git -C "$scratch" add scripts/echttest-inventar.json
git -C "$scratch" commit -qm Inventar
inventar=$(git -C "$scratch" rev-parse HEAD)
git -C "$scratch" update-ref refs/remotes/origin/web/fabrik "$inventar"
baum=$(git -C "$scratch" rev-parse "$basis^{tree}")
nicht_freigegeben=$(git -C "$scratch" commit-tree "$baum" -p "$basis" -m "Nicht im Fabrikzweig")

faelle=0
verweigert() {
  local meldung=$1 ausgabe
  shift
  : > "$NS_TEST_STATE/commands"
  if ausgabe=$(bash "$anwendung" "$@" 2>&1); then
    printf 'Unerwartet erlaubt: %s\n' "$ausgabe" >&2
    exit 1
  fi
  if ! grep -Fq -- "$meldung" <<< "$ausgabe"; then
    printf 'Erwartet: %s\nErhalten: %s\n' "$meldung" "$ausgabe" >&2
    exit 1
  fi
  ! grep -Eq '^(pct|pvesh|curl) ' "$NS_TEST_STATE/commands"
  faelle=$((faelle + 1))
}

verweigert 'origin/main' "$inventar" "$scratch/ergebnisse" pihole
git -C "$scratch" checkout -q --detach "$basis"
verweigert 'origin/web/fabrik' "$nicht_freigegeben" "$scratch/ergebnisse" pihole
printf '# Geänderte Arbeitskopie\n' >> "$anwendung"
verweigert 'Arbeitskopie' "$inventar" "$scratch/ergebnisse" pihole
git -C "$scratch" restore -- scripts/werkzeug/echttest.sh
git -C "$scratch" checkout -q --detach "$inventar"
printf '# Andere Installer-Bytes\n' >> "$scratch/scripts/ct/pihole.sh"
git -C "$scratch" commit -qam "Abweichende Installer-Bytes"
abweichend=$(git -C "$scratch" rev-parse HEAD)
git -C "$scratch" update-ref refs/remotes/origin/web/fabrik "$abweichend"
git -C "$scratch" checkout -q --detach "$basis"
verweigert 'passt nicht zum Echttest-Inventar' "$abweichend" "$scratch/ergebnisse" pihole
# Die Arbeitskopie des Installers geht weder in die Hashprüfung noch in den Testlauf ein.
printf '# Lokale Änderung\n' >> "$scratch/scripts/ct/pihole.sh"

pruefen() {
  local fall=$1 erwartet=$2 rc=0 ergebnis
  shift 2
  rm -f -- "$NS_TEST_STATE/ct" "$NS_TEST_STATE/reboot"
  : > "$NS_TEST_STATE/commands"
  if [[ $fall == belegt ]]; then
    printf 'hostname: anderer-dienst\n' > "$NS_TEST_STATE/ct"
  fi
  ergebnis=$(
    if [[ $fall == statisch ]]; then
      export NS_IP=10.0.0.2/24 NS_GATEWAY=10.0.0.1 NS_DNS=10.0.0.53
    fi
    if [[ $fall == webport ]]; then
      export NS_QBITTORRENT_WEBUI_PORT=9080
    fi
    NS_TEST_CASE="$fall" bash "$anwendung" "$inventar" "$scratch/ergebnisse" "$@"
  ) || rc=$?
  [[ $rc == "$erwartet" ]]
  python3 -B - "$ergebnis" "$fall" <<'PY'
import json
import hashlib
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
lauf = Path(sys.argv[1]).parent
case = sys.argv[2]
assert data["schema"] == 1 and data["ctid"] == 198
apps = data["apps"]
if case == "ok":
    assert [e["id"] for e in apps] == ["pihole", "mosquitto"]
    assert [(e["http"], e["http_nach_neustart"]) for e in apps] == [(302, 401), (200, 200)]
    assert all(e["bestanden"] and e["neustart"] and e["aufgeraeumt"] for e in apps)
    assert all(e["test_proxmox"] == "9.1.4" and e["zeitpunkt"].endswith("+00:00") for e in apps)
    assert all(e["ram_mib_leerlauf"] == 312 and e["platte_mib"] == 2070 for e in apps)
    assert all(e["ram_methode"] == "cgroup_anon_kernel" for e in apps)
    assert all(e["container_anzahl"] == 2 and e["lxc_anzahl"] == 1 for e in apps)
    assert all(e["sek_bis_bereit"] >= 0 and e["sek_nach_neustart"] >= 0 for e in apps)
    assert apps[0]["bild"] == "pihole.png" and apps[1]["bild"] is None
    assert apps[0]["bild_sha256"] == hashlib.sha256((lauf / "pihole.png").read_bytes()).hexdigest()
    assert apps[0]["version"] == "2026.11.0"
elif case == "statisch":
    assert len(apps) == 1 and apps[0]["bestanden"]
    assert apps[0]["ram_mib_leerlauf"] == 313
    assert apps[0]["ram_methode"] == "free_used"
elif case == "protokolle":
    kopia, postgres = apps
    assert all(e["bestanden"] and e["neustart"] and e["aufgeraeumt"] for e in apps)
    assert kopia["protokoll"] == "https" and (kopia["http"], kopia["http_nach_neustart"]) == (401, 401)
    assert postgres["protokoll"] == "tcp" and postgres["tcp"] and postgres["tcp_nach_neustart"]
    assert kopia["bild"] is None and postgres["bild"] is None
elif case == "webport":
    assert len(apps) == 1 and apps[0]["bestanden"]
    assert apps[0]["bild"] == "qbittorrent.png"
elif case in {"bild_timeout", "bild_fehler"}:
    app, = apps
    assert app["bestanden"] and app["neustart"] and app["aufgeraeumt"]
    assert app["bild"] is None and app["bild_sha256"] is None
    assert not list(lauf.glob("*png"))
else:
    assert len(apps) == 1 and not apps[0]["bestanden"]
    expected = dict(belegt="ct_id_nicht_verfuegbar", fremd="aufraeumen",
                    install="installation", http="http", http2="http_nach_neustart",
                    reboot="neustart", cleanup="aufraeumen", tcp2="tcp_nach_neustart")
    assert apps[0]["status"] == expected[case]
    assert apps[0]["aufgeraeumt"] == (case not in {"belegt", "fremd", "cleanup"})
    if case == "install":
        assert apps[0]["install_rc"] == 124
    if case == "tcp2":
        assert apps[0]["tcp"] and not apps[0]["tcp_nach_neustart"]
PY
  case "$fall" in
    ok)
      [[ $(grep -Ec '^foto ' "$NS_TEST_STATE/commands") == 1 ]]
      grep -Fxq 'foto http://127.0.0.1:80/admin/' "$NS_TEST_STATE/commands"
      [[ $(grep -Ec '^sleep 120$' "$NS_TEST_STATE/commands") == 2 ]]
      awk '/^curl .*192\.0\.2\.10:80/ && !http {http=NR}
           /^pct exec .*memory\.stat/ && !ram {ram=NR}
           /^foto / {foto=NR} /^pct pull / {pull=NR}
           /^pct reboot / && !reboot {reboot=NR}
           END {exit !(http && http < ram && ram < foto && foto < pull && pull < reboot)}' "$NS_TEST_STATE/commands"
      ;;
    webport) grep -Fxq 'foto http://127.0.0.1:9080/' "$NS_TEST_STATE/commands" ;;
    http) ! grep -Eq '^foto |^pct pull ' "$NS_TEST_STATE/commands" ;;
    bild_timeout) ! grep -Eq '^foto |^pct pull ' "$NS_TEST_STATE/commands" ;;
    bild_fehler) grep -Eq '^pct pull ' "$NS_TEST_STATE/commands" ;;
    belegt|fremd)
      [[ $(cat "$NS_TEST_STATE/ct") == 'hostname: anderer-dienst' ]]
      ! grep -Eq '^pct (stop|destroy|reboot) ' "$NS_TEST_STATE/commands"
      ;;
    cleanup) [[ -e "$NS_TEST_STATE/ct" ]] ;;
    *) [[ ! -e "$NS_TEST_STATE/ct" ]] ;;
  esac
  faelle=$((faelle + 1))
}

pruefen ok 0 pihole mosquitto
pruefen statisch 0 pihole
pruefen protokolle 0 kopia postgres
pruefen tcp2 1 postgres
pruefen webport 0 qbittorrent
pruefen bild_timeout 0 pihole
pruefen bild_fehler 0 pihole
for test in belegt fremd install http http2 reboot cleanup; do
  pruefen "$test" 1 pihole
done
: > "$NS_TEST_STATE/commands"
if bash "$anwendung" "$inventar" "$scratch/ergebnisse" ausgedacht; then
  exit 1
fi
! grep -Eq '^(pct|pvesh|curl) ' "$NS_TEST_STATE/commands"
faelle=$((faelle + 1))
printf '%s Echttest-Attrappenfaelle bestanden.\n' "$faelle"
