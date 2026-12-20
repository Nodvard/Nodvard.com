"""Erzeugt Katalog, Detailseiten, Generator, Doku und Sitemap auf Deutsch und Englisch.
Aufruf im Repository-Ordner: python tools/katalog_erzeugen.py
Es erscheinen getestete und ausdrücklich veröffentlichte Einträge."""
import argparse
import hashlib
import html
import json
import pathlib
import posixpath
import re
import shlex
import subprocess
import unicodedata
from datetime import date
from urllib.parse import urlencode, urlsplit
from app_daten_holen import aktualisieren as app_daten_holen, read_json
from logos_holen import OHNE_LOGO, aktualisieren as logos_holen
from scripts_daten import katalogschema, rss, validiere
from scripts_freigabe import COMMIT, freigaben
from scripts_einreichen import einreichen
from sitemap_bilder import bilder_eintragen

R = pathlib.Path(".").resolve()
CHANGED_PAGES = set()
DETAIL_PATHS = None
GIT_WURZEL = None
BASE = "https://nodvard.com/"
GITHUB_REPO = "https://github.com/Nodvard/Nodvard.com"
SCRIPT_REPO = GITHUB_REPO + "/commit/"
STARTER_README = GITHUB_REPO + "#starter-fingerabdruck"
STARTER_RELEASES = GITHUB_REPO + "/releases"
STARTER_PATH = "/usr/local/lib/nodvard-scripts/start.sh"
AKTIONEN = {
    "install": ("Installieren", "Install"),
    "update": ("Aktualisieren", "Update"),
    "sichern": ("Sichern", "Back up"),
    "entfernen": ("Entfernen", "Remove"),
}
WARTUNG = {
    "update": ("Erneuert die Compose-Datei aus dem freigegebenen Skript. Falls der Speicher Snapshots unterstützt, legt Proxmox vorher einen Snapshot an.",
               "Refreshes the Compose file from the approved script. If the storage supports snapshots, Proxmox takes a snapshot first."),
    "sichern": ("Erstellt mit vzdump eine Sicherung des CT im gewählten Proxmox-Speicher.",
                "Uses vzdump to back up the CT to the selected Proxmox storage."),
    "entfernen": ("Stoppt und löscht den CT nach Eingabe seiner ID im Terminal.",
                   "Stops and deletes the CT after you type its ID in the terminal."),
}
KATEGORIEN = {
    "netzwerk": ("Netzwerk", "Networking"), "sicherheit": ("Sicherheit", "Security"), "ueberwachung": ("Überwachung", "Monitoring"),
    "medien": ("Medien", "Media"), "smart-home": ("Smart Home", "Smart home"), "entwicklung": ("Entwicklung", "Development"),
    "dateien": ("Dateien", "Files"), "dokumente": ("Dokumente", "Documents"), "dashboards": ("Dashboards", "Dashboards"),
    "container": ("Container", "Containers"), "datenbanken": ("Datenbanken", "Databases"),
    "ki": ("KI", "AI"), "downloads": ("Downloads", "Downloads"), "backup": ("Backup", "Backup"),
    "spieleserver": ("Spieleserver", "Game servers"), "proxy": ("Proxy", "Proxy"),
    "nodvard": ("Nodvard", "Nodvard"),
}
KATEGORIE_GRUPPEN = (
    ("zugang", "Netzwerk und Zugang", "Networking and access", ("netzwerk", "proxy", "sicherheit")),
    ("betrieb", "Betrieb und Dashboards", "Monitoring and dashboards", ("ueberwachung", "dashboards")),
    ("unterhaltung", "Medien und Spiele", "Media and games", ("medien", "spieleserver")),
    ("smart-home", "Smart Home", "Smart home", ("smart-home",)),
    ("entwicklung-container", "Entwicklung und Container", "Development and containers", ("entwicklung", "container", "ki")),
    ("dateien-sicherungen", "Dateien und Sicherungen", "Files and backups", ("dateien", "dokumente", "downloads", "backup")),
    ("datenbanken", "Datenbanken", "Databases", ("datenbanken",)),
    ("nodvard", "Nodvard", "Nodvard", ("nodvard",)),
)
GRUPPEN = {slug: (de, en) for slug, de, en, _ in KATEGORIE_GRUPPEN}
GRUPPE_PRO_KATEGORIE = {key: slug for slug, _, _, keys in KATEGORIE_GRUPPEN for key in keys}
GRUPPEN_INTRO = {
    "zugang": ("DNS, Reverse Proxys und Zugangsdaten verwalten.", "Manage DNS, reverse proxies and credentials."),
    "betrieb": ("Dienste überwachen und Dashboards zusammenstellen.", "Monitor services and build dashboards."),
    "unterhaltung": ("Filme, Musik, Hörbücher und Spielwelten hosten.", "Host films, music, audiobooks and game worlds."),
    "smart-home": ("Geräte vernetzen und Abläufe im Zuhause automatisieren.", "Connect devices and automate tasks around your home."),
    "entwicklung-container": ("Git-Repositories, Compose-Stacks und lokale Modelle betreiben.", "Run Git repositories, Compose stacks and local models."),
    "dateien-sicherungen": ("Dateien abgleichen, Dokumente ablegen und Daten sichern.", "Sync files, archive documents and back up your data."),
    "datenbanken": ("Anwendungsdaten und Zeitreihen speichern.", "Store application data and time series."),
    "nodvard": ("Deck oder Dock auf eigener Hardware installieren.", "Install Deck or Dock on your own hardware."),
}
MONATE_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
TYPEN = {"lxc": ("LXC", "LXC"), "vm": ("VM", "VM"), "docker": ("Docker", "Docker"),
         "proxmox-werkzeug": ("Proxmox-Werkzeug", "Proxmox tool")}
HERKUNFT = {"nodvard": ("Geprüft von Nodvard", "Verified by Nodvard"), "community": ("Community", "Community")}
ABSCHNITTE = {"": ("Alle Skripte", "All scripts"), "kategorien.html": ("Kategorien", "Categories"),
              "generator.html": ("Generator", "Generator"), "docs/": ("Doku", "Docs"),
              "einreichen.html": ("Einreichen", "Submit")}
IPV4_OCTET = r"(?:0|[1-9][0-9]?|1[0-9]{2}|2[0-4][0-9]|25[0-5])"
IPV4 = rf"(?!127\.)(?:[1-9]|[1-9][0-9]|1[0-9]{{2}}|2[01][0-9]|22[0-3])(?:\.{IPV4_OCTET}){{3}}"
FELDER = (
    ("NS_CTID", "[1-9][0-9]{2,8}", "numeric", ("CT-ID", "CT ID"),
     ("Freie ID mit 3 bis 9 Ziffern, ab 100.", "Unused ID with 3 to 9 digits, starting at 100.")),
    ("NS_HOSTNAME", r"(?=.{1,253}$)[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?)*",
     "text", ("Hostname", "Hostname"),
     ("Bis zu 253 Zeichen, pro Namensabschnitt bis zu 63. Buchstaben, Ziffern und innere Bindestriche.",
      "Up to 253 characters, with up to 63 per label. Letters, digits and interior hyphens.")),
    ("NS_CORES", "[1-9][0-9]*", "numeric", ("CPU-Kerne", "CPU cores"), ("Positive ganze Zahl.", "Positive whole number.")),
    ("NS_MEMORY", "[1-9][0-9]*", "numeric", ("RAM (MiB)", "RAM (MiB)"), ("Positive ganze Zahl.", "Positive whole number.")),
    ("NS_DISK", "[1-9][0-9]*", "numeric", ("Platte (GiB)", "Disk (GiB)"), ("Positive ganze Zahl.", "Positive whole number.")),
    ("NS_BRIDGE", r"[a-zA-Z][a-zA-Z0-9_.\-]{0,14}", "text", ("Netzwerkbrücke", "Network bridge"),
     ("1 bis 15 Zeichen, beginnt mit einem Buchstaben. Erlaubt sind auch Ziffern, Punkt, Unterstrich und Bindestrich.",
      "1 to 15 characters, starting with a letter. Digits, dots, underscores and hyphens are also accepted.")),
    ("NS_STORAGE", r"[a-zA-Z0-9_.\-]+", "text", ("Containerspeicher", "Container storage"),
     ("Aktiver Speicher für Container-Dateisysteme (rootdir), etwa local-lvm.", "Active storage for container file systems (rootdir), such as local-lvm.")),
    ("NS_TEMPLATE_STORAGE", r"[a-zA-Z0-9_.\-]+", "text", ("Vorlagenspeicher", "Template storage"),
     ("Aktiver Speicher für Container-Vorlagen (vztmpl), etwa local.", "Active storage for container templates (vztmpl), such as local.")),
)
NETZWERKFELDER = (
    ("NS_IP", IPV4 + r"/(?:[1-9]|[12][0-9]|3[01])", "text", ("Feste IPv4-Adresse", "Static IPv4 address"),
     ("Optional. IPv4-Adresse mit Präfix /1 bis /31, etwa 192.0.2.10/24.",
      "Optional. IPv4 address with a prefix from /1 to /31, such as 192.0.2.10/24.")),
    ("NS_GATEWAY", IPV4, "text", ("IPv4-Gateway", "IPv4 gateway"),
     ("Bei fester IP erforderlich. Andere Hostadresse im selben Subnetz.",
      "Required with a static IP. A different host address in the same subnet.")),
    ("NS_DNS", IPV4, "text", ("IPv4-Nameserver", "IPv4 name server"),
     ("Optional bei fester IP. Eine IPv4-Adresse. Leer übernimmt die Vorgabe des Proxmox-Knotens.",
      "Optional with a static IP. One IPv4 address. Leave blank to use the Proxmox node's default.")),
)


def rd(f):
    return (R / f).read_text(encoding="utf-8")


def wr(f, s):
    p = R / f
    p.parent.mkdir(parents=True, exist_ok=True)
    s = re.sub(r"(?m)^[ \t]+$", "", s)
    if p.suffix == ".html" and (not p.exists() or p.read_text(encoding="utf-8") != s):
        CHANGED_PAGES.add(p.relative_to(R).as_posix())
    p.write_text(s, encoding="utf-8", newline="\n")


def esc(t):
    return html.escape(str(t), quote=True)


def datum(iso, en):
    d = date.fromisoformat(iso)
    return f"{d.day} {MONATE_EN[d.month - 1]} {d.year}" if en else f"{d.day}.{d.month}.{d.year}"


def zeit(iso, en):
    return f'<time datetime="{esc(iso)}">{datum(iso, en)}</time>'


def bereichsnav(en, abschnitt, alt_pfad, katalog_liste=False):
    prefix = "/en/scripts/" if en else "/scripts/"
    links = []
    for ziel, labels in ABSCHNITTE.items():
        aktuell = ' aria-current="page"' if ziel == abschnitt else ""
        links.append(f'<li><a href="{prefix}{ziel}"{aktuell}>{labels[en]}</a></li>')
    suche = f"""<button class="scripts-action scripts-search-button" type="button" data-quick-open aria-haspopup="dialog" aria-controls="scripts-quick-search" aria-keyshortcuts="Control+k Meta+k" aria-label="{'Quick search' if en else 'Schnellsuche'}" hidden>
        {ui_symbol("search")}<span>{'Search scripts' if en else 'Skripte suchen'}</span><kbd data-shortcut>{"Ctrl K" if en else "Strg K"}</kbd></button>"""
    sprache = "de" if en else "en"
    sprachname = "Deutsch" if en else "English"
    return f"""<header class="scripts-header">
  <div class="wrap scripts-header-inner">
    <a class="brand scripts-brand" href="{prefix}"><img src="/assets/favicon.svg" width="22" height="23" alt=""><span>Nodvard Scripts</span></a>
    <nav class="script-nav" aria-label="Nodvard Scripts"><ul>{"".join(links)}</ul></nav>
    <div class="scripts-header-actions">
      {suche if not katalog_liste else ''}
      <a class="scripts-action scripts-home" href="{'/en/' if en else '/'}" aria-label="Nodvard Deck"><span class="scripts-home-label"><span>Nodvard </span>Deck</span></a>
      <a class="scripts-action scripts-lang" href="{esc(alt_pfad)}" lang="{sprache}" hreflang="{sprache}"
         aria-label="{sprachname}"><span>{sprachname}</span><abbr aria-hidden="true">{sprache.upper()}</abbr></a>
      <details class="mobile-menu scripts-menu">
        <summary>{'Menu' if en else 'Menü'}</summary>
        <nav aria-label="Nodvard Scripts"><ul>{"".join(links)}</ul>{suche if not katalog_liste else ''}</nav>
      </details>
    </div>
  </div>
</header>
<dialog class="scripts-dialog scripts-quick" id="scripts-quick-search" aria-labelledby="scripts-quick-heading"
        data-empty="{'No matching scripts.' if en else 'Keine passenden Skripte.'}"
        data-prefix="{prefix}" data-count="{{n}} {'results' if en else 'Treffer'}">
  <header>
    <div class="scripts-quick-input">{ui_symbol("search")}
      <h2 id="scripts-quick-heading" class="sr">{'Quick search' if en else 'Schnellsuche'}</h2>
      <label class="sr" for="scripts-quick-input">{'App, task or port' if en else 'App, Aufgabe oder Port'}</label>
      <input id="scripts-quick-input" type="search" placeholder="{'App, task or port' if en else 'App, Aufgabe oder Port'}" autocomplete="off" autofocus>
    </div>
    <form method="dialog"><button class="scripts-action" aria-label="{'Close search' if en else 'Suche schließen'}">{ui_symbol('close')}</button></form>
  </header>
  <p class="sr" data-quick-status role="status"></p>
  <ul data-quick-results aria-label="{'Search results' if en else 'Suchergebnisse'}"></ul>
  <p data-quick-empty hidden></p>
  <p class="scripts-quick-hint"><kbd>↑</kbd> <kbd>↓</kbd> {'Navigate' if en else 'Auswählen'} <kbd>Enter</kbd> {'Open' if en else 'Öffnen'}</p>
</dialog>"""


EXTERN = {
    "deck-lxc": ("deck", "deploy/install-proxmox-lxc.sh"),
    "deck-compose": ("deck", "deploy/compose.standalone.yml"),
    "dock-compose": ("dock", "compose.yml"),
}


def starter_befehl(e, action="", trocken=False):
    commit = e.get("release_commit")
    if not commit:
        return ""
    sid = e["id"]
    if not COMMIT.fullmatch(commit) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", sid):
        raise ValueError("Ungültige Release-ID oder ungültiger Release-Commit.")
    if action and action not in AKTIONEN:
        raise ValueError("Ungültige Starter-Aktion.")
    argumente = [f"NS_RELEASE_COMMIT={shlex.quote(commit)}", "bash", STARTER_PATH, shlex.quote(sid)]
    if action:
        argumente.append(shlex.quote(action))
    if trocken:
        argumente.insert(0, "NS_DRY_RUN=1")
    return " ".join(argumente)


def starter_hinweis(en):
    setup = ('<a data-generator-setup href="./">one-time setup</a>' if en else
             '<a data-generator-setup href="./">Einmal-Einrichtung</a>')
    return (f"On a new Proxmox node, run the {setup} first." if en else
            f"Führe auf einem neuen Proxmox-Knoten zuerst die {setup} aus.")


def starter_einrichten(sid, en, commit, fingerabdruck, minimum):
    root = "Run this block as root." if en else "Führe diesen Block als root aus."
    fehler = ("Unsafe directory, release lock or minimum release file." if en else
              "Unsicheres Verzeichnis, ungültige Release-Sperre oder ungültige Mindestnummer.")
    fertig = "Starter configured" if en else "Starter eingerichtet"
    befehl = rf"""bash <<'NODVARD_SETUP'
set -euo pipefail
umask 077
[[ $EUID == 0 ]] || {{ printf '%s\n' {shlex.quote(root)} >&2; exit 1; }}
starter={STARTER_PATH}
config=/etc/nodvard-scripts
state=/var/lib/nodvard-scripts
lock="$state/lock"
policy="$config/minimum-release"
minimum={minimum}

fail() {{ printf '%s\n' {shlex.quote(fehler)} >&2; exit 1; }}
pruefe_rechte() {{
  local owner mode
  read -r owner mode < <(stat -c '%u %a' -- "$1") || fail
  [[ $owner == 0 && $mode =~ ^[0-7]{{3,4}}$ ]] && (( !(8#$mode & 022) )) || fail
}}
pruefe_verzeichnisse() {{
  local ziel=$1 dir=/ teil
  local -a teile
  pruefe_rechte "$dir"
  IFS=/ read -r -a teile <<< "${{ziel#/}}"
  for teil in "${{teile[@]}}"; do
    dir="${{dir%/}}/$teil"
    if [[ $dir == "$ziel" ]]; then
      mkdir -m 0755 -- "$dir" 2>/dev/null || [[ -d $dir ]] || fail
    fi
    [[ ! -L $dir && -d $dir ]] || fail
    pruefe_rechte "$dir"
  done
}}
for dir in "${{starter%/*}}" "$config" "$state"; do
  pruefe_verzeichnisse "$dir"
done
chown root:root -- "${{starter%/*}}" "$config" "$state"
chmod 0755 -- "${{starter%/*}}" "$config"
# start.sh requires mode 0700 for its release state.
chmod 0700 -- "$state"

trap 'rm -f -- "${{download:-}}" "${{policy_tmp:-}}"' EXIT
trap 'exit 1' HUP INT TERM
download=$(mktemp "$starter.XXXXXXXX")
quelle=https://raw.githubusercontent.com/Nodvard/Nodvard.com
curl -q -fsSL --proto '=https' --proto-redir '=https' --output "$download" \
  "$quelle"/'{commit}/scripts/start.sh'
printf '%s  %s\n' '{fingerabdruck}' "$download" \
  | sha256sum --check --strict >/dev/null

[[ ! -L $lock ]] || fail
if [[ -e $lock ]]; then
  [[ -f $lock ]] || fail
  pruefe_rechte "$lock"
fi
exec 9>>"$lock"
flock -x 9 || fail
[[ ! -L $policy ]] || fail
current=0
if [[ -e $policy ]]; then
  [[ -f $policy ]] || fail
  pruefe_rechte "$policy"
  current=$(< "$policy") || fail
  [[ $current =~ ^(0|[1-9][0-9]{{0,8}})$ ]] || fail
fi
if (( current < minimum )); then
  policy_tmp=$(mktemp "$policy.XXXXXXXX")
  printf '%s\n' "$minimum" > "$policy_tmp"
  chown root:root -- "$policy_tmp"
  chmod 0644 -- "$policy_tmp"
  mv -fT -- "$policy_tmp" "$policy"
fi
chown root:root -- "$download"
chmod 0644 -- "$download"
mv -fT -- "$download" "$starter"
printf '%s\n' {shlex.quote(fertig)}
NODVARD_SETUP"""
    titel = starter_einrichtung_titel(en)
    hinweis = ("Run this block as root in the Proxmox node’s shell." if en else
               "Führe diesen Block als root in der Shell des Proxmox-Knotens aus.")
    return (f'<details class="scripts-requirements scripts-starter-setup" id="starter-einrichten"><summary>{titel}</summary>\n'
            f'<p>{hinweis}</p>{command(sid, "setup", "Proxmox shell" if en else "Proxmox-Shell", befehl, en)}</details>')


def starter_einrichtung_titel(en):
    return ("First use on this node? Set up the starter" if en else
            "Erster Einsatz auf diesem Knoten? Starter einmal einrichten")


def freigabe_fehlt(en):
    return ("Starter not yet approved for this entry." if en else
            "Starter für diesen Eintrag noch nicht freigegeben.")


def starter_pruefen(e, en, fingerabdruck):
    if en:
        title = "Verify the starter yourself"
        download = f'Download <code>start.sh</code> once from the matching <a href="{STARTER_RELEASES}">GitHub Release</a>.'
        compare = (f'Open the <a href="{STARTER_README}">GitHub README</a> or the release notes directly on GitHub. '
                   'Compare the full fingerprint with the value for your download. Only continue if it matches.')
        label = "Fingerprint for this version of the starter"
        start = (f'On the target host, place the verified file at <code>{STARTER_PATH}</code>, configure the minimum release '
                 'number and set <code>NS_RELEASE_COMMIT</code> to the full commit ID from the GitHub release notes. Then run')
    else:
        title = "Starter selbst prüfen"
        download = f'Lade <code>start.sh</code> einmal aus dem passenden <a href="{STARTER_RELEASES}">GitHub-Release</a> herunter.'
        compare = (f'Öffne das <a href="{STARTER_README}">GitHub-README</a> oder die Release-Notizen direkt auf GitHub. '
                   'Vergleiche den vollständigen Fingerabdruck mit dem Wert für deinen Download. Fahre nur fort, wenn er übereinstimmt.')
        label = "Fingerabdruck für diesen Stand des Starters"
        start = (f'Lege die geprüfte Datei auf dem Zielhost unter <code>{STARTER_PATH}</code> ab. Hinterlege die '
                 'Mindest-Release-Nummer und setze <code>NS_RELEASE_COMMIT</code> auf die vollständige Commit-ID '
                 'aus den GitHub-Release-Notizen. Führe dann den folgenden Befehl aus')
    letzter_schritt = (f'            <li>{start} <code>bash {STARTER_PATH} {esc(e["id"])}</code>.</li>\n'
                       if e.get("release_commit") else "")
    return f"""<details class="scripts-requirements scripts-starter-check" id="starter-pruefen">
          <summary>{title}</summary>
          <ol>
            <li>{download}</li>
            <li>{'Calculate the SHA-256 fingerprint with' if en else 'Berechne den SHA-256-Fingerabdruck mit'} <code>sha256sum start.sh</code>.</li>
            <li>{compare}<br>{label}<br><code class="scripts-checksum">{fingerabdruck}</code></li>
{letzter_schritt}          </ol>
        </details>"""


def starter_publikationen(fingerabdruck, release_commit, release_sha256):
    readme = "README.md"
    zeile = f"SHA-256 (`scripts/start.sh`): `{fingerabdruck}`"
    markierung = r"(<!-- starter-sha256 -->\n).*?(\n<!-- /starter-sha256 -->)"
    inhalt, anzahl = re.subn(markierung, lambda fund: fund[1] + zeile + fund[2], rd(readme), flags=re.S)
    if anzahl != 1:
        raise ValueError("Im README muss genau ein Abschnitt für den Starter-Fingerabdruck stehen.")
    wr(readme, inhalt)
    commit = f"\nRelease-Commit (`NS_RELEASE_COMMIT`): `{release_commit}`\n" if release_commit else ""
    release_zeile = f"SHA-256 (`scripts/start.sh`): `{release_sha256}`"
    wr("scripts/RELEASE-NOTES.md", f"""# Nodvard Scripts

{release_zeile}
{commit}
- Die Detailseiten erklären, wie du `start.sh` vor dem Ausführen prüfst.
- The detail pages explain how to check `start.sh` before running it.
""")


# Befehle und Anforderungen der Nodvard-Einträge, die nicht über scripts/ct/ laufen
SONDER = {
    "deck-lxc": dict(
        anforderungen_de=["Proxmox VE, als root in der Shell des Knotens", "Internetzugang des Knotens", "Architektur: die des Knotens, die Debian-Vorlage wird dazu gewählt"],
        anforderungen_en=["Proxmox VE, as root in the shell of the node", "Internet access of the node", "Architecture: that of the node, the Debian template is chosen to match"]),
    "deck-compose": dict(
        anforderungen_de=["Docker mit Docker Compose", "Architektur: x86-64 oder arm64 (Raspberry Pi 4 oder 5 mit 64-Bit-System)", "Port 8080 frei"],
        anforderungen_en=["Docker with Docker Compose", "Architecture: x86-64 or arm64 (Raspberry Pi 4 or 5 with a 64-bit system)", "Port 8080 free"]),
    "dock-compose": dict(
        anforderungen_de=["Docker mit Docker Compose", "Architektur: x86-64 oder arm64", "Port 8080 frei"],
        anforderungen_en=["Docker with Docker Compose", "Architecture: x86-64 or arm64", "Port 8080 free"]),
}


def git(*args):
    try:
        result = subprocess.run(["git", *args], cwd=GIT_WURZEL or R, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return b""
    return result.stdout if result.returncode == 0 else b""


def ct_vorgaben(pfad):
    """Liest Standardgröße (Kerne, RAM, Platte) direkt aus dem CT-Skript."""
    datei = R / pfad
    if not datei.is_file():
        return {}
    werte = {}
    for zeile in datei.read_text(encoding="utf-8").splitlines():
        if zeile.startswith("app_compose="):
            break
        if m := re.fullmatch(r"app_(cores|memory|disk)=['\"]?([1-9][0-9]*)['\"]?", zeile.strip()):
            werte[m[1]] = int(m[2])
    return werte


def vervollstaendigen(e):
    """Ergänzt Herkunft und Anforderungen je nach Art des Eintrags."""
    sid = e["id"]
    e.setdefault("typ", "docker" if sid.endswith("-compose") else "lxc")
    e.setdefault("herkunft", "nodvard")  # Community-Einträge setzen herkunft ausdrücklich
    e.setdefault("geaendert", e.get("getestet"))
    if not e["geaendert"]:
        raise ValueError(f"{sid}: Ein veröffentlichter Eintrag braucht ein Änderungsdatum.")
    sk = e.get("skript", "")
    extern = EXTERN.get(sid)
    if sk != f"/scripts/ct/{sid}.sh" and (not extern or not re.fullmatch(
        rf"https://raw\.githubusercontent\.com/nodvard/{extern[0]}/[0-9a-f]{{40}}/{re.escape(extern[1])}", sk
    )):
        raise ValueError(f"{sid}: Ungültige Installationsquelle.")
    if e["typ"] != ("docker" if extern and sid.endswith("-compose") else "lxc"):
        raise ValueError(f"{sid}: Installationsart passt nicht zur Quelle.")
    if sk.startswith("/scripts/ct/"):
        e["ct"] = True
        pfad = sk.lstrip("/")
        if skript_werte := ct_vorgaben(pfad):
            basis = {k: v for k, v in (e.get("vorgaben") or {}).items() if k not in ("cores", "memory", "disk")}
            e["vorgaben"] = {**basis, **skript_werte}
        commit = e["commit"]
        if not COMMIT.fullmatch(commit):
            raise ValueError(f"{sid}: Ungültiger Installations-Commit.")
        stand = commit if hashlib.sha256(git("show", f"{commit}:{pfad}")).hexdigest() == e["sha256"] else None
        e["download_sha256"] = e["sha256"]
        if nachweis := e.get("echttest_stand"):
            commit, checksum = nachweis["commit"], nachweis["sha256"]
            if (not COMMIT.fullmatch(commit) or not re.fullmatch(r"[a-f0-9]{64}", checksum)
                    or hashlib.sha256(git("show", f"{commit}:{pfad}")).hexdigest() != checksum):
                raise ValueError(f"{sid}: Echttest-Stand passt nicht zur Prüfsumme.")
            e["test_stand"] = SCRIPT_REPO + commit
            if not stand:
                stand = commit
                e["download_sha256"] = checksum
        e["stand"] = SCRIPT_REPO + stand if stand else None
        e["ansehen"] = f"https://raw.githubusercontent.com/Nodvard/Nodvard.com/{stand}{sk}" if stand else ""
        e["anforderungen_de"] = ["Proxmox VE, als root in der Shell des Knotens", "Internetzugang des Knotens",
                                 "Aktiver Speicher für Debian-13-Vorlagen und für Container", "Netzwerkbrücke mit IPv4-DHCP oder statischer IPv4-Konfiguration"]
        e["anforderungen_en"] = ["Proxmox VE, as root in the shell of the node", "Internet access of the node",
                                 "Active storage for Debian 13 templates and for containers", "Network bridge with IPv4 DHCP or static IPv4 configuration"]
        if sid == "minecraft":
            e["anforderungen_de"].append(
                "Lies die Minecraft-EULA. Setze bei Zustimmung NS_MINECRAFT_EULA=true vor den Installationsbefehl oder den Befehl für den Trockenlauf.")
            e["anforderungen_en"].append(
                "Read the Minecraft EULA. If you accept it, prefix the installation or dry-run command with NS_MINECRAFT_EULA=true.")
    else:
        so = SONDER[sid]
        e["ansehen"] = sk
        e["download_sha256"] = e["sha256"]
        _, _, _, owner, repo, commit, _ = sk.split("/", 6)
        e["stand"] = f"https://github.com/{owner}/{repo}/commit/{commit}"
        e["anforderungen_de"], e["anforderungen_en"] = so["anforderungen_de"], so["anforderungen_en"]
    return e


def ports_text(e):
    """Ports als "DNS 53 (TCP, UDP), Web 80 (TCP)" oder bei einfachen Zahlen "8080"."""
    gruppen = {}
    for p in e.get("ports", []):
        if isinstance(p, int):
            gruppen.setdefault("", []).append((p, ""))
        else:
            gruppen.setdefault(p.get("dienst", ""), []).append((p["port"], p.get("protokoll", "").upper()))
    teile = []
    for dienst, liste in gruppen.items():
        nummern = {}
        for nr, proto in liste:
            nummern.setdefault(nr, []).append(proto)
        for nr, protos in nummern.items():
            protos = [x for x in protos if x]
            text = f"{nr} ({', '.join(protos)})" if protos else str(nr)
            teile.append(f"{dienst} {text}".strip())
    return ", ".join(teile)


def ram_text(mib, en):
    zahl = f"{mib / 1024:.3f}".rstrip("0").rstrip(".")
    return (zahl if en else zahl.replace(".", ",")) + " GiB"


def portnummern(e):
    return sorted({p if isinstance(p, int) else p["port"] for p in e.get("ports", [])})


def vorgaben_text(e, en, include_disk=True):
    v = e.get("vorgaben") or {}
    if not v:
        return ""
    teile = []
    if v.get("cores"):
        einheit = ("core", "Kern") if v["cores"] == 1 else ("cores", "Kerne")
        teile.append(f"{v['cores']} {einheit[not en]}")
    if v.get("memory"):
        teile.append(f"{ram_text(v['memory'], en)} RAM")
    if include_disk and v.get("disk"):
        teile.append(f"{v['disk']} GiB {'disk' if en else 'Platte'}")
    return ", ".join(teile)


def seite_rahmen(dst, url, alt_url, title, desc, crumbs, main, en, abschnitt=None, extra_ld=()):
    if DETAIL_PATHS is not None and dst not in DETAIL_PATHS:
        return
    src = "en/monitor-proxmox-backups.html" if en else "proxmox-backups-ueberwachen.html"
    s = rd(src)
    s = re.sub(r'assets/site\.css\?v=seite\d+"', 'assets/site.css?v=seite20"', s)
    s = re.sub(r"<title>[^<]*</title>", lambda _: f"<title>{esc(title)}</title>", s, count=1)
    s = re.sub(r'(<meta (?:name|property)="(?:description|og:description|twitter:description)" content=")[^"]*"', lambda m: m.group(1) + esc(desc) + '"', s)
    s = re.sub(r'(<meta (?:property|name)="(?:og:title|twitter:title)" content=")[^"]*"', lambda m: m.group(1) + esc(title) + '"', s)
    bild = "https://nodvard.com/assets/og/scripts-" + ("en" if en else "de") + ".jpg?v=1"
    s = re.sub(r'(<meta (?:property="og:image"|name="twitter:image") content=")[^"]*"', lambda m: m.group(1) + bild + '"', s)
    s = re.sub(r'(<meta property="og:image:alt" content=")[^"]*"', lambda m: m.group(1) + (
        "Nodvard Scripts – Installers for Proxmox VE and Docker Compose. With Vard, the blue Nodvard robot." if en else
        "Nodvard Scripts – Installer für Proxmox VE und Docker Compose. Mit Vard, dem blauen Nodvard-Roboter.") + '"', s)
    s = re.sub(r'<link rel="canonical" href="[^"]*">', lambda _: f'<link rel="canonical" href="{esc(url)}">', s)
    s = s.replace('<meta property="og:site_name" content="Nodvard Deck">', '<meta property="og:site_name" content="Nodvard Scripts">')
    s = re.sub(r'<meta property="og:url" content="[^"]*">', lambda _: f'<meta property="og:url" content="{esc(url)}">', s)
    de_url, en_url = (alt_url, url) if en else (url, alt_url)
    alternate = "\n".join(f'<link rel="alternate" hreflang="{lang}" href="{esc(page)}">'
                          for lang, page in (("de", de_url), ("en", en_url), ("x-default", de_url)))
    s = re.sub(r'(?:<link rel="alternate" hreflang="[^"]*" href="[^"]*">\n)+', lambda _: alternate + "\n", s, count=1)
    items = [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}
    ld_json = json.dumps(ld, ensure_ascii=False, separators=(",", ":")).translate(
        str.maketrans({"<": r"\u003c", ">": r"\u003e", "&": r"\u0026"})
    )
    ld_tags = f'<script type="application/ld+json">{ld_json}</script>'
    for zusatz in extra_ld:
        zusatz_json = json.dumps(zusatz, ensure_ascii=False, separators=(",", ":")).translate(
            str.maketrans({"<": r"\u003c", ">": r"\u003e", "&": r"\u0026"}))
        ld_tags += "\n" + f'<script type="application/ld+json">{zusatz_json}</script>'
    s = re.sub(r'<script type="application/ld\+json">.*?</script>',
               lambda _: ld_tags, s, count=1, flags=re.S)
    if abschnitt == "kategorien.html":
        s = re.sub(r'\n<script src="[^"]*assets/copy\.js" defer></script>', "", s)
    else:
        s = re.sub(r'assets/copy\.js(?:\?[^"]*)?"', 'assets/copy.js?v=design7"', s)
    styles = ('<link rel="preload" href="/assets/fonts/plex-sans-600.woff2" as="font" type="font/woff2" crossorigin>\n'
              '<link rel="preload" href="/assets/fonts/plex-mono-400.woff2" as="font" type="font/woff2" crossorigin>\n'
              '<link rel="stylesheet" href="/assets/scripts.css?v=katalog12">\n')
    s = s.replace("</head>", styles + "</head>", 1)
    if abschnitt == "einreichen.html":
        s = s.replace("</head>", '<link rel="stylesheet" href="/assets/einreichen.css?v=formular7">\n</head>', 1)

    tiefe = dst.count("/") - en
    def up(mo):
        v = mo.group(2)
        if re.match(r"(https?:|//|#|mailto:|tel:|data:|/)", v):
            return mo.group(0)
        return f'{mo.group(1)}="{"../" * tiefe}{v}"'
    s = re.sub(r'(href|src)="([^"]*)"', up, s)
    prefix = "/en/scripts/" if en else "/scripts/"
    feed_title = "New Nodvard Scripts" if en else "Neue Nodvard Scripts"
    daten_version = hashlib.sha256((R / prefix.strip("/") / "index-data.js").read_bytes()).hexdigest()[:12]
    # Git checkouts on Windows may use CRLF; cache keys must stay reproducible.
    skript_version = hashlib.sha256(rd("assets/scripts.js").encode("utf-8")).hexdigest()[:12]
    head = ('<script>document.documentElement.classList.add("scripts-js")</script>\n'
            f'<link rel="alternate" type="application/rss+xml" href="{prefix}neu.xml" title="{feed_title}">\n'
            f'<script src="{prefix}index-data.js?v={daten_version}" defer></script>\n'
            f'<script src="/assets/scripts.js?v={skript_version}" defer></script>\n')
    if abschnitt == "einreichen.html":
        head += '<script src="/assets/einreichen.js?v=design4" defer></script>\n'
    s = s.replace("</head>", head + "</head>", 1)
    alt_pfad = posixpath.relpath(alt_url.removeprefix(BASE), posixpath.dirname(dst))
    if alt_url.endswith("/"):
        alt_pfad += "/"
    s = s.replace("<body>", '<body class="scripts-app">', 1)
    start = re.search(r'<header class="top(?: top-aligned)?">', s).start()
    end = s.index("</header>", start) + len("</header>")
    s = s[:start] + bereichsnav(en, abschnitt, alt_pfad, 'class="wrap script-catalog"' in main) + s[end:]
    i = s.index('<main id="content">' if en else '<main id="inhalt">')
    j = s.index("</main>") + len("</main>")
    s = s[:i] + main + s[j:]
    wr(dst, markenhinweis(gemeinsamer_footer(s, en), en))


def markenhinweis(s, en):
    """Hängt den Hinweis zu fremden App-Namen und Logos an die Fußzeile der Skript-Seiten."""
    quelle = ('<a href="https://github.com/homarr-labs/dashboard-icons">Dashboard Icons</a> '
              '(<a href="/assets/scripts/logos/LICENSE">Apache-2.0</a>)')
    mail = '<!--email_off--><a href="mailto:kontakt@nodvard.com">kontakt@nodvard.com</a><!--/email_off-->'
    text = (f"App names and logos are trademarks of their respective owners and are only used to identify the app. "
            f"Nodvard is not affiliated with or endorsed by them. Logos from {quelle}. "
            f"If an owner does not want their logo shown here, a message to {mail} is enough." if en else
            f"App-Namen und Logos sind Marken ihrer jeweiligen Inhaber und dienen nur dazu, die App zu erkennen. "
            f"Nodvard steht in keiner Verbindung zu ihnen und wird von ihnen nicht unterstützt. Logos aus {quelle}. "
            f"Möchte ein Inhaber sein Logo hier nicht sehen, genügt eine Nachricht an {mail}.")
    start = s.index("<footer")
    ende = s.rindex("</div>", start, s.index("</footer>", start))
    return s[:ende] + f'  <p class="scripts-marken">{text}</p>\n  ' + s[ende:]


def gemeinsamer_footer(s, en):
    start = s.index("<footer")
    ende = s.index("</footer>", start)
    vorher = s[start:ende]
    prefix = "/en/scripts/" if en else "/scripts/"
    links = (("", "Skriptkatalog", "Script catalog"), ("generator.html", "Generator", "Generator"),
             ("docs/", "Doku", "Docs"), ("einreichen.html", *ABSCHNITTE["einreichen.html"]))
    liste = "".join(f'<li><a href="{prefix}{path}">{labels[en]}</a></li>' for path, *labels in links)
    spalte = f'<div class="foot-scripts"><p class="foot-h">Nodvard Scripts</p><ul>{liste}</ul></div>'
    footer = vorher.replace("<span>Nodvard Deck</span>", "<span>Nodvard</span>", 1)
    footer = footer.replace('aria-label="Nodvard Deck', 'aria-label="Nodvard', 1)
    footer = re.sub(r'<div class="foot-scripts">.*?</div>', "", footer, count=1, flags=re.S)
    footer = re.sub(r'<li><a href="(?:\.\./)*scripts/">(?:Nodvard Scripts|Skripte|Scripts)</a></li>', "", footer)
    footer = re.sub(r'(<nav class="foot-cols"[^>]*>)', lambda m: m[0] + spalte, footer, count=1)
    return s[:start] + footer + s[ende:]


def install_type(e, en):
    return {
        "lxc": ("Proxmox-LXC", "Proxmox LXC"),
        "docker": ("Docker Compose", "Docker Compose"),
    }.get(e["typ"], TYPEN[e["typ"]])[en]


def detail_title(e, en):
    name = installation_name(e, en)
    if e["typ"] == "docker":
        return f"Install {name} with Docker Compose" if en else f"{name} mit Docker Compose installieren"
    if e["id"] == "deck-lxc":
        return "Install Nodvard Deck in a Proxmox LXC" if en else "Nodvard Deck im Proxmox-LXC installieren"
    kind = ("LXC with Docker" if en else "LXC mit Docker") if e.get("ct") else install_type(e, en)
    title = f"Install {name} on Proxmox: {kind}" if en else f"{name} auf Proxmox installieren: {kind}"
    if len(title) > 60 and e.get("ct"):
        title = title.replace(kind, "Docker LXC" if en else "Docker-LXC")
    return title + " | Nodvard Scripts" if len(title) + len(" | Nodvard Scripts") <= 60 else title


def detail_description(e, en):
    name = installation_name(e, en)
    summary = e["beschreibung_" + ("en" if en else "de")].strip()
    if e.get("ct") or e["typ"] == "lxc":
        base = f"{name} in a Proxmox LXC: {summary}" if en else f"{name} im Proxmox-LXC: {summary}"
    elif e["typ"] == "docker":
        base = f"{name} with Docker Compose: {summary}" if en else f"{name} mit Docker Compose: {summary}"
    else:
        base = f"{name} on Proxmox: {summary}" if en else f"{name} auf Proxmox: {summary}"
    vt = vorgaben_text(e, en)
    ports = portnummern(e)
    port_part = (("Port " if len(ports) == 1 else "Ports ") + ", ".join(map(str, ports))) if ports else ""
    if en and vt and port_part:
        port_part = port_part.lower()
    extras = [part for part in (vt, port_part) if part]
    text = None
    if extras:
        full = f"{base} {', '.join(extras)}."
        if len(full) <= 155:
            text = full
    if text is None and port_part:
        port_only = f"{base} {port_part[0].upper() + port_part[1:]}."
        if len(port_only) <= 155:
            text = port_only
    if text is None:
        text = base if len(base) <= 155 else base[:152].rsplit(" ", 1)[0].rstrip(".,;:") + "."
    if len(text) < 120:
        # Kurze App-Texte bekommen den festen Schluss, den alle Detailseiten teilen
        closing = " Includes setup instructions." if en else " Mit Einrichtungsanleitung."
        if len(text + closing) <= 155:
            text += closing
    return text


def installation_name(e, en):
    if e["id"].startswith("deck-"):
        return "Nodvard Deck"
    if e["id"] == "dock-compose":
        return "Nodvard Dock"
    return display_name(e, en)


def detail_intro(e, en):
    name = installation_name(e, en)
    if e.get("ct"):
        return (f"This installer sets up {name} with Docker Compose in an unprivileged Debian 13 LXC on Proxmox VE. "
                "Run it as root on the Proxmox node and choose the container resources and network." if en else
                f"Dieser Installer richtet {name} mit Docker Compose in einem unprivilegierten Debian-13-LXC auf Proxmox VE ein. "
                "Du startest ihn als root auf dem Proxmox-Knoten und wählst Ressourcen und Netzwerk des Containers.")
    if e["typ"] == "docker":
        return (f"These instructions set up {name} with Docker Compose on an existing Docker host. "
                "For use on Proxmox, prepare that host first and run the commands there as root." if en else
                f"Diese Anleitung richtet {name} mit Docker Compose auf einem vorhandenen Docker-Host ein. "
                "Für den Betrieb auf Proxmox bereitest du diesen Host zuerst vor und führst die Befehle dort als root aus.")
    return (f"This installer sets up {name} in an LXC on Proxmox VE. Run it in the shell of your Proxmox node." if en else
            f"Dieser Installer richtet {name} in einem LXC auf Proxmox VE ein. Führe ihn in der Shell deines Proxmox-Knotens aus.")


def installation_steps(e, en):
    if e.get("ct"):
        steps = (["Check the requirements, storage and network bridge.",
                  "Verify and configure the starter, then run the installation command as root on the Proxmox node.",
                  "Answer the questions about container ID, resources, storage and network.",
                  "Open the service address printed by the installer and follow the first setup step below."] if en else
                 ["Prüfe Voraussetzungen, Speicher und Netzwerkbrücke.",
                  "Prüfe den Starter und richte ihn ein. Führe dann den Installationsbefehl als root auf dem Proxmox-Knoten aus.",
                  "Beantworte die Fragen zu Container-ID, Ressourcen, Speicher und Netzwerk.",
                  "Öffne die ausgegebene Dienstadresse und folge dem ersten Einrichtungsschritt weiter unten."])
    else:
        steps = (["Check the requirements listed below.", "Open the linked installation instructions and run the commands on the specified host.",
                  "Use the address and first setup step described below."] if en else
                 ["Prüfe die unten genannten Voraussetzungen.", "Öffne die verlinkte Installationsanleitung und führe die Befehle auf dem dort genannten Host aus.",
                  "Nutze die unten beschriebene Adresse und den ersten Einrichtungsschritt."])
    return steps


def detail_ld(e, en, url, title, desc):
    name = installation_name(e, en)
    betriebssystem = "Proxmox VE" if e["typ"] != "docker" else "Linux (Docker)"
    app = {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": name,
           "applicationCategory": "DeveloperApplication" if e["kategorie"] in ("entwicklung", "container") else "MultimediaApplication"
           if e["kategorie"] in ("medien", "downloads") else "UtilitiesApplication",
           "operatingSystem": betriebssystem, "description": e["beschreibung_" + ("en" if en else "de")],
           "url": url, "inLanguage": "en" if en else "de"}
    anleitung = {"@context": "https://schema.org", "@type": "HowTo", "name": title.removesuffix(" | Nodvard Scripts"),
                 "description": desc, "inLanguage": "en" if en else "de",
                 "step": [{"@type": "HowToStep", "position": i + 1, "text": text}
                          for i, text in enumerate(installation_steps(e, en))]}
    return [app, anleitung]


def deck_hinweis(e, en):
    sid = e["id"]
    if sid.startswith("deck-"):
        page = "get-started.html#in-your-browser" if en else "loslegen.html#im-browser"
        label = "Continue with the Deck setup wizard" if en else "Zum Einrichtungsassistenten von Deck"
    elif sid == "dock-compose":
        page = "dock.html#install" if en else "dock.html#installieren"
        label = "Finish setting up Dock" if en else "Dock fertig einrichten"
    elif sid in {"pihole", "nginx-proxy-manager"}:
        page = "pihole-synology-docker.html" if sid == "pihole" else "nginx-proxy-manager-dashboard.html"
        name = display_name(e, en)
        label = f"Add {name} to the Apps view in Deck" if en else f"{name} in die Apps-Ansicht von Deck aufnehmen"
    else:
        page = "docker-on-proxmox.html" if en else "docker-auf-proxmox.html"
        label = "View the new container in Deck" if en else "Den neuen Container in Deck ansehen"
    return f'<p><a href="/{"en/" if en else ""}{page}">{esc(label)}</a></p>'


def target(e, en):
    if e["typ"] == "lxc":
        return "Debian 13 (Proxmox VE)"
    if e["typ"] in ("vm", "proxmox-werkzeug"):
        return "Proxmox VE"
    return "Docker host" if en else "Docker-Host"


def display_name(e, en):
    return e.get("name_en", e["name"]) if en else e["name"]


def images(e):
    hauptimage = [e] if e.get("image") else []
    return hauptimage + e.get("nebenimages", [])


def image_ref(value):
    return re.sub(r"([/:])", r"\1<wbr>", esc(value))


def faktliste(rows):
    return '<dl class="script-facts">' + "".join(f"<div><dt>{esc(label)}</dt><dd>{value}</dd></div>" for label, value in rows) + "</dl>"


PAGE_SIZE = 60


def testnachweis(e, en):
    tested = e.get("getestet")
    verlauf = sorted(e.get("testverlauf", []), key=lambda test: test["datum"], reverse=True)
    letzter = verlauf[0] if verlauf else (dict(datum=tested, bestanden=True) if tested else None)
    stand = e.get("test_stand") or e["stand"] or ""
    refs = [info["image"] + (":" + info["version"] if info.get("version") else "") for info in images(e)]
    if e.get("test_version"):
        refs.append(e["test_version"])
    if not letzter:
        environment = ""
    elif e["typ"] == "docker":
        environment = "Docker host" if en else "Docker-Host"
    elif e.get("test_proxmox"):
        environment = "Proxmox VE " + e["test_proxmox"]
    else:
        environment = "Proxmox VE"
    date_iso = letzter["datum"] if letzter else ""
    date_label = datum(date_iso, en) if date_iso else ""
    passed = bool(letzter and letzter["bestanden"])
    if letzter:
        result = ("Passed" if en else "Bestanden") if passed else ("Failed" if en else "Fehlgeschlagen")
        status = f"Tested on {date_label} · {result}" if en else f"Getestet am {date_label} · {result}"
    else:
        result = ""
        status = ""
    return dict(date=date_label, dateIso=date_iso, result=result, passed=passed,
                status=status, environment=environment,
                architecture=e.get("test_arch", "") if letzter else "",
                image=" · ".join(refs) if letzter else "", stand=stand,
                commit=stand.rsplit("/", 1)[-1][:12], tested=bool(letzter and passed))


def auf_einen_blick(e, en):
    zeilen = []
    if vt := vorgaben_text(e, en):
        zeilen.append(("Empfohlene Größe" if not en else "Recommended size", esc(vt)))
    if ports := ports_text(e):
        label = ("Open port" if len(portnummern(e)) == 1 else "Open ports") if en else (
            "Offener Port" if len(portnummern(e)) == 1 else "Offene Ports")
        zeilen.append((label, esc(ports)))
    if e.get("ct"):
        wartung_links = (
            '<a href="#update">Update</a> and <a href="#entfernen">remove</a> via starter' if en else
            '<a href="#update">Aktualisieren</a> und <a href="#entfernen">entfernen</a> per Starter'
        )
        zeilen.append(("Maintenance" if en else "Wartung", wartung_links))
    if not zeilen:
        return ""
    rows = "".join(f"<div><dt>{titel}</dt><dd>{wert}</dd></div>" for titel, wert in zeilen)
    heading = "At a glance" if en else "Auf einen Blick"
    return f'<section class="scripts-glance" aria-label="{heading}"><h2>{heading}</h2><dl>{rows}</dl></section>'


def testband(en, e=None):
    data = testnachweis(e, en) if e else {}
    if e and not data.get("status"):
        return ""
    labels = (("status", "Zuletzt getestet", "Last tested"), ("environment", "Testumgebung", "Test environment"),
              ("architecture", "Getestete Architektur", "Tested architecture"))
    rows = []
    for key, de, english in labels:
        if e and not data.get(key):
            continue
        value = esc(data.get(key, ""))
        if key == "status":
            marker = ' data-tested="true"' if data.get("passed") else ""
            if e and data.get("dateIso"):
                value = f'{"Tested on " if en else "Getestet am "}{zeit(data["dateIso"], en)} · {esc(data["result"])}'
            value = f'<span class="scripts-test-badge" data-proof="status"{marker}>{value}</span>'
        proof = f' data-proof="{key}"' if key != "status" else ""
        rows.append(f'<div><dt>{english if en else de}</dt><dd{proof}>{value}</dd></div>')
    return f'<dl class="scripts-proof">{"".join(rows)}</dl>'

def suchindex(text):
    text = text.lower().replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", " ", "".join(
        char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)
    )).strip()


def lokales_feld(field, en):
    lang = "en" if en else "de"
    localized = {key: value for key, value in field.items() if not key.endswith(("_de", "_en"))}
    localized.update({key.removesuffix("_" + lang): value for key, value in field.items()
                      if key.endswith("_" + lang)})
    return localized


def dauer(sekunden):
    return f"{sekunden // 60}:{sekunden % 60:02}"


def index_eintrag(e, en):
    sid, kat = e["id"], e["kategorie"]
    gruppe = GRUPPE_PRO_KATEGORIE[kat]
    name = display_name(e, en)
    beschr = e["beschreibung_en" if en else "beschreibung_de"]
    ports = ports_text(e)
    typ = install_type(e, en)
    aliases = e.get("aliasse_en" if en else "aliasse_de", [])
    if not isinstance(aliases, list) or any(not isinstance(alias, str) or not alias.strip() for alias in aliases):
        raise ValueError(f"{sid}: Aliasse müssen eine Liste aus Suchbegriffen sein.")
    alias_search = [suchindex(alias) for alias in aliases]
    search = " ".join((sid, name, *aliases, GRUPPEN[gruppe][en], KATEGORIEN[kat][en], kat, typ, ports,
                       target(e, en), beschr, *(i["image"] for i in images(e))))
    port_numbers = portnummern(e)
    test = e.get("getestet")
    resource = vorgaben_text(e, en)
    card_ports = (("Port " if len(port_numbers) == 1 else "Ports ") + ", ".join(map(str, port_numbers))
                  if port_numbers else "")
    card_resources = vorgaben_text(e, en, include_disk=False).replace(", ", " · ")
    card_resources = re.sub(r"(\d) (MiB|GiB) RAM", r"\1 \2 RAM", card_resources)
    if not card_resources and e["typ"] == "docker":
        card_resources = "CPU and RAM vary" if en else "Kerne und RAM variabel"
    card_specs = " · ".join(filter(None, (card_ports, card_resources)))
    v = e.get("vorgaben") or {}
    defaults = {}
    messung = e.get("messung")
    compact = ram_hint = ""
    if messung:
        ram = messung["ram_mib_leerlauf"]
        bereit = dauer(messung["sek_bis_bereit"])
        compact = f"~{ram_text(ram, en)} RAM · ready in {bereit}" if en else f"~{ram_text(ram, en)} RAM · bereit in {bereit}"
        if ram * 2 <= v.get("memory", 0):
            ram_hint = (f"Measured at idle: {ram_text(ram, en)}. You can allocate less RAM and leave room for load." if en else
                        f"Gemessen im Leerlauf: {ram_text(ram, en)}. Du kannst weniger RAM geben und Reserve für Last einplanen.")
    if e.get("ct"):
        v = e.get("vorgaben") or {}
        defaults = {
            "NS_HOSTNAME": v.get("hostname", sid), "NS_BRIDGE": v.get("bridge", "vmbr0"),
        }
        for field in ("cores", "memory", "disk", "ctid", "storage", "template_storage", "ip", "gateway", "dns"):
            if v.get(field) is not None:
                defaults["NS_" + field.upper()] = str(v[field])
    return dict(id=sid, name=name, description=beschr, category=kat, group=gruppe, kind=e["typ"], type=typ,
                kindLabel=TYPEN[e["typ"]][en], categoryLabel=GRUPPEN[gruppe][en],
                logo=logo_pfad(sid), initials=logo_kuerzel(sid), added=e.get("hinzugefuegt", e["geaendert"]),
                target=target(e, en), ports=ports, resource=resource, updated=e["geaendert"],
                ram=ram_text(v["memory"], en) if v.get("memory") else ("Variable" if en else "Variabel"),
                disk=f'{esc(v["disk"])} GiB' if v.get("disk") else ("Variable" if en else "Variabel"),
                measurement=compact, ramHint=ram_hint, cardSpecs=card_specs,
                tested=test, testDate=datum(test, en) if test else "",
                testStatus=datum(test, en) if test else ("Untested" if en else "Ungetestet"),
                proof=testnachweis(e, en),
                search=suchindex(search), nameSearch=suchindex(name), aliasSearch=alias_search,
                portNumbers=port_numbers,
                configurable=bool(e.get("ct")), defaults=defaults,
                fields=[lokales_feld(field, en)
                        for field in e.get("generator_felder", [])],
                releaseCommit=e.get("release_commit"))


def seiten_index(eintraege, en, pre, beliebt):
    kategorien = {key: labels[en] for key, labels in KATEGORIEN.items()
                  if any(e["kategorie"] == key for e in eintraege)}
    gruppen = {key: label for key, label, _ in kategorie_gruppen(eintraege, en)}
    daten = dict(categories=kategorien, groups=gruppen, entries=[index_eintrag(e, en) for e in eintraege],
                 pageSize=PAGE_SIZE, startingPoints=beliebt)
    wr(pre + "scripts/index-data.js",
       "// Erzeugt aus scripts/katalog.json von tools/katalog_erzeugen.py.\n"
       "const nodvardScripts = " + json.dumps(daten, ensure_ascii=False, separators=(",", ":")) + ";\n")


def logo_pfad(sid):
    if sid in {"deck-lxc", "deck-compose", "dock-compose"}:
        return "/assets/favicon.svg"
    if sid in OHNE_LOGO:
        return ""
    for typ in ("svg", "webp"):
        path = f"assets/scripts/logos/{sid}.{typ}"
        if (R / path).is_file():
            return "/" + path
    return ""


def logo_kuerzel(sid):
    teile = sid.split("-")
    return "".join(t[0] for t in teile if t)[:3].upper() if len(teile) > 1 else sid[:2].upper()


def app_logo(sid, size=40):
    path = logo_pfad(sid)
    img = f'<img src="{esc(path)}" width="{esc(size)}" height="{esc(size)}" alt="">' if path else ""
    return (f'<span class="script-app-logo" aria-hidden="true">'
            f'<span class="script-logo-initials">{esc(logo_kuerzel(sid))}</span>{img}</span>')


def ui_symbol(key):
    return f'<svg class="scripts-ui-icon" width="20" height="20" aria-hidden="true" focusable="false"><use href="/assets/scripts-ui.svg#{key}"></use></svg>'


def favorit(sid, en):
    label, remove = ("Save to favorites", "Remove from favorites") if en else ("Als Favorit speichern", "Aus Favoriten entfernen")
    return (f'<button class="scripts-action scripts-star" type="button" data-favorite="{esc(sid)}"'
            f' data-label="{label}" data-remove="{remove}" aria-label="{label}" title="{label}" aria-pressed="false" hidden>'
            f'{ui_symbol("star")}</button>')


def karte(e, en, prefix="", heading="h3"):
    data = index_eintrag(e, en) if e else {}
    sid = data.get("id", "")
    brand = ' data-nodvard' if data.get("category") == "nodvard" else ""
    return f"""<li class="script-card"{brand}>
      {app_logo(sid)}
      <div class="script-card-copy">
        <{heading}><a href="{esc(prefix + sid + '.html') if sid else ''}" data-entry="{esc(sid)}" data-card="name">{esc(data.get('name', ''))}</a></{heading}>
        <div class="script-card-meta"><span data-card="categoryLabel">{esc(data.get('categoryLabel', ''))}</span>
          <span class="script-badge" data-card="{'type' if prefix else 'kindLabel'}">{esc(data.get('type' if prefix else 'kindLabel', ''))}</span></div>
      </div>
      {favorit(sid, en)}
      <p class="script-description" data-card="description">{esc(data.get('description', ''))}</p>
      <p class="script-card-specs" data-card="cardSpecs">{esc(data.get('cardSpecs', ''))}</p>
    </li>"""


def highlights(entries, heading, en, more_href="", more_label="", sort_key=""):
    if not entries:
        return ""
    links = []
    for e in entries:
        links.append(f'<li><a href="{esc(e["id"])}.html">{app_logo(e["id"], 28)}'
                     f'<span><strong>{esc(display_name(e, en))}</strong><small>{esc(install_type(e, en))}</small></span></a></li>')
    if more_href and more_label:
        sort_attr = f' data-sort-link="{esc(sort_key)}"' if sort_key else ""
        head = (f'<div class="script-highlight-head"><h2>{esc(heading)}</h2>'
                f'<a class="script-highlight-more" href="{esc(more_href)}"{sort_attr}>{esc(more_label)}</a></div>')
    else:
        head = f'<h2>{esc(heading)}</h2>'
    return f'<section class="script-highlight">{head}<ul>{"".join(links)}</ul></section>'


def ratgeber_zeile(en):
    pre = "en/" if en else ""
    seiten = (
        ("proxmox-lxc-or-vm.html", "Proxmox: LXC or VM?",
         "When a container is enough and when a virtual machine fits better."),
        ("docker-on-proxmox.html", "Docker on Proxmox",
         "Install Docker and Compose in a Debian VM and test a stack."),
        ("checking-install-scripts-for-proxmox.html", "Checking install scripts for Proxmox",
         "Checklist for source, checksum, pinned version and dry run."),
        ("install-homelab-services-one-command.html", "Install homelab apps in a Proxmox LXC",
         "Steps from picking an app to storage, networking and first start."),
    ) if en else (
        ("proxmox-lxc-oder-vm.html", "Proxmox: LXC oder VM?",
         "Wann ein Container reicht und wann eine virtuelle Maschine besser passt."),
        ("docker-auf-proxmox.html", "Docker auf Proxmox einrichten",
         "Docker und Compose in einer Debian-VM installieren und testen."),
        ("installationsskripte-proxmox-pruefen.html", "Installationsskripte für Proxmox prüfen",
         "Checkliste zu Quelle, Prüfsumme, fester Fassung und Testlauf."),
        ("homelab-dienste-mit-einem-befehl.html", "Homelab-Apps im Proxmox-LXC installieren",
         "Ablauf von der App-Wahl über Speicher und Netz bis zum ersten Start."),
    )
    items = []
    for href, label, desc in seiten:
        datei = R / (pre + href)
        if not datei.is_file():
            continue
        if 'name="robots" content="noindex' in datei.read_text(encoding="utf-8"):
            continue
        items.append(f'<li><a href="../{esc(href)}"><strong>{esc(label)}</strong><small>{esc(desc)}</small></a></li>')
    if not items:
        return ""
    heading = "Background and guides" if en else "Hintergrund und Anleitungen"
    return (f'<section class="scripts-guides" aria-labelledby="scripts-guides-heading">'
            f'<h2 id="scripts-guides-heading">{heading}</h2><ul>{"".join(items)}</ul></section>')


def kategorie_gruppen(eintraege, en):
    for slug, de, english, keys in KATEGORIE_GRUPPEN:
        if members := [e for e in eintraege if e["kategorie"] in keys]:
            yield slug, english if en else de, members


def kategorien_seite(eintraege, en):
    links = []
    alte_anker = {"smart-home": "automatisierung", "entwicklung-container": "entwicklung", "dateien-sicherungen": "dateien"}
    for slug, title, members in kategorie_gruppen(eintraege, en):
        apps = sorted(members, key=lambda e: suchindex(display_name(e, en)))
        app_links = "".join(f'<li><a href="{esc(e["id"])}.html">{app_logo(e["id"], 28)}<span>{esc(display_name(e, en))}</span></a></li>'
                            for e in apps)
        count = skriptzahl(len(apps), en)
        links.append(f'<li id="gruppe-{alte_anker.get(slug, slug)}"><header><h2><a href="kategorie/{slug}.html">{title}</a></h2>'
                     f'<small>{count}</small></header><p>{GRUPPEN_INTRO[slug][en]}</p><ul>{app_links}</ul></li>')
    return f"""<main id="{'content' if en else 'inhalt'}" class="wrap scripts-categories">
  <header class="scripts-heading"><h1>{'Categories' if en else 'Kategorien'}</h1>
    <p>{len(eintraege)} {'scripts in' if en else 'Skripte in'} {len(links)} {'topic groups' if en else 'Themenbereichen'}</p></header>
  <ul class="scripts-category-grid">{''.join(links)}</ul>
</main>"""


def skriptzahl(anzahl, en):
    return f"{anzahl} " + (("Skript", "script") if anzahl == 1 else ("Skripte", "scripts"))[en]


def neuheiten(eintraege, en):
    neueste = max((e.get("hinzugefuegt") or "" for e in eintraege), default="")
    neue = sorted((e for e in eintraege if e.get("hinzugefuegt") == neueste),
                  key=lambda e: display_name(e, en).casefold()) if neueste else []
    neu_liste = neue[:4] if neueste and len(neue) < len(eintraege) else []
    neu = ""
    if neu_liste:
        bezug = "New in the catalog" if en else "Neu im Katalog"
        more_label = (f"View all {len(neue)}" if en else f"Alle {len(neue)} ansehen") if len(neue) > len(neu_liste) else ""
        neu = highlights(neu_liste, f"{bezug} ({datum(neueste, en)})", en,
                         "?sortierung=newest#skripte-ergebnisse" if more_label else "", more_label, "newest")
    zuletzt = max((e.get("getestet") or "" for e in eintraege), default="")
    favoriten = ("jellyfin", "pihole", "home-assistant", "uptime-kuma")
    sortiert = sorted((e for e in eintraege if e.get("getestet") == zuletzt),
                      key=lambda e: (e["id"] not in favoriten, display_name(e, en).casefold())) if zuletzt else []
    getestet_liste = [e for e in sortiert if e not in neu_liste][:4]
    titel = "Last tested" if en else "Zuletzt echt getestet"
    test_more = ("All by test date" if en else "Alle nach Testdatum") if len(sortiert) > len(getestet_liste) else ""
    getestet = highlights(getestet_liste, f"{titel} ({datum(zuletzt, en)})", en,
                          "?sortierung=tested#skripte-ergebnisse" if test_more else "", test_more, "tested") if getestet_liste else ""
    return f'<div class="scripts-news" data-neuheiten>{neu}{getestet}</div>' if neu or getestet else ""


def bibliothek(en):
    return f"""<section class="scripts-library" data-library hidden
      data-recent-empty="{'Opened scripts will appear here.' if en else 'Geöffnete Skripte erscheinen hier.'}"
      data-favorite-empty="{'Use the star on a script to save it here.' if en else 'Speichere Skripte über den Stern.'}"
      data-invalid="{'This file is not a Nodvard Scripts favorites export.' if en else 'Die Datei ist kein Favoritenexport von Nodvard Scripts.'}"
      data-imported="{'Favorites imported.' if en else 'Favoriten importiert.'}">
      <div class="scripts-library-tabs" role="group" aria-label="{'Catalog controls' if en else 'Katalogsteuerung'}">
        <button type="button" class="scripts-action script-filter-toggle" aria-controls="skripte-filter" aria-expanded="false" data-filter-toggle>{ui_symbol('filter')} <span data-filter-label>Filter</span></button>
        <button type="button" class="scripts-action" data-library-tab="recent" aria-pressed="false" aria-controls="scripts-library-panel">{ui_symbol('clock')} {'Recent' if en else 'Zuletzt angesehen'} <span data-library-count="recent">0</span></button>
        <button type="button" class="scripts-action" data-library-tab="favorites" aria-pressed="false" aria-controls="scripts-library-panel">{ui_symbol('star')} {'Saved' if en else 'Gespeichert'} <span data-library-count="favorites">0</span></button>
      </div>
      <div class="scripts-library-panel" id="scripts-library-panel" hidden>
        <div class="scripts-library-transfer" data-favorite-transfer hidden>
          <button type="button" class="scripts-action" data-export>{'Export' if en else 'Exportieren'}</button>
          <button type="button" class="scripts-action" data-import>{'Import' if en else 'Importieren'}</button>
          <input type="file" accept=".json,application/json" data-import-file hidden>
        </div>
        <p data-library-status role="status"></p>
        <ul data-library-items></ul>
      </div>
  </section>"""


def uebersicht(eintraege, en, kategorie=""):
    prefix = "../" if kategorie else ""
    name = GRUPPEN[kategorie][en] if kategorie else "Nodvard Scripts"
    geordnet = sorted(eintraege, key=lambda e: (suchindex(display_name(e, en)), e["id"]))
    sichtbar = [e for e in geordnet if not kategorie or kategorie == GRUPPE_PRO_KATEGORIE[e["kategorie"]]]
    has_types = len({e["typ"] for e in sichtbar}) > 1
    has_test_filter = len({bool(e.get("getestet")) for e in sichtbar}) > 1
    has_filters = not kategorie or has_test_filter or has_types

    def filteroption(feld, key, label, count):
        disabled = " disabled" if count == 0 else ""
        return (f'<label class="script-check"><input type="checkbox" name="{feld}" value="{key}"{disabled}>'
                f'<span>{esc(label)} <small data-facet-count>({count})</small></span></label>')

    typen = "".join(filteroption("typ", key, labels[en], count)
                    for key, labels in TYPEN.items()
                    if has_types and (count := sum(e["typ"] == key for e in sichtbar)))
    options, groups, cats, mobile_options = [], [], [], []
    all_current = ' aria-current="page"' if not kategorie else ""
    cats.append(f'<li><a href="{prefix or "./"}"{all_current}><span>{"All scripts" if en else "Alle Skripte"}</span><b>{len(eintraege)}</b></a></li>')
    for key, label, members in kategorie_gruppen(eintraege, en):
        path = f"{prefix}kategorie/{key}.html"
        count = len(members)
        current = ' aria-current="page"' if key == kategorie else ""
        cats.append(f'<li><a href="{path}"{current}><span>{label}</span><b>{count}</b></a></li>')
        mobile_options.append(f'<option value="{path}"{" selected" if current else ""}>{esc(label)}</option>')
        if not kategorie:
            options.append(filteroption("kategorie", key, label, count))
            groups.append(f"""<section class="scripts-group" data-category-group="{key}" aria-labelledby="category-{key}">
      <header><div><h2 id="category-{key}">{label}</h2><p>{GRUPPEN_INTRO[key][en]}</p></div>
        <a href="{path}" data-group-more hidden><span></span> {ui_symbol('arrow')}</a></header>
      <ul class="script-grid"></ul>
    </section>""")
    cards = "\n".join(karte(e, en, prefix, "h2") for e in sichtbar)
    groups_html = "\n".join(groups)
    spalten = ["App", "Type" if en else "Typ", "Ports", "RAM", "Disk" if en else "Platte",
               "Last real test" if en else "Letzter Echttest"]
    th = "".join(f'<th scope="col">{label}</th>' for label in spalten)
    th += f'<th scope="col"><span class="sr">{"Favorites" if en else "Favoriten"}</span></th>'
    td = "".join(f'<td role="cell" data-cell="{key}"><span class="script-cell-label" aria-hidden="true">{label}</span><span data-value></span></td>'
                 for key, label in zip(("kindLabel", "ports", "ram", "disk", "testStatus"), spalten[1:]))
    sortierungen = (("", "Standard", "Default"), ("newest", "Neueste", "Newest"),
                    ("updated", "Zuletzt aktualisiert", "Last updated"), ("tested", "Zuletzt getestet", "Last tested"),
                    ("name", "Name", "Name"))
    sort_options = "".join(f'<option value="{key}">{labels[en]}</option>'
                           for key, *labels in sortierungen)
    group_option = ('<option value="grouped">By category</option>' if en else
                    '<option value="grouped">Nach Kategorie</option>') if not kategorie else ""
    search_label = ((f"Filter {name} by app or port" if en else f"In {name} nach App oder Port filtern") if kategorie
                    else ("Filter list by app or port" if en else "Liste nach App oder Port filtern"))
    mobile_search = ' data-mobile-placeholder="' + ("Filter by app or port" if en else "Nach App oder Port filtern") + '"' if kategorie else ""
    all_scripts = (f' · <a class="scripts-all-link" href="../">'
                   f'{"View all scripts" if en else "Alle Skripte anzeigen"}</a>') if kategorie else ""
    anzahl = len(sichtbar)
    if kategorie:
        intro = GRUPPEN_INTRO[kategorie][en]
        count = skriptzahl(anzahl, en)
        geprueft = ""
        crumbs = brotkrumen(en, [("Nodvard Scripts", "../"), (ABSCHNITTE["kategorien.html"][en], "../kategorien.html"), (name, "")])
    else:
        intro = ("Proxmox LXC install scripts for homelab apps on Debian 13 with Docker Compose. "
                 "Docker Compose guides for Deck and Dock are included as well." if en else
                 "Proxmox LXC Installationsskripte für Homelab-Apps auf Debian 13 mit Docker Compose. "
                 "Für Deck und Dock gibt es zusätzlich Docker-Compose-Anleitungen.")
        tested = [e for e in sichtbar if e.get("getestet")]
        lxc = [e for e in tested if e["typ"] == "lxc"]
        docker = [e for e in tested if e["typ"] == "docker"]
        versionen = {e.get("test_proxmox") for e in lxc}
        count = f"{anzahl} {'scripts' if en else 'Skripte'}"
        if tested:
            count += f" · {len(tested)} {'tested' if en else 'echt getestet'}"
        if len(versionen) == 1 and None not in versionen:
            count += f" · {len(lxc)} {'on' if en else 'auf'} Proxmox VE {esc(next(iter(versionen)))}"
        if docker:
            count += f" · {len(docker)} {'on Docker hosts' if en else 'auf Docker-Hosts'}"
        crumbs = ""
        geprueft = ('<p class="scripts-catalog-count">“Verified” and “tested” mean: Nodvard read and approved the installer, '
                    'and the installation ran on a test system on the date shown. This is no guarantee of security or freedom from errors. '
                    '<a href="docs/#verified">What “verified” means</a></p>' if en else
                    '<p class="scripts-catalog-count">„Geprüft“ und „echt getestet“ heißen: Nodvard hat den Installer gelesen und freigegeben, '
                    'und die Installation lief an dem angegebenen Tag auf einem Testsystem. Das ist keine Garantie für Sicherheit oder Fehlerfreiheit. '
                    '<a href="docs/#geprueft">Was „geprüft“ bedeutet</a></p>')
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-catalog" data-base="{prefix}" data-category="{kategorie}">
  {crumbs}
  <header class="scripts-heading">
    <h1>{esc(name)}</h1>
    <p>{intro}</p>
    <p class="scripts-catalog-count">{count}{all_scripts}</p>
    {geprueft}
  </header>
  <div class="scripts-catalog-layout">
    <aside class="scripts-rail">
      <h2><a href="{prefix}kategorien.html">{'Categories' if en else 'Kategorien'}</a></h2>
      <ul>{''.join(cats)}</ul>
      <a class="scripts-rail-feed" href="{prefix}neu.xml">{ui_symbol('rss')} {'New scripts via RSS' if en else 'Neue Skripte als RSS'}</a>
    </aside>
    <div class="scripts-catalog-body">
      {neuheiten(eintraege, en) if not kategorie else ''}
      <div class="script-tools" data-werkzeuge hidden>
        <div class="scripts-toolbar">
          <div class="script-search">
            <label class="sr" for="skripte-suche">{esc(search_label)}</label>
            {ui_symbol('search')}<input type="search" id="skripte-suche" placeholder="{esc(search_label)}"{mobile_search} autocomplete="off">
          </div>
          {f'<button type="button" class="scripts-action script-filter-toggle" aria-controls="skripte-filter" aria-expanded="false" data-filter-toggle{" hidden" if not has_filters else ""}>{ui_symbol("filter")} <span data-filter-label>Filter</span></button>' if kategorie else ''}
          <label class="scripts-category-select" for="skripte-kategorie">
            <span>{'Category' if en else 'Kategorie'}</span>
            <select id="skripte-kategorie"><option value="{prefix or './'}">{'All' if en else 'Alle'}</option>{''.join(mobile_options)}</select>
          </label>
          <div class="scripts-display-controls">
            <label for="skripte-sort"><span>{'Sort by' if en else 'Sortieren'}</span>
              <select id="skripte-sort">{sort_options}</select></label>
            <label for="skripte-ansicht"><span>{'View' if en else 'Ansicht'}</span>
              <select id="skripte-ansicht"><option value="cards">{'Grid' if en else 'Raster'}</option>
                <option value="list">{'List' if en else 'Liste'}</option>{group_option}</select></label>
          </div>
        </div>
        {bibliothek(en) if not kategorie else ''}
        <dialog class="scripts-dialog scripts-filter-dialog" id="skripte-filter" aria-labelledby="scripts-filter-heading">
          <header><h2 id="scripts-filter-heading">Filter</h2>
          <form method="dialog"><button class="scripts-action" aria-label="{'Close filters' if en else 'Filter schließen'}">{ui_symbol('close')}</button></form></header>
          <fieldset{' hidden' if not has_types else ''}><legend>{'Type' if en else 'Typ'}</legend>
            <div class="script-filter-options">{typen}</div>
          </fieldset>
          <fieldset{' hidden' if kategorie else ''}><legend>{'Category' if en else 'Kategorie'}</legend>
            <div class="script-filter-options">{''.join(options)}</div>
          </fieldset>
          <label class="script-check"{' hidden' if kategorie and not has_test_filter else ''}><input type="checkbox" id="skripte-test"> {'Real-world tests only' if en else 'Nur echt getestet'}</label>
          <form class="scripts-filter-submit" method="dialog"><button class="scripts-action">{'Show scripts' if en else 'Skripte anzeigen'}</button></form>
        </dialog>
        <div class="script-active" data-active hidden>
          <ul aria-label="{'Active filters' if en else 'Aktive Filter'}" data-chips
              data-remove="{'Remove filter' if en else 'Filter entfernen'}"></ul>
          <button type="button" class="scripts-action" data-reset>{'Clear all' if en else 'Alle löschen'}</button>
        </div>
      </div>
      <section class="script-results" id="skripte-ergebnisse" aria-label="{'Scripts' if en else 'Skripte'}">
        <div class="script-results-heading" data-results-heading hidden>
          <p id="skripte-zahl" data-one="{'1 match' if en else '1 Treffer'}"
             data-many="{{n}} {'matches' if en else 'Treffer'}"
             data-partial="{{n}} {'matches · {shown} shown' if en else 'Treffer · {shown} angezeigt'}" role="status">{count}</p>
        </div>
        <div data-groups data-preview-size="8" data-all="{'All' if en else 'Alle'}" hidden>
          <p class="scripts-group-preview" data-group-preview hidden>{'Preview: 8 per category' if en else 'Vorschau: 8 pro Kategorie'}</p>
          {groups_html}</div>
        <ul class="script-grid" data-skripte>{cards}</ul>
        <table class="script-table" role="table" aria-label="{'Scripts' if en else 'Skripte'}" hidden>
          <thead><tr>{th}</tr></thead>
          <tbody data-list></tbody>
        </table>
        <template id="script-row-template"><tr role="row"><th scope="row" role="rowheader"><div class="script-row-app">{app_logo('')}<span><a></a><small class="script-row-meta"><span data-row-category></span><span class="script-type" data-row-kind></span></small><small data-row-specs></small></span></div></th>{td}<td role="cell">{favorit('', en)}</td></tr></template>
        <template id="script-card-template">{karte(None, en, prefix, "h2")}</template>
        <div class="script-empty" hidden>
          <p>{'No matches. Try a shorter search or remove a filter.' if en else 'Keine Treffer. Kürze den Suchbegriff oder entferne einen Filter.'}</p>
        </div>
        <button type="button" class="scripts-action" data-more hidden>{'Load more' if en else 'Weitere laden'}</button>
      </section>
    </div>
  </div>
  {ratgeber_zeile(en) if not kategorie else ''}
  <p class="scripts-mobile-feed"><a href="{prefix}neu.xml">{ui_symbol("rss")} {'New scripts via RSS' if en else 'Neue Skripte als RSS'}</a></p>
</div>
</main>"""


def brotkrumen(en, items):
    links = "".join(f'<li><a href="{esc(url)}">{esc(name)}</a></li>' for name, url in items[:-1])
    return (f'<nav class="script-crumbs" aria-label="{"Breadcrumb" if en else "Brotkrumen"}"><ol>'
            f'{links}<li aria-current="page">{esc(items[-1][0])}</li></ol></nav>')


def install_views(quick, steps, en):
    return f"""<fieldset class="scripts-install-views">
          <legend class="sr">{'Installation instructions' if en else 'Installationsanleitung'}</legend>
          <input class="sr" type="radio" name="install-view" id="install-quick" aria-controls="install-quick-panel" checked>
          <label for="install-quick">{'Quick start' if en else 'Schnellstart'}</label>
          <input class="sr" type="radio" name="install-view" id="install-steps" aria-controls="install-steps-panel">
          <label for="install-steps">{'Individual steps' if en else 'Einzelschritte'}</label>
          <div class="scripts-install-view" id="install-quick-panel">{quick}</div>
          <div class="scripts-install-view" id="install-steps-panel">{steps}</div>
        </fieldset>"""


def faq_block(e, en):
    fragen = {
        "jellyfin": (
            ("Wie nutze ich die GPU zum Transkodieren?", "How do I use the GPU for transcoding?"),
            ("Reiche bei einer Intel-GPU das Render-Gerät in Proxmox an den LXC und dort an den Jellyfin-Container durch. Prüfe den Zugriff auf das Gerät, bevor du QSV oder VAAPI in Jellyfin einschaltest.",
             "For Intel GPUs, pass the render device from Proxmox to the LXC and from there to the Jellyfin container. Check device access before enabling QSV or VAAPI in Jellyfin."),
            "https://jellyfin.org/docs/general/administration/hardware-acceleration/intel/",
        ),
        "pihole": (
            ("Warum zeigt Pi-hole nur meinen Router als Client?", "Why does Pi-hole show only my router as a client?"),
            ("Wenn dein Router DNS-Anfragen selbst weiterleitet, sieht Pi-hole nur den Router als Absender. Verteile die feste IP von Pi-hole in den DHCP-Einstellungen als DNS-Adresse an deine Geräte und erneuere deren DHCP-Leases.",
             "When your router forwards DNS queries, Pi-hole sees the router as the sender. Advertise Pi-hole’s static IP as the DNS server in your DHCP settings and renew your devices’ DHCP leases."),
            "https://docs.pi-hole.net/routers/asus/",
        ),
    }
    if e["id"] not in fragen:
        return ""
    frage, antwort, url = fragen[e["id"]]
    link = "Project documentation" if en else "Anleitung des Projekts"
    return f'<section class="scripts-detail-panel scripts-faq"><h2>{frage[en]}</h2><p>{antwort[en]} <a href="{url}">{link}</a></p></section>'


def wartungsabschnitte(e, en):
    if not e.get("ct"):
        return ""
    sid = e["id"]
    prompt = "CT ID" if en else "CT-ID"
    abschnitte = []
    for action, description in WARTUNG.items():
        titel = AKTIONEN[action][en]
        aufruf = 'NS_CTID="$ctid"'
        eingabe = f"read -r -p '{prompt} ' ctid"
        if action == "sichern":
            eingabe += " &&\n" + ("read -r -p 'Backup storage ' storage" if en else "read -r -p 'Sicherungsspeicher ' storage")
            aufruf += ' NS_BACKUP_STORAGE="$storage"'
        start = starter_befehl(e, action)
        befehl = f"{eingabe} &&\n{aufruf} {start}" if start else ""
        start_html = command(sid, action, titel, befehl, en) if befehl else f"<p>{freigabe_fehlt(en)}</p>"
        abschnitte.append(f'''<section class="scripts-detail-panel" id="{action}">
        <header class="scripts-install-head"><h2>{titel}</h2>
          <a class="scripts-action" href="generator.html?skript={esc(sid)}&amp;aktion={action}">{'Open in generator' if en else 'Im Generator öffnen'}</a></header>
        <p>{description[en]}</p>
        {start_html}
      </section>''')
    return "\n      ".join(abschnitte)


def messung_html(e, en):
    messung = e.get("messung")
    if not messung:
        return ""
    ram, disk, bereit, reboot = (messung[k] for k in ("ram_mib_leerlauf", "platte_mib", "sek_bis_bereit", "sek_nach_neustart"))
    rows = [("Idle RAM" if en else "RAM im Leerlauf", ram_text(ram, en)),
            ("Disk used" if en else "Belegte Platte", f"{esc(disk)} MiB"),
            ("Time to ready" if en else "Zeit bis bereit", dauer(bereit)),
            ("After restart" if en else "Nach Neustart", dauer(reboot)),
            ("Containers" if en else "Container", f'{esc(messung["lxc_anzahl"])} LXC · {esc(messung["container_anzahl"])} Docker')]
    ram_hinweis = ("Idle RAM is memory in use excluding the file cache." if en else
                   "RAM im Leerlauf ist der belegte Arbeitsspeicher ohne Datei-Cache.")
    pve = esc(messung["test_proxmox"])
    hinweis = (f"Figures from our test on Proxmox VE {pve}. Your results may vary." if en else
               f"Werte aus unserem Test auf Proxmox VE {pve}, dein Ergebnis kann abweichen.")
    bild = ""
    if messung.get("bild"):
        beschriftung = "What it looks like right after installation" if en else "So sieht es direkt nach der Installation aus"
        src = esc(messung["bild"] + "?v=" + messung["bild_sha256"][:12])
        bild = f'''<figure class="scripts-test-image">
          <img src="{src}" width="1280" height="800" loading="lazy" alt="{esc(display_name(e, en))}">
          <figcaption>{beschriftung} · {zeit(messung.get("bild_datum", messung["datum"]), en)}</figcaption>
        </figure>'''
    return f'''<section class="scripts-detail-panel" id="measurements">
        <h2>{'Measured in a real test' if en else 'Gemessen im Echttest'}</h2>
        {faktliste(rows)}
        <p class="script-measurement">{ram_hinweis} {hinweis} · {zeit(messung["datum"], en)} · <code>{esc(messung["version"])}</code></p>
        {bild}
      </section>'''


def testverlauf_html(e, en):
    proof = testnachweis(e, en)
    verlauf = sorted(e.get("testverlauf", []), key=lambda test: test["datum"], reverse=True)[:3]
    if not verlauf and proof["tested"]:
        verlauf = [dict(bestanden=True, datum=e["getestet"], version=e.get("test_version") or proof["image"])]
    items = []
    for test in verlauf:
        passed = test["bestanden"]
        label = ("Passed" if en else "Bestanden") if passed else ("Failed" if en else "Fehlgeschlagen")
        werte = [f'{zeit(test["datum"], en)} <strong>{label}</strong>']
        if test["version"]:
            werte.append(f'<code class="scripts-image-ref">{image_ref(test["version"])}</code>')
        if passed and test["datum"] == e.get("getestet"):
            werte.append(esc(proof["environment"]))
            if proof["stand"]:
                referenz = ("Test revision" if en else "Teststand") if e.get("ct") else (
                    "Installer revision" if en else "Installerstand")
                werte.append(f'<a href="{esc(proof["stand"])}">{referenz} <code>{esc(proof["commit"])}</code></a>')
        items.append(f'<li data-result="{"passed" if passed else "failed"}">{" · ".join(werte)}</li>')
    if not items:
        return ""
    return f'<h3>{"Test history" if en else "Prüfchronik"}</h3><ul class="scripts-test-history">{"".join(items)}</ul>'


def deck_lxc_befehl(e):
    basis, pfad, dateiname = e["ansehen"].rsplit("/", 2)
    sha256 = shlex.quote(e["download_sha256"])
    return f'''(
  datei=$(mktemp) || exit 1
  trap 'rm -f -- "$datei"' EXIT
  quelle={shlex.quote(basis)}
  curl -fsSL --output "$datei" \\
    "$quelle"/{shlex.quote(pfad + "/" + dateiname)} &&
    printf '%s  %s\\n' \\
      {sha256} "$datei" \\
      | sha256sum --check &&
    bash "$datei"
)'''


def veroeffentlichte_installation(sid, en, version=None):
    if sid == "deck-lxc":
        # Die Anleitung gehört zur Projektversion aus dem App-Datenstand, sonst zu main.
        tag = version if re.fullmatch(r"v\d+\.\d+\.\d+", version or "") else "main"
        ziel = (f"https://github.com/Nodvard/deck/blob/{tag}/docs/13-INSTALLATION.md"
                "#proxmox-installation-mit-einem-befehl")
        deck = f"Deck {tag.removeprefix('v')}" if tag != "main" else "Deck"
        label = (f"Proxmox installation instructions for {deck} (German)" if en else
                 f"Proxmox-Installationsanleitung für {deck}")
    else:
        ziele = {
            "deck-compose": ("loslegen.html#compose-start", "get-started.html#compose-start"),
            "dock-compose": ("dock.html#installieren", "dock.html#install"),
        }
        if sid not in ziele:
            return ""
        ziel = BASE + ("en/" if en else "") + ziele[sid][en]
        label = "Open Docker Compose instructions" if en else "Zur Docker-Compose-Anleitung"
    return f'<p><a href="{ziel}">{label}</a></p>'


def ohne_gewaehr(e, en):
    """Hinweis über dem Befehl: root-Rechte, vorher ansehen, keine Gewähr."""
    quelle = esc(e["ansehen"] or "#details")
    test = ("the real test only shows that the installation worked on a test system on that day." if en else
            "der Echttest zeigt nur, dass die Installation an diesem Tag auf einem Testsystem lief.")
    if e.get("ct"):
        lizenz = ('<a href="https://github.com/Nodvard/Nodvard.com/blob/main/scripts/LICENSE">'
                  + ("MIT License" if en else "MIT-Lizenz") + "</a>")
        text = (f'The installer runs with root privileges on your Proxmox host. <a href="{quelle}">Read it first</a> '
                f"and back up important data. The scripts are licensed under the {lizenz} and come without warranty; {test}"
                if en else
                f'Der Installer läuft mit root-Rechten auf deinem Proxmox-Host. <a href="{quelle}">Sieh ihn dir vorher an</a> '
                f"und sichere wichtige Daten. Die Skripte stehen unter der {lizenz} und kommen ohne Gewähr; {test}")
    elif e["typ"] == "docker":
        text = (f'The commands run with root privileges on your Docker host. <a href="{quelle}">Read the Compose file first</a> '
                f"and back up important data. It comes without warranty; {test}" if en else
                f'Die Befehle laufen mit root-Rechten auf deinem Docker-Host. <a href="{quelle}">Sieh dir die Compose-Datei vorher an</a> '
                f"und sichere wichtige Daten. Sie kommt ohne Gewähr; {test}")
    else:
        text = (f'The installer runs with root privileges on your Proxmox host. <a href="{quelle}">Read it first</a> '
                f"and back up important data. It comes without warranty; {test}" if en else
                f'Der Installer läuft mit root-Rechten auf deinem Proxmox-Host. <a href="{quelle}">Sieh ihn dir vorher an</a> '
                f"und sichere wichtige Daten. Er kommt ohne Gewähr; {test}")
    return f'<p class="scripts-gewaehr">{text}</p>'


def detail(e, en, related, app_daten, starter_sha256, starter_release=None):
    sid = e["id"]
    name = display_name(e, en)
    L = "en" if en else "de"
    reqs = "".join(f"<li>{esc(r)}</li>" for r in e["anforderungen_" + L])
    is_lxc = e["typ"] == "lxc"
    where = (("Run as root on the Proxmox node.", "Auf dem Proxmox-Knoten als root ausführen.") if is_lxc else
             ("Run as root on the Docker host.", "Auf dem Docker-Host als root ausführen."))
    signed_start = starter_befehl(e)
    fallback = veroeffentlichte_installation(sid, en, app_daten.get(sid, {}).get("version")) if not signed_start else ""
    signed = fallback or f'<p role="status">{freigabe_fehlt(en)}</p>'
    setup = ""
    if starter_release and not fallback:
        release_commit, minimum, release_sha256 = starter_release
        setup = starter_einrichten(sid, en, release_commit, release_sha256, minimum)
    if signed_start:
        quick = command(sid, "signed", "Start installation" if en else "Installation starten", signed_start, en)
        dry = command(sid, "signed-dry", "Dry run" if en else "Trockenlauf", starter_befehl(e, trocken=True), en)
        source = (f'<p><a href="#details">{"Source and checksums" if en else "Quelltext und Prüfsummen"}</a></p>'
                  if e["ansehen"] else "")
        signed = install_views(quick, source + dry, en)
    elif sid == "deck-lxc":
        label = "Install Deck" if en else "Deck installieren"
        signed = command(sid, "proxmox", label, deck_lxc_befehl(e), en) + fallback
    stand = (e["stand"] or "").rsplit("/", 1)[-1]
    ablauf = ""
    if e.get("ct"):
        ablauf = ("""    <ul>
      <li>It loads the shared library from <code>nodvard.com/scripts/lib/lxc.sh</code> and checks its SHA-256 checksum, which is written into the script. If the checksum does not match, it stops.</li>
      <li>It checks that it runs as root on a Proxmox VE node and that the node reaches the Debian package server.</li>
      <li>In a terminal it asks for container ID, host name, storage for the template and for the container, cores, memory, disk and network bridge, and Enter accepts the default shown. Without a terminal you must set <code>NS_CTID</code>, <code>NS_HOSTNAME</code>, <code>NS_TEMPLATE_STORAGE</code>, <code>NS_STORAGE</code>, <code>NS_CORES</code>, <code>NS_MEMORY</code>, <code>NS_DISK</code> and <code>NS_BRIDGE</code>.</li>
      <li>It uses DHCP by default. For a static address, set <code>NS_IP</code> and <code>NS_GATEWAY</code> together. Set <code>NS_DNS</code> if you need a specific name server.</li>
      <li>It picks the Debian 13 template that matches the architecture of the node, downloads it if needed and creates an unprivileged container that starts again after a restart of the node.</li>
      <li>It waits for DNS in the container, installs Docker and Docker Compose from the Debian packages, writes <code>/opt/%s/compose.yml</code> with fixed image versions and starts the services.</li>
      <li>At the end it shows the address, the port and the first step. With <code>NS_DRY_RUN=1</code> it only prints the planned commands.</li>
      <li>If something fails, it asks in a terminal whether to remove the new container. With <code>NS_REMOVE_ON_ERROR=1</code> it removes it, otherwise the container stays for troubleshooting.</li>
    </ul>
""" if en else """    <ul>
      <li>Es lädt die gemeinsame Bibliothek von <code>nodvard.com/scripts/lib/lxc.sh</code> und prüft ihre SHA-256-Prüfsumme, die im Skript steht. Stimmt sie nicht, bricht es ab.</li>
      <li>Es prüft, dass es als root auf einem Proxmox-VE-Knoten läuft und der Knoten den Debian-Paketserver erreicht.</li>
      <li>Im Terminal fragt es Container-ID, Hostname, Speicher für die Vorlage und für den Container, Kerne, Arbeitsspeicher, Platte und Netzwerkbrücke ab, und Enter übernimmt den angezeigten Wert. Ohne Terminal musst du <code>NS_CTID</code>, <code>NS_HOSTNAME</code>, <code>NS_TEMPLATE_STORAGE</code>, <code>NS_STORAGE</code>, <code>NS_CORES</code>, <code>NS_MEMORY</code>, <code>NS_DISK</code> und <code>NS_BRIDGE</code> setzen.</li>
      <li>Standardmäßig nutzt es DHCP. Für eine feste Adresse setze <code>NS_IP</code> und <code>NS_GATEWAY</code> gemeinsam. Mit <code>NS_DNS</code> kannst du einen bestimmten Nameserver wählen.</li>
      <li>Es wählt die Debian-13-Vorlage passend zur Architektur des Knotens, lädt sie bei Bedarf herunter und legt einen unprivilegierten Container an, der nach einem Neustart des Knotens wieder startet.</li>
      <li>Es wartet im Container auf DNS, installiert Docker und Docker Compose aus den Debian-Paketen, schreibt <code>/opt/%s/compose.yml</code> mit festen Image-Versionen und startet die Dienste.</li>
      <li>Am Ende zeigt es Adresse, Port und den ersten Schritt. Mit <code>NS_DRY_RUN=1</code> zeigt es nur die geplanten Befehle.</li>
      <li>Geht etwas schief, fragt es im Terminal, ob der neue Container entfernt werden soll. Mit <code>NS_REMOVE_ON_ERROR=1</code> entfernt es ihn, sonst bleibt er zur Fehlersuche erhalten.</li>
    </ul>
""") % esc(sid)
    gruppe = GRUPPE_PRO_KATEGORIE[e["kategorie"]]
    crumbs = brotkrumen(en, [("Nodvard Scripts", "./"), (GRUPPEN[gruppe][en], f"kategorie/{gruppe}.html"), (name, "")])
    related_links = ""
    if related:
        related_links = highlights(related, "Related apps" if en else "Ähnliche Apps", en)
    crumbs = crumbs.replace('href="./"', 'href="./" data-catalog-back', 1)
    note = '<p class="lang-note">The Deck and Dock app interfaces are currently in German.</p>' if en and not e.get("ct") else ""
    result = outcome(e, en)
    file_label = "View source" if en else "Quelltext ansehen"
    archiv = e["download_sha256"] != e["sha256"]
    if archiv:
        file_label += " (archive)" if en else " (Archiv)"
    hinweise = e.get("hinweise_" + L)
    if isinstance(hinweise, str):
        hinweise = [hinweise]
    hinweise_html = ""
    if hinweise:
        items = "".join(f"<li>{esc(hinweis)}</li>" for hinweis in hinweise)
        hinweise_html = f'<section class="scripts-detail-panel"><h2>{"Notes" if en else "Hinweise"}</h2><ul>{items}</ul></section>'
    label = "Customize in the generator" if en else "Im Generator anpassen"
    generator_link = ""
    if signed_start and e.get("ct"):
        generator_link = f'<a class="scripts-action" href="generator.html?skript={esc(sid)}">{ui_symbol("code")} {label}</a>'
    starter_check = "" if fallback else starter_pruefen(e, en, starter_sha256)
    changes_list = e.get("aenderungen", [])
    aenderungstitel = ("Änderungen", "Changes") if changes_list else ("Skriptstand", "Script revision")
    anchors = [("install", AKTIONEN["install"])]
    if e.get("ct"):
        anchors.append(("maintenance", ("Wartung", "Maintenance")))
    anchors.append(("details", ("Details", "Details")))
    if e.get("messung"):
        anchors.append(("measurements", ("Messwerte", "Measurements")))
    testverlauf = testverlauf_html(e, en)
    if changes_list or testverlauf:
        anchors.append(("changes", aenderungstitel))
    tabs = "".join(f'<li><a href="#{key}">{labels[en]}</a></li>' for key, labels in anchors)

    snapshot = app_daten.get(sid, {})
    license_name = esc(e["app_lizenz"])
    app_url = BASE + "en/" if en and sid.startswith("deck-") else e["webseite"]
    if en and sid == "deck-compose":
        docs_url = BASE + "en/get-started.html"
    elif en and sid == "dock-compose":
        app_url = BASE + "en/dock.html"
        docs_url = "https://github.com/Nodvard/Dock/blob/main/README.en.md"
    else:
        docs_url = e["doku"]

    def external(url, label):
        return f'<a href="{esc(url)}">{esc(label)} {ui_symbol("external")}</a>'

    def version_link(key, url_key):
        if not snapshot.get(key):
            return ""
        url = snapshot.get(url_key)
        return external(url, snapshot[key]) if url else esc(snapshot[key])

    version_value = version_link("version", "versionsquelle")
    if sid == "ollama":
        teile = []
        if version_value:
            teile.append(f"Ollama {version_value}")
        if ui_ver := version_link("version_oberflaeche", "versionsquelle_oberflaeche"):
            teile.append(f"Open WebUI {ui_ver}")
        version_value = "<br>".join(teile)
    source_name = urlsplit(e["quellcode"]).path.strip("/")
    source = external(e["quellcode"], source_name)
    if (stars := snapshot.get("sterne")) is not None:
        stars = ((stars + 50) // 100) * 100 if stars >= 1000 else stars
        amount = f"{stars:,}" if en else f"{stars:,}".replace(",", ".")
        approximate = stars >= 1000 or snapshot.get("sterne_gerundet")
        prefix = ("About " if en else "Rund ") if approximate else ""
        visible = f"≈ {amount}" if approximate else amount
        source += f'<span class="scripts-stars" aria-label="{prefix}{amount} GitHub {"stars" if en else "Sterne"}">{ui_symbol("star")} {visible}</span>'
    version_label = "Latest version from the project" if en else "Neueste Version laut Projekt"
    if not snapshot.get("version") and e["typ"] == "docker" and e.get("version"):
        version_label = "Image tag" if en else "Image-Tag"
        version_value = f'<code>{esc(e["version"])}</code>'
    app_facts = []
    if version_value:
        app_facts.append((version_label, version_value))
    app_facts.extend([("License" if en else "Lizenz", license_name),
                      ("Website" if en else "Webseite", external(app_url, urlsplit(app_url).netloc.removeprefix("www."))),
                      ("Docs" if en else "Doku", external(docs_url, "Open" if en else "Öffnen")),
                      (("Image source" if en else "Quellcode des Images") if sid == "minecraft" else
                       ("Source" if en else "Quellcode"), source)])
    if e.get("quellcode_oberflaeche"):
        app_facts.append(("Web interface" if en else "Weboberfläche",
                          external(e["quellcode_oberflaeche"], "Open WebUI")))
    if e.get("quellcode_app"):
        app_facts.append(("Game license" if en else "Spiel-Lizenz", external(e["quellcode_app"], "Minecraft EULA")))

    date_added = zeit(e["hinzugefuegt"], en)
    date_changed = zeit(e["geaendert"], en)
    script_facts = [("Category" if en else "Kategorie", f'<a href="kategorie/{esc(gruppe)}.html">{esc(GRUPPEN[gruppe][en])}</a>'),
                    ("Origin" if en else "Herkunft", esc(HERKUNFT[e["herkunft"]][en]) if e["herkunft"] != "nodvard" else
                     f'<a href="docs/#{"verified" if en else "geprueft"}">{esc(HERKUNFT["nodvard"][en])}</a>'),
                    ("Added" if en else "Hinzugefügt", date_added),
                    ("Last updated" if en else "Zuletzt geändert", date_changed),
                    ("Current SHA-256" if en else "Aktueller SHA-256-Wert",
                     f'<code class="scripts-checksum">{esc(e["sha256"])}</code>')]
    if e["ansehen"]:
        script_facts.insert(-1, ("File" if en else "Datei", external(e["ansehen"], file_label)))
    if stand:
        script_facts.insert(-1, ("Installer revision" if en else "Stand des Installers", external(e["stand"], stand[:12])))
    if release_commit := e.get("release_commit"):
        script_facts.insert(-1, ("Starter release revision" if en else "Freigabestand des Starters",
                                 external(SCRIPT_REPO + release_commit, release_commit[:12])))
    for info in images(e):
        ref = info["image"] + (":" + info["version"] if info.get("version") else "")
        script_facts.append(("Image", f'<code class="scripts-image-ref">{image_ref(ref)}</code>'))
    if archiv:
        script_facts.append(("Archive SHA-256" if en else "SHA-256 des Archivs",
                             f'<code class="scripts-checksum">{esc(e["download_sha256"])}</code>'))
    architecture = e.get("architektur") or ("x86-64 / ARM64" if e["typ"] == "docker" else
                                          ("Template for the node architecture" if en else "Vorlage passend zum Knoten"))
    notes = "".join(f'<li>{zeit(item["datum"], en)} <span>{esc(item[L])}</span></li>' for item in changes_list[:3])
    history_html = f'<ul class="scripts-changelog">{notes}</ul>' if notes else ""
    history_html += testverlauf
    history_section = (f'<section class="scripts-detail-panel scripts-changes" id="changes"><h2>{aenderungstitel[en]}</h2>'
                       f'{history_html}</section>') if history_html else ""
    script_facts.extend((("System", esc(target(e, en))), ("Architecture" if en else "Architektur", esc(architecture))))
    wartung = ""
    if e.get("ct"):
        wartung_intro = (
            "Updates, backups and removal also run through the starter on the Proxmox node. "
            "Before updating, Proxmox creates a snapshot if the storage supports it; removing asks for the CT ID in the terminal." if en else
            "Aktualisieren, sichern und entfernen laufen ebenfalls über den Starter auf dem Proxmox-Knoten. "
            "Vor einem Update legt Proxmox bei geeignetem Speicher einen Snapshot an; zum Entfernen bestätigst du die CT-ID im Terminal."
        )
        wartung = (f'<section class="scripts-detail-panel" id="maintenance"><h2>{"Maintenance" if en else "Wartung"}</h2>'
                   f'<p>{wartung_intro}</p>'
                   f'<details class="scripts-requirements scripts-maintenance-detail">'
                   f'<summary>{"Update, back up and remove" if en else "Aktualisieren, sichern und entfernen"}</summary>'
                   f'{wartungsabschnitte(e, en)}</details></section>')
    testversion = ""
    if sid == "deck-lxc":
        getestet = esc(e["test_version"])
        testversion = (f'<p>Last real test: {getestet} ({datum(e["getestet"], en)}).</p>' if en else
                       f'<p>Letzter Echttest: {getestet} ({datum(e["getestet"], en)}).</p>')

    issue_title = f"[Scripts] {name}"
    issue_body = (f"Script: {sid}\nGuide: {BASE}{'en/' if en else ''}scripts/{sid}.html\n\n"
                  "What happened?\n\nSteps to reproduce\n\nProxmox or Docker version\n" if en else
                  f"Skript: {sid}\nAnleitung: {BASE}scripts/{sid}.html\n\n"
                  "Was ist passiert?\n\nSchritte zum Nachstellen\n\nProxmox- oder Docker-Version\n")
    issue = "https://github.com/Nodvard/Nodvard.com/issues/new?" + urlencode(
        {"title": issue_title, "body": issue_body})
    share_label = "Share" if en else "Teilen"
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-detail" data-detail="{esc(sid)}">
  {crumbs}
  <header class="scripts-detail-head">
    {app_logo(sid, 72)}
    <div class="scripts-detail-title">
      <h1>{esc(name)}</h1>
      <p class="scripts-detail-type">{esc(install_type(e, en))}</p>
    </div>
    <div class="scripts-detail-actions">
      <a class="btn btn-main scripts-primary" href="#install">{'Go to commands' if en else 'Zum Befehl'} {ui_symbol('arrow')}</a>
      {favorit(sid, en)}
      <button type="button" class="scripts-action" data-share data-copied="{'Link copied.' if en else 'Link kopiert.'}"
        aria-label="{share_label}" title="{share_label}" hidden>{ui_symbol('share')}</button>
      <span role="status" data-share-status></span>
    </div>
  </header>
  {testband(en, e)}
  {auf_einen_blick(e, en)}
  <nav class="scripts-detail-tabs" aria-label="{'On this page' if en else 'Auf dieser Seite'}"><ul>{tabs}</ul></nav>
  <div class="scripts-detail-layout">
    <section class="prose docs scripts-detail-main scripts-detail-panel scripts-detail-about" id="about">
        <h2>{'About' if en else 'Über'}</h2>
        <p>{esc(detail_intro(e, en))}</p>
        <p>{esc(e["beschreibung_lang_" + L])}</p>
        {note}
    </section>
    <div class="prose docs scripts-detail-main">
      <section class="scripts-detail-panel" id="install">
        <h2>{'Install' if en else 'Installieren'}</h2>
        <p>{where[not en]}</p>
        {ohne_gewaehr(e, en)}
        {signed}
        {f'<p class="scripts-generator-link">{generator_link}</p>' if generator_link else ''}
        {setup}
        {testversion}
        <details class="scripts-requirements"><summary>{'All requirements' if en else 'Alle Voraussetzungen'}</summary><ul>{reqs}</ul></details>
        {starter_check}
      </section>
      {hinweise_html}
      <section class="scripts-detail-panel scripts-outcome">
        {result}
      </section>
      {wartung}
      {faq_block(e, en)}
    </div>
    <section class="scripts-detail-aside" id="details" aria-labelledby="scripts-detail-facts">
      <h2 id="scripts-detail-facts">Details</h2>
      <section><h3>{ui_symbol('app')} App</h3>{faktliste(app_facts)}</section>
      <section><h3>{ui_symbol('code')} {'Script' if en else 'Skript'}</h3>{faktliste(script_facts)}</section>
      <p class="scripts-report"><a href="{esc(issue)}">{'Report a problem' if en else 'Problem melden'}</a></p>
    </section>
    <div class="prose docs scripts-detail-main scripts-detail-tail">
      {messung_html(e, en)}
      {history_section}
      {f'<details class="scripts-requirements"><summary>{"How the script works" if en else "So arbeitet das Skript"}</summary>{ablauf}</details>' if ablauf else ''}
      {f'<p><a href="docs/#{("how-it-works" if en else "ablauf")}">{"LXC installer docs" if en else "Doku zu den LXC-Installern"}</a></p>' if ablauf else ''}
      {related_links}
      {deck_hinweis(e, en)}
    </div>
  </div>
</div>
</main>"""


def command(sid, key, heading, value, en, show_prompt=True):
    cid = esc(f"cmd-{sid}-{key}")
    copy, done = ("Copy", "Copied") if en else ("Kopieren", "Kopiert")
    assignment = r'(?:NS|DECK)_[A-Z0-9_]+=(?:"[^"\n]*"|[^ "\n]+)'
    value = re.sub(rf"(?m)^(?:{assignment} )+", lambda m: re.sub(
        rf"({assignment}) ", lambda part: part[1] + " \\\n  ", m[0]), value)
    prompt = 'root@docker:~#' if key != 'setup' and sid.endswith('-compose') else 'root@pve:~#'
    prompt_html = f'<span class="scripts-prompt" aria-hidden="true">{prompt}</span>' if show_prompt else ""
    return f"""<div class="cmd scripts-terminal">
      <div class="cmd-head"><span class="scripts-command-label">{esc(heading)}</span><span class="sr" role="status"></span>
        {prompt_html}
        <button type="button" class="btn btn-alt" aria-label="{esc(heading)} {'copy' if en else 'kopieren'}" data-done="{done}" hidden data-copy="{cid}">{copy}</button></div>
      <pre tabindex="0" aria-label="{esc(heading)}"><code id="{cid}"{" data-live-command" if sid == "generator" else ""}>{esc(value)}</code></pre>
    </div>"""


def einrichtungstext(text):
    teile = re.split(r"`([^`]+)`(?:[ \t]*([.,;:!?]))?", text)
    ausgabe = [esc(teile[0])]
    for wert, satzzeichen, nachtext in zip(teile[1::3], teile[2::3], teile[3::3]):
        attrs = ' class="script-code-end"' if satzzeichen else ""
        ausgabe.append(f"<code{attrs}>{esc(wert)}</code>{satzzeichen or ''}{esc(nachtext)}")
    return "".join(ausgabe)


def outcome(e, en):
    heading = "<h2>After installation</h2>" if en else "<h2>Nach der Installation</h2>"
    sid = e["id"]
    first_commands = {
        "pihole": ("Webpasswort setzen", "Set web password", "docker compose exec pihole pihole setpassword"),
        "paperless-ngx": ("Admin-Konto anlegen", "Create admin account", "docker compose exec paperless createsuperuser"),
        "prometheus": ("Konfiguration laden", "Reload configuration", "cd /opt/prometheus && docker compose restart"),
        "qbittorrent": ("Startpasswort anzeigen", "Show initial password", "cd /opt/qbittorrent && docker compose logs qbittorrent"),
        "vaultwarden": ("Vaultwarden neu starten", "Restart Vaultwarden", "cd /opt/vaultwarden && docker compose up -d"),
        "deck-compose": ("Einrichtungscode anzeigen", "Show setup code", "docker compose logs nodvard-deck"),
        "deck-lxc": ("Einrichtungscode anzeigen", "Show setup code",
                     "pct exec <CTID> -- sh -c 'cd /opt/nodvard-deck && docker compose logs nodvard-deck'"),
        "dock-compose": ("Einrichtungscode anzeigen", "Show setup code", "docker compose logs nodvard-dock"),
    }
    first_block = ""
    if sid in first_commands:
        de, english, first = first_commands[sid]
        first_block = command(sid, "first", english if en else de, first, en, show_prompt=False)
    if steps := e.get("nach_installation_" + ("en" if en else "de")):
        docs = "App documentation" if en else "Doku der App"
        items = [einrichtungstext(step) for step in steps]
        items[0] += first_block
        return heading + "<ol>" + "".join(f"<li>{item}</li>" for item in items) + f'</ol><p><a href="{esc(e["doku"])}">{docs}</a></p>'
    if sid in SONDER:
        host = "&lt;your-server&gt;" if en else "&lt;dein-server&gt;"
        if sid == "deck-lxc":
            host = "&lt;container-ip&gt;"
            where = ("Run the command on the Proxmox node and replace <code>&lt;CTID&gt;</code> with the container ID." if en else
                     "Führe den Befehl auf dem Proxmox-Knoten aus. Ersetze <code>&lt;CTID&gt;</code> durch die Container-ID.")
        else:
            where = ("Run the command in the directory containing the Compose file." if en else
                     "Führe den Befehl im Verzeichnis der Compose-Datei aus.")
        result = (f"Open <code>http://{host}:8080</code> in your browser and fetch the setup code. {where}" if en else
                  f"Öffne <code>http://{host}:8080</code> im Browser und hole den Einrichtungscode. {where}")
    else:
        info = e.get("echttest") or {}
        if info:
            port = esc(info["port"])
            proto = info.get("protokoll", "http")
            if info.get("ziel") == "loopback":
                host = "127.0.0.1"
            else:
                host = "&lt;container-ip&gt;"
            prefix = f"{proto}://" if proto in ("http", "https") else ""
            address = f"<code>{prefix}{host}:{port}{esc(info.get('pfad', ''))}</code>"
            if sid == "vaultwarden":
                address = f"<code>{host}:{port}</code>"
            result = (f"Use {address} as the service address." if en else f"Verwende {address} als Dienstadresse.")
            if info.get("ziel") == "loopback":
                result = (f"Use {address} inside the container." if en else
                          f"Nutze {address} innerhalb des Containers.")
            first = e.get("erster_schritt_" + ("en" if en else "de"))
            result += " " + einrichtungstext(first) if first else ""
        else:
            result = ("Use the address and first step printed by the installer." if en
                      else "Nutze die Adresse und den ersten Schritt, die der Installer ausgibt.")
    return f"{heading}<p>{result}</p>{first_block}"


def dokulink(anchor, en):
    return f'<p class="script-section-doc"><a href="docs/#{anchor}">{"Section documentation" if en else "Doku zum Abschnitt"}</a></p>'


def feldhilfe(name, label, en):
    text = f"Documentation for {label}" if en else f"Doku zu {label}"
    return f'<a class="script-field-help" href="docs/#{name}" aria-label="{esc(text)}" title="{esc(text)}">?</a>'


def eingabefelder(felder, en, optional=()):
    teile = []
    for name, muster, tastatur, labels, hilfe in felder:
        default_help = ""
        if name in optional:
            default_help = (" Leave blank to choose on the node." if en
                            else " Leer lassen, um am Knoten auszuwählen.")
        hint = "" if name in {"NS_CORES", "NS_MEMORY", "NS_DISK"} else hilfe[en] + default_help
        memory_help = ' data-ram-value' if name == "NS_MEMORY" else ""
        teile.append(f"""      <div class="script-field">
        <div class="script-field-label"><label for="{name}">{labels[en]}</label>{feldhilfe(name, labels[en], en)}</div>
        <input id="{name}" name="{name}" inputmode="{tastatur}" data-pattern="{esc(muster)}" aria-describedby="{name}-help {name}-error">
        <small id="{name}-help" data-hint="{esc(hilfe[en])}"{memory_help}>{hint}</small>
        <small class="script-error" id="{name}-error" aria-live="polite"></small>
      </div>""")
    return "\n".join(teile)


def generator(eintraege, en):
    groups = []
    for _, label, members in kategorie_gruppen(eintraege, en):
        links = "".join(f'<li><a href="{esc(e["id"])}.html">{esc(display_name(e, en))}</a></li>'
                        for e in members)
        groups.append(f'<details><summary>{label}</summary><ul>{links}</ul></details>')
    intro = ("Choose a script and prepare the commands for your installation."
             if en else "Wähle ein Skript und bereite die Befehle für deine Installation vor.")
    pruefung = ("The installer checks the CT ID and available storage on the node. It prompts for these values if you leave them blank."
                if en else "Der Installer prüft die CT-ID und den verfügbaren Speicher am Knoten. Leere Werte fragt er dort ab.")
    network_msg = {
        "required": ("Gib einen Wert ein.", "Enter a value."),
        "subnet": ("Gib eine andere IPv4-Adresse im selben Subnetz ein.", "Enter a different IPv4 address in the same subnet."),
        "host": ("Gib eine Hostadresse ein. Netz- und Broadcastadressen sind bei Präfixen unter /31 reserviert.",
                 "Enter a host address. Network and broadcast addresses are reserved for prefixes below /31."),
    }
    messages = " ".join(f'data-{key}="{label[en]}"' for key, label in network_msg.items())
    start = command("generator", "start", "Starter command" if en else "Starter-Befehl", "", en)
    dry = command("generator", "dry", "Dry run" if en else "Trockenlauf", "", en)
    quick = f'<div data-step="start">{start}</div>'
    steps = (f'<p><a data-generator-source href="./">{"Source and checksums" if en else "Quelltext und Prüfsummen"}</a></p>'
             f'<div data-step="dry">{dry}</div>')
    optional = ("NS_CTID", "NS_STORAGE", "NS_TEMPLATE_STORAGE")
    aktionen = "".join(f'<button type="button" class="scripts-action" data-aktion="{key}" '
                       f'aria-pressed="{"true" if key == "install" else "false"}">{label[en]}</button>'
                       for key, label in AKTIONEN.items())
    wartungstexte = "".join(f'<p data-wartung="{key}" hidden>{label[en]}</p>' for key, label in WARTUNG.items())
    examples = {e["id"]: e for e in eintraege}
    example_links = "".join(
        f'<li><a href="{sid}.html" data-generator-example="{sid}">{app_logo(sid)}'
        f'<span><strong>{esc(display_name(examples[sid], en))}</strong><small>{esc(install_type(examples[sid], en))}</small></span>{ui_symbol("arrow")}</a></li>'
        for sid in ("jellyfin", "pihole", "adguard-home", "home-assistant", "nextcloud", "paperless-ngx")
        if sid in examples)
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-guide script-generator">
  <header class="page-head">
    <h1>{'Command generator' if en else 'Befehlsgenerator'}</h1>
    <p class="lead">{intro}</p>
  </header>
  <noscript>
    <p>{'Choose a category and script for the standard commands and instructions.' if en else 'Wähle eine Kategorie und ein Skript für die Standardbefehle und die Anleitung.'}</p>
    <div class="script-fallback">{''.join(groups)}</div>
  </noscript>
  <div class="script-picker" data-picker hidden>
    <div class="script-combobox">
      <label for="generator-search">{'Search scripts' if en else 'Skript suchen'}</label>
      <div class="script-combobox-input">
      <input id="generator-search" type="text" role="combobox" aria-autocomplete="list" aria-haspopup="listbox"
             aria-controls="generator-suggestions" aria-expanded="false" aria-describedby="generator-matches"
             placeholder="{'Name, category, port or image' if en else 'Name, Kategorie, Port oder Image'}" autocomplete="off" spellcheck="false">
      <button type="button" class="scripts-action" data-generator-clear aria-label="{'Clear search' if en else 'Suche leeren'}" hidden>{ui_symbol('close')}</button>
      </div>
      <div class="script-suggestions" id="generator-suggestions" role="listbox" aria-label="{'Script suggestions' if en else 'Skriptvorschläge'}" hidden></div>
      <p class="sr" id="generator-matches" role="status" data-one="{'1 suggestion' if en else '1 Vorschlag'}"
         data-many="{{n}} {'suggestions' if en else 'Vorschläge'}"
         data-no-matches="{'No matching scripts.' if en else 'Keine passenden Skripte.'}"></p>
    </div>
    <details class="script-picker-category">
      <summary>{'Choose by category' if en else 'Nach Kategorie wählen'}</summary>
      <div>
        <label for="generator-category">{'Category' if en else 'Kategorie'}</label>
        <select id="generator-category"><option value="">{'Choose a category' if en else 'Kategorie wählen'}</option></select>
        <label for="generator-option">{'Script' if en else 'Skript'}</label>
        <select id="generator-option" disabled><option value="">{'Choose a script' if en else 'Skript wählen'}</option></select>
      </div>
    </details>
  </div>
  <section class="script-generator-examples" data-generator-examples>
    <h2>{'Quick picks' if en else 'Schnellwahl'}</h2>
    <ul>{example_links}</ul>
  </section>
  <div class="script-generator-layout" data-generator-layout data-panel="commands" hidden>
    <section class="script-selection" aria-label="{'Selected script' if en else 'Gewähltes Skript'}">
      <header class="scripts-detail-head">{app_logo('', 72)}
        <div class="scripts-detail-title"><h2 data-selected="name"></h2>
          <p class="scripts-detail-type" data-selected="type"></p></div>
      </header>
      <p class="script-selection-resources" data-setting-summary data-selected="resource"></p>
      <div class="script-selection-links">
      <details class="script-selection-details">
        <summary>{'Ports, settings and test status' if en else 'Ports, Einstellungen und Prüfstatus'}</summary>
      <dl class="script-facts">
        <div data-setting-summary><dt>{'Host name and CT ID' if en else 'Hostname und CT-ID'}</dt><dd data-settings-host></dd></div>
        <div data-setting-summary><dt>{'Network' if en else 'Netzwerk'}</dt><dd data-settings-network></dd></div>
        <div data-setting-summary><dt>{'Container and template storage' if en else 'Container- und Vorlagenspeicher'}</dt><dd data-settings-storage></dd></div>
        <div><dt>Ports</dt><dd data-selected="ports"></dd></div>
      </dl>
      <p data-standard hidden>{'This entry uses the standard commands from its guide.' if en else 'Dieser Eintrag verwendet die Standardbefehle aus der Anleitung.'}</p>
      {testband(en)}
      </details>
      <a data-generator-detail href="./">{'View details' if en else 'Zur Detailseite'}</a>
      </div>
      <div class="script-action-tabs" data-action-tabs role="group" aria-label="{'Script action' if en else 'Skriptaktion'}" hidden>{aktionen}</div>
    </section>
    <div class="script-mobile-switch" role="group" aria-label="{'Generator sections' if en else 'Generatorbereiche'}">
      <button type="button" data-panel="commands" aria-controls="generator-befehle" aria-pressed="true">{'Commands' if en else 'Befehle'}</button>
      <button type="button" data-panel="settings" aria-controls="generator-einstellungen" aria-pressed="false">{'Settings' if en else 'Einstellungen'}</button>
    </div>
    <div class="script-output" id="generator-befehle" tabindex="-1">
      <h2>{'Installation commands' if en else 'Installationsbefehle'}</h2>
      <p class="script-run-location" data-proxmox>{'Run as root on the Proxmox node.' if en else 'Auf dem Proxmox-Knoten als root ausführen.'}</p>
      <p class="script-run-location" data-docker hidden>{'Run as root on the Docker host.' if en else 'Auf dem Docker-Host als root ausführen.'}</p>
      <p class="scripts-gewaehr">{'The installers run with root privileges. Read them first on their detail page and back up important data. They come without warranty; the real test only shows that the installation worked on a test system on that day.' if en else 'Die Installer laufen mit root-Rechten. Sieh sie dir vorher auf ihrer Detailseite an und sichere wichtige Daten. Sie kommen ohne Gewähr; der Echttest zeigt nur, dass die Installation an diesem Tag auf einem Testsystem lief.'}</p>
      <p data-invalid-command role="status" hidden>{'Correct the highlighted fields to see the dry run and start commands.' if en else 'Korrigiere die markierten Felder, um Probelauf und Startbefehl zu sehen.'}</p>
      <p data-release-unavailable role="status">{freigabe_fehlt(en)}</p>
      <div data-release-commands hidden>{quick}
        <details class="script-command-steps">
          <summary>{'Individual steps' if en else 'Einzelschritte'}</summary>
          {steps}
        </details>
      </div>
      <p class="script-starter-links" data-release-ready hidden>{starter_hinweis(en)} <a data-generator-starter-check href="./">{"Verify the starter" if en else "Starter prüfen"}</a>.</p>
      <div class="script-share" data-settings-share>
        <button type="button" class="scripts-action" data-copy-settings aria-describedby="generator-share-help"
                data-copied="{'Link copied.' if en else 'Link kopiert.'}">{'Copy settings link' if en else 'Einstellungslink kopieren'}</button>
        <p id="generator-share-help">{'The address contains these settings. Share it only if the values can be public.' if en else 'Die Adresse enthält diese Einstellungen. Teile sie nur, wenn die Werte öffentlich sein dürfen.'}</p>
        <p role="status"></p>
      </div>
    </div>
    <details class="script-settings" id="generator-einstellungen">
    <summary>{'Customize settings' if en else 'Einstellungen anpassen'}</summary>
    <form class="script-form" data-generator {messages} autocomplete="off" novalidate
          data-on-node="{'Choose on the node' if en else 'Am Knoten wählen'}"
          data-automatic-storage="{'Automatic on the node' if en else 'Automatisch am Knoten'}"
          data-disk-label="{'disk' if en else 'Platte'}">
      <div class="script-form-head">
        <h2>{'Installation settings' if en else 'Installationseinstellungen'}</h2>
        <div class="script-setting-tools">
          <button type="button" class="script-reset" data-generator-reset>{'Reset' if en else 'Zurücksetzen'}</button>
          <button type="button" class="btn script-mobile-command-link" data-to-commands>{'Go to commands' if en else 'Zu den Befehlen'}</button>
        </div>
      </div>
      <fieldset class="script-settings-card" aria-labelledby="generator-basics">
        <h3 id="generator-basics">{'Basics' if en else 'Grundlagen'}</h3>
{eingabefelder(FELDER[:2], en, optional)}
      </fieldset>
      <fieldset class="script-settings-card" aria-labelledby="generator-resources">
        <h3 id="generator-resources">{'Resources' if en else 'Ressourcen'}</h3>
{eingabefelder(FELDER[2:5], en)}
        <p class="note-small" data-ram-hint hidden></p>
      </fieldset>
      <details class="script-settings-part"><summary>{'Network' if en else 'Netzwerk'}</summary>
      <fieldset data-network aria-label="{'Network' if en else 'Netzwerk'}">
        <div class="script-field">
          <div class="script-field-label"><label for="generator-ip-mode">{'IPv4 configuration' if en else 'IPv4-Konfiguration'}</label>{feldhilfe("NS_IP", "IPv4", en)}</div>
          <select id="generator-ip-mode"><option value="dhcp">DHCP</option><option value="static">{'Static IP' if en else 'Feste IP'}</option></select>
        </div>
{eingabefelder(FELDER[5:6], en)}
        <div class="script-network-fields" data-static hidden>
{eingabefelder(NETZWERKFELDER, en)}
        </div>
      </fieldset>
      </details>
      <details class="script-settings-part"><summary>{'Storage' if en else 'Speicher'}</summary>
      <fieldset aria-label="{'Storage' if en else 'Speicher'}">
{eingabefelder(FELDER[6:], en, optional)}
      </fieldset>
      </details>
      <details class="script-settings-part"><summary>{'Dry run and error handling' if en else 'Trockenlauf und Fehlerbehandlung'}</summary>
      <fieldset aria-label="{'Dry run and error handling' if en else 'Trockenlauf und Fehlerbehandlung'}">
        <div class="script-field">
          <div class="script-field-label"><label class="script-check" for="NS_DRY_RUN"><input type="checkbox" id="NS_DRY_RUN" name="NS_DRY_RUN" value="1">
            {'Use dry run for the start command' if en else 'Startbefehl als Trockenlauf ausgeben'}</label>{feldhilfe("NS_DRY_RUN", "Trockenlauf" if not en else "dry run", en)}</div>
        </div>
        <div class="script-field">
          <div class="script-field-label"><label for="NS_REMOVE_ON_ERROR">{'Cleanup on failure' if en else 'Aufräumen bei Fehler'}</label>{feldhilfe("NS_REMOVE_ON_ERROR", "Fehlerbehandlung" if not en else "cleanup on failure", en)}</div>
          <select id="NS_REMOVE_ON_ERROR" name="NS_REMOVE_ON_ERROR">
            <option value="">{'Ask in the terminal' if en else 'Im Terminal nachfragen'}</option>
            <option value="0">{'Keep the container' if en else 'Container behalten'}</option>
            <option value="1">{'Remove the new container' if en else 'Neuen Container entfernen'}</option>
          </select>
        </div>
      </fieldset>
      </details>
      <fieldset class="script-settings-card" data-app-settings aria-labelledby="generator-app-options" hidden>
        <h3 id="generator-app-options">{'App options' if en else 'App-Optionen'}</h3>
        <div class="script-app-fields" data-app-fields></div>
        {dokulink("app-variablen" if not en else "app-variables", en)}
      </fieldset>
      <p class="note-small">{pruefung}</p>
    </form>
    </details>
    <section class="script-maintenance scripts-detail-panel" data-maintenance hidden>
      <p data-maintenance-unavailable role="status">{freigabe_fehlt(en)}</p>
      <h2 data-action-title></h2>
      <p class="script-run-location">{'Run as root on the Proxmox node.' if en else 'Auf dem Proxmox-Knoten als root ausführen.'}</p>
      {wartungstexte}
      <div class="script-maintenance-fields">
        <div class="script-field"><label for="maintenance-ctid">{'Existing CT ID' if en else 'Bestehende CT-ID'}</label>
          <input id="maintenance-ctid" inputmode="numeric" required pattern="[1-9][0-9]{{2,8}}" aria-describedby="maintenance-ctid-help">
          <small id="maintenance-ctid-help">{'Enter 3 to 9 digits, starting at 100.' if en else 'Gib 3 bis 9 Ziffern ein, ab 100.'}</small></div>
        <div class="script-field" data-backup-field hidden><label for="maintenance-storage">{'Backup storage' if en else 'Sicherungsspeicher'}</label>
          <input id="maintenance-storage" required pattern="[a-zA-Z0-9][a-zA-Z0-9_.\\-]*" aria-describedby="maintenance-storage-help">
          <small id="maintenance-storage-help">{'Proxmox storage ID with backup content enabled.' if en else 'ID eines Proxmox-Speichers mit aktivierten Sicherungen.'}</small></div>
      </div>
      <div data-maintenance-command hidden>{command('generator', 'maintenance', 'Start command' if en else 'Startbefehl', '', en)}</div>
    </section>
  </div>
  <p class="script-generator-docs"><a href="{'docs/#dry-run' if en else 'docs/#trockenlauf'}">{'Variables and dry run in the docs' if en else 'Variablen und Trockenlauf in der Doku'}</a></p>
</div>
</main>"""



def restrisiken(en):
    if en:
        return """    <section class="script-risk">
      <h2 id="what-we-cannot-prevent">What we cannot prevent</h2>
      <ul>
        <li><strong>Commands on the website.</strong> If someone takes over the site, they could replace the command, download link or checksum. A changed command could run code as root before the starter checks the signature.</li>
        <li><strong>Nightly tests.</strong> Submissions run after review and merge. The installer runs as root before the test container exists. Whoever controls the repository can change both the installer and its checksum.</li>
        <li><strong>Starter fingerprint.</strong> The site and its GitHub fingerprint share a repository. Keep a copy of the starter you checked and compare new versions with the fingerprint published on X (@Nodvard).</li>
      </ul>
    </section>"""
    return """    <section class="script-risk">
      <h2 id="was-wir-nicht-verhindern-koennen">Was wir nicht verhindern können</h2>
      <ul>
        <li><strong>Befehle auf der Webseite.</strong> Wer die Webseite übernimmt, könnte Befehl, Download-Link oder Prüfsumme austauschen. Ein veränderter Befehl könnte Code als root ausführen, bevor der Starter die Signatur prüft.</li>
        <li><strong>Nächtliche Echttests.</strong> Einreichungen laufen nach Prüfung und Merge. Der Installer läuft als root, bevor der Testcontainer angelegt wird. Wer das Repository kontrolliert, kann Installer und Prüfsumme gemeinsam ändern.</li>
        <li><strong>Fingerabdruck des Starters.</strong> Die Webseite und der Fingerabdruck auf GitHub teilen dasselbe Repository. Hebe einen geprüften Starter auf und vergleiche neue Versionen mit dem Fingerabdruck auf X (@Nodvard).</li>
      </ul>
    </section>"""


def sicherheitsseite(en):
    einrichtung = (f"Open “{starter_einrichtung_titel(en)}” under Install on the detail page. Run the block as root in "
                   "the Proxmox shell. It downloads the starter from the fixed GitHub release commit, checks its SHA-256 "
                   f"fingerprint and installs it at <code>{STARTER_PATH}</code>. It creates "
                   "<code>/etc/nodvard-scripts/minimum-release</code> or raises it to the signed release number." if en else
                   f"Öffne auf der Detailseite unter Installieren „{starter_einrichtung_titel(en)}“. Führe den Block "
                   "als root in der Proxmox-Shell aus. Er lädt den Starter vom festen GitHub-Release-Commit, prüft seinen "
                   f"SHA-256-Fingerabdruck und legt ihn unter <code>{STARTER_PATH}</code> ab. "
                   "Er legt <code>/etc/nodvard-scripts/minimum-release</code> an oder hebt die Nummer auf den signierten Release-Stand an.")
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-guide">
  <header class="page-head"><h1>{'Security' if en else 'Sicherheit'}</h1></header>
  <article class="prose docs">
    <h2>{'One-time setup' if en else 'Einmal-Einrichtung'}</h2>
    <p>{einrichtung}</p>
{restrisiken(en)}
  </article>
</div>
</main>"""


def doku(en, example=None):
    sprache = "en" if en else "de"
    inhalt = rd(f"tools/scripts_doku.{sprache}.inc").rstrip().replace("    <!-- restrisiken -->", restrisiken(en))
    dry = maintenance = ""
    if example and starter_befehl(example):
        dry = command("docs", "dry", "Pi-hole dry run" if en else "Pi-hole im Trockenlauf",
                      "NS_CTID=123 NS_HOSTNAME=pihole NS_CORES=1 NS_MEMORY=1024 NS_DISK=8 "
                      "NS_BRIDGE=vmbr0 NS_STORAGE=local-lvm NS_TEMPLATE_STORAGE=local "
                      + starter_befehl(example, trocken=True), en)
        maintenance = "\n".join(
            command("docs", action, (f"{AKTIONEN[action][en]} Pi-hole" if en else f"Pi-hole {AKTIONEN[action][en].lower()}"),
                    "NS_CTID=123 " + ("NS_BACKUP_STORAGE=backup " if action == "sichern" else "")
                    + starter_befehl(example, action), en)
            for action in WARTUNG
        )
    inhalt = inhalt.replace("<!-- starter-trockenlauf -->", dry).replace("<!-- starter-wartung -->", maintenance)
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-guide">
{inhalt}
</div>
</main>"""


def sitemap_eintrag(sm, url):
    loc = f"<loc>{esc(url)}</loc>"
    if loc in sm:
        return sm
    return sm.replace("</urlset>", f"  <url>\n    {loc}\n  </url>\n</urlset>")


def kategorie_weiterleitung(url, name, en):
    label = "Go to" if en else "Weiter zu"
    return f"""<!doctype html>
<html lang="{'en' if en else 'de'}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0;url={esc(url)}">
<link rel="canonical" href="{BASE}{'en/' if en else ''}scripts/kategorie/{esc(url)}">
<title>{esc(name)} | Nodvard Scripts</title>
</head>
<body><p><a href="{esc(url)}">{label} {esc(name)}</a></p></body>
</html>
"""


def startseiten_aktualisieren(anzahl):
    for pfad in ("index.html", "en/index.html", "loslegen.html", "en/get-started.html"):
        vorher = rd(pfad)
        nachher = vorher
        if pfad.endswith("index.html"):
            nachher, gefunden = re.subn(
                r'(<span data-tested-installers>)\d+(</span>)',
                lambda m: f"{m[1]}{anzahl}{m[2]}",
                vorher,
            )
            if gefunden != 1:
                raise ValueError(f"{pfad}: Zahl der geprüften Installer fehlt oder ist mehrfach vorhanden")
        nachher = gemeinsamer_footer(nachher, pfad.startswith("en/"))
        nachher = re.sub(r'assets/site\.css\?v=seite\d+"', 'assets/site.css?v=seite20"', nachher)
        nachher = re.sub(r'assets/copy\.js(?:\?[^"]*)?"', 'assets/copy.js?v=design7"', nachher)
        nachher = re.sub(r'assets/ansicht\.js\?v=seite\d+"', 'assets/ansicht.js?v=seite6"', nachher)
        if nachher != vorher:
            wr(pfad, nachher)


def main(refresh=False, app_data_file=None, lastmod=None, details_only=False):
    global DETAIL_PATHS
    CHANGED_PAGES.clear()
    if refresh:
        logos_ok = logos_holen(R)
        apps_ok = app_daten_holen(R)
    else:
        logos_ok = apps_ok = True
    katalog = json.loads(rd("scripts/katalog.json"))
    skripte = katalog["skripte"] if isinstance(katalog, dict) else katalog
    katalogschema(skripte)
    eintraege = [e for e in skripte if e.get("getestet") or e.get("veroeffentlicht") is True]
    DETAIL_PATHS = {f"{prefix}scripts/{e['id']}.html" for prefix in ("", "en/") for e in eintraege} if details_only else None
    validiere(eintraege)
    release_commit, manifest = freigaben(R, git)
    starter_sha256 = hashlib.sha256((R / "scripts/start.sh").read_bytes()).hexdigest()
    release_sha256, starter_release = starter_sha256, None
    if release_commit:
        release_starter = git("show", f"{release_commit}:scripts/start.sh")
        if not release_starter:
            raise ValueError("Der Starter fehlt im Release-Commit.")
        release_sha256 = hashlib.sha256(release_starter).hexdigest()
        starter_release = release_commit, manifest["release"], release_sha256
    release_entries = manifest.get("entries", {})
    starter_publikationen(starter_sha256, release_commit, release_sha256)
    for eintrag in eintraege:
        vervollstaendigen(eintrag)
        release = release_entries.get(eintrag["id"], {})
        if (eintrag.get("ct") and release.get("kind") == "lxc"
                and release.get("sha256") == eintrag["sha256"]):
            eintrag["release_commit"] = release_commit
        elif not eintrag.get("ct") and release.get("kind") == "compose" and eintrag["typ"] == "docker":
            eintrag["release_commit"] = release_commit
    beliebt = katalog.get("beliebte_einstiege", []) if isinstance(katalog, dict) else []
    cache = app_data_file or R / "scripts/app-daten.json"
    app_daten = read_json(cache, {"apps": {}})["apps"]
    kategorien = {key: members for key, _, members in kategorie_gruppen(eintraege, False)}
    example = next((e for e in eintraege if e["id"] == "pihole"), None)
    sm = rd("sitemap-scripts.xml")
    for en in (False, True):
        pre = "en/" if en else ""
        alt_pre = "" if en else "en/"
        url = BASE + pre + "scripts/"
        alt = BASE + alt_pre + "scripts/"
        title = ("Proxmox LXC install scripts | Nodvard Scripts" if en else
                 "Proxmox LXC Installationsskripte | Nodvard Scripts")
        desc = ("Proxmox LXC install scripts for homelab apps with Docker Compose. Each app lists commands, container defaults, ports and the last test date."
                if en else "Proxmox LXC Installationsskripte für Homelab-Apps mit Docker Compose. Je App mit Befehl, Container-Vorgaben, Ports und letztem Testdatum.")
        crumbs = [("Nodvard Deck", BASE + pre), ("Nodvard Scripts", url)]
        seiten_index(eintraege, en, pre, beliebt)
        seite_rahmen(pre + "scripts/index.html", url, alt, title, desc, crumbs,
                     uebersicht(eintraege, en), en, abschnitt="",
                     extra_ld=[{"@context": "https://schema.org", "@type": "CollectionPage", "@id": url + "#seite",
                                "name": "Nodvard Scripts", "url": url, "description": desc, "inLanguage": "en" if en else "de",
                                "isPartOf": {"@id": BASE + ("en/" if en else "") + "#website"},
                                "publisher": {"@id": "https://nodvard.com/#organization"}}])
        wr(pre + "scripts/neu.xml", rss(eintraege, en, BASE, display_name))
        for kat, gruppe in GRUPPE_PRO_KATEGORIE.items():
            if kat == gruppe:
                continue
            ziel = f"kategorie/{kat}.html"
            sm = re.sub(r"\s*<url>\s*<loc>" + re.escape(url + ziel) + r"</loc>.*?</url>", "", sm, flags=re.S)
            if not details_only and gruppe in kategorien:
                wr(pre + "scripts/" + ziel, kategorie_weiterleitung(f"{gruppe}.html", GRUPPEN[gruppe][en], en))
        for kat in GRUPPEN:
            ziel = f"kategorie/{kat}.html"
            if kat not in kategorien:
                datei = R / pre / "scripts" / ziel
                if not details_only and datei.is_file():
                    datei.unlink()
                    sm = re.sub(r"\s*<url>\s*<loc>" + re.escape(url + ziel) + r"</loc>.*?</url>", "", sm, flags=re.S)
                continue
            name = GRUPPEN[kat][en]
            seite_rahmen(pre + "scripts/" + ziel, url + ziel, alt + ziel,
                         f"{name}: " + ("Apps in Proxmox installieren" if not en else "install apps on Proxmox") + " | Nodvard Scripts",
                         GRUPPEN_INTRO[kat][en] + (" Je App Installationsbefehl, Anforderungen und Ports." if not en else
                                                  " Each app lists its install command, requirements and ports."),
                         crumbs + [(ABSCHNITTE["kategorien.html"][en], url + "kategorien.html"), (name, url + ziel)],
                         uebersicht(eintraege, en, kat), en, abschnitt="kategorien.html")
            sm = sitemap_eintrag(sm, url + ziel)
        for ziel, datei, inhalt, titel, beschreibung in (
            ("kategorien.html", "kategorien.html", kategorien_seite(eintraege, en),
             ("Skriptkategorien", "Script categories"),
             ("Alle Kategorien der Nodvard Scripts: Netzwerk, Medien, Smart Home, Backup und mehr, jeweils mit den Installationsskripten für Proxmox.", "All Nodvard Scripts categories: networking, media, smart home, backup and more, each with its installation scripts for Proxmox.")),
            ("generator.html", "generator.html", generator(eintraege, en),
             ("Befehlsgenerator für Proxmox-Skripte", "Command generator for Proxmox scripts"),
             ("Installationsbefehle für Nodvard Scripts mit eigenem Netzwerk, Speicher und Ressourcen vorbereiten und in der Proxmox-Shell einfügen.",
              "Prepare Nodvard Scripts installation commands with your own network, storage and resources, then paste them into the Proxmox shell.")),
            ("docs/", "docs/index.html", doku(en, example),
             ("Doku zu Nodvard Scripts", "Nodvard Scripts documentation"),
             ("Voraussetzungen, Variablen, Trockenlauf, Updates und Fehlersuche für die LXC-Installer.",
              "Requirements, variables, dry runs, updates and troubleshooting for the LXC installers.")),
            ("einreichen.html", "einreichen.html", einreichen(en, KATEGORIEN),
             ("Skript wünschen oder einreichen", "Request or submit a script"),
             ("Schlage eine App vor oder reiche ein getestetes LXC-Skript über Discord oder GitHub ein.",
              "Suggest an app or submit a tested LXC script through Discord or GitHub.")),
        ):
            seite_rahmen(pre + "scripts/" + datei, url + ziel, alt + ziel, f"{titel[en]} | Nodvard Scripts",
                         beschreibung[en], crumbs + [(ABSCHNITTE[ziel][en], url + ziel)], inhalt, en, abschnitt=ziel)
            sm = sitemap_eintrag(sm, url + ziel)
        ziel = "docs/sicherheit.html"
        titel = "Security" if en else "Sicherheit"
        beschreibung = ("Nodvard Scripts security: what we cannot prevent when you copy commands and when we run nightly tests." if en else
                        "Sicherheit der Nodvard Scripts: was wir beim Kopieren der Befehle und beim nächtlichen Echttest nicht verhindern können.")
        seite_rahmen(pre + "scripts/" + ziel, url + ziel, alt + ziel, f"{titel} | Nodvard Scripts",
                     beschreibung, crumbs + [(ABSCHNITTE["docs/"][en], url + "docs/"), (titel, url + ziel)],
                     sicherheitsseite(en), en, abschnitt="docs/")
        sm = sitemap_eintrag(sm, url + ziel)
        ids = {e["id"] for e in eintraege}
        for datei in sorted((R / pre / "scripts").glob("*.html")):
            if datei.name != "index.html" and datei.name not in ABSCHNITTE and datei.stem not in ids:
                datei.unlink()
                sm = re.sub(r"\s*<url>\s*<loc>" + re.escape(url + datei.name) + r"</loc>.*?</url>", "", sm, flags=re.S)
        for e in eintraege:
            name = display_name(e, en)
            dtitle = detail_title(e, en)
            ddesc = detail_description(e, en)
            durl = f"{url}{e['id']}.html"
            dalt = f"{alt}{e['id']}.html"
            kat = e["kategorie"]
            gruppe = GRUPPE_PRO_KATEGORIE[kat]
            same_sub = sorted((other for other in kategorien[gruppe] if other is not e and other["kategorie"] == kat),
                              key=lambda other: display_name(other, en).casefold())
            same_group = sorted((other for other in kategorien[gruppe] if other is not e and other["kategorie"] != kat),
                                key=lambda other: display_name(other, en).casefold())
            related = (same_sub + same_group)[:4]
            seite_rahmen(f"{pre}scripts/{e['id']}.html", durl, dalt, dtitle, ddesc,
                         crumbs + [(GRUPPEN[gruppe][en], f"{url}kategorie/{gruppe}.html"), (name, durl)],
                         detail(e, en, related, app_daten, release_sha256, starter_release), en, abschnitt="",
                         extra_ld=detail_ld(e, en, durl, dtitle, ddesc))
            sm = sitemap_eintrag(sm, durl)
        sm = sitemap_eintrag(sm, url)
    startseiten_aktualisieren(sum(bool(e.get("getestet")) for e in eintraege))
    if lastmod:
        def update_lastmod(match):
            block = match[0]
            loc = re.search(r"<loc>(.*?)</loc>", block)[1]
            path = loc.removeprefix(BASE)
            path += "index.html" if path.endswith("/") else ""
            if path not in CHANGED_PAGES:
                return block
            if "<lastmod>" in block:
                return re.sub(r"<lastmod>.*?</lastmod>", f"<lastmod>{lastmod}</lastmod>", block)
            return block.replace("</loc>", f"</loc>\n    <lastmod>{lastmod}</lastmod>", 1)
        sm = re.sub(r"<url>.*?</url>", update_lastmod, sm, flags=re.S)
    sm, bild_probleme = bilder_eintragen(sm, R)
    for problem in bild_probleme:
        print(problem)
    wr("sitemap-scripts.xml", sm)
    anzahl = len(eintraege)
    print(f"{anzahl} {'Skript' if anzahl == 1 else 'Skripte'}, Seiten erzeugt")
    return logos_ok and apps_ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=pathlib.Path, default=R)
    parser.add_argument("--aktualisieren", action="store_true", help="App-Daten und Logos aus dem Netz aktualisieren")
    parser.add_argument("--app-daten", type=pathlib.Path, help="Alternativer lokaler App-Datenstand für Tests")
    parser.add_argument("--git-basis", type=pathlib.Path, help="Git-Historie aus einem geschützten Checkout")
    parser.add_argument("--lastmod", type=date.fromisoformat, help="Sitemap-Datum nur für tatsächlich geänderte HTML-Seiten")
    parser.add_argument("--nur-details", action="store_true", help="Nur App-Detailseiten neu rendern")
    args = parser.parse_args()
    R = args.root.resolve()
    GIT_WURZEL = args.git_basis.resolve() if args.git_basis else None
    raise SystemExit(0 if main(args.aktualisieren, args.app_daten, args.lastmod, args.nur_details) else 1)
