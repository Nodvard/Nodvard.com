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
from logos_holen import aktualisieren as logos_holen
from scripts_daten import rss, validiere
from scripts_einreichen import einreichen

R = pathlib.Path(".").resolve()
BASE = "https://nodvard.com/"
SCRIPT_REPO = "https://github.com/Nodvard/Nodvard.com/commit/"
AKTIONEN = {
    "install": ("Installieren", "Install"),
    "update": ("Aktualisieren", "Update"),
    "sichern": ("Sichern", "Back up"),
    "entfernen": ("Entfernen", "Remove"),
}
WARTUNG = {
    "update": ("Aktualisiert die Image-Tags aus diesem Skript. Falls der Speicher Snapshots unterstützt, legt Proxmox vorher einen Snapshot an.",
               "Updates the image tags to the versions in this script. If the storage supports snapshots, Proxmox takes a snapshot first."),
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
MONATE_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
TYPEN = {"lxc": ("LXC", "LXC"), "vm": ("VM", "VM"), "docker": ("Docker", "Docker"),
         "proxmox-werkzeug": ("Proxmox-Werkzeug", "Proxmox tool")}
HERKUNFT = {"nodvard": ("Geprüft von Nodvard", "Verified by Nodvard"), "community": ("Community", "Community")}
ABSCHNITTE = {"": ("Alle Skripte", "All scripts"), "kategorien.html": ("Kategorien", "Categories"),
              "generator.html": ("Generator", "Generator"), "docs/": ("Doku", "Docs"),
              "einreichen.html": ("Community", "Community")}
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
    p.write_text(re.sub(r"(?m)^[ \t]+$", "", s), encoding="utf-8", newline="\n")


def esc(t):
    return html.escape(str(t), quote=True)


def datum(iso, en):
    d = date.fromisoformat(iso)
    return f"{d.day} {MONATE_EN[d.month - 1]} {d.year}" if en else f"{d.day}.{d.month}.{d.year}"


def zeit(iso, en):
    return f'<time datetime="{esc(iso)}">{datum(iso, en)}</time>'


def bereichsnav(en, abschnitt, alt_pfad):
    prefix = "/en/scripts/" if en else "/scripts/"
    links = []
    for ziel, labels in ABSCHNITTE.items():
        aktuell = ' aria-current="page"' if ziel == abschnitt else ""
        links.append(f'<li><a href="{prefix}{ziel}"{aktuell}>{labels[en]}</a></li>')
    return f"""<header class="scripts-header">
  <div class="wrap scripts-header-inner">
    <a class="scripts-brand" href="{prefix}"><img src="/assets/favicon.svg" width="28" height="28" alt=""><span>Nodvard <strong>Scripts</strong></span></a>
    <nav class="script-nav" aria-label="Nodvard Scripts"><ul>{"".join(links)}</ul></nav>
    <div class="scripts-header-actions">
      <button class="scripts-action scripts-search-button" type="button" data-quick-open aria-haspopup="dialog" aria-controls="scripts-quick-search" aria-keyshortcuts="Control+k Meta+k" aria-label="{'Quick search' if en else 'Schnellsuche'}" hidden>
        {ui_symbol("search")}<span>{'Search scripts' if en else 'Skripte suchen'}</span><kbd data-shortcut>{"Ctrl K" if en else "Strg K"}</kbd></button>
      <a class="scripts-action scripts-lang" href="{esc(alt_pfad)}" lang="{'de' if en else 'en'}" hreflang="{'de' if en else 'en'}"
         aria-label="{'Deutsch' if en else 'English'}">{'DE' if en else 'EN'}</a>
      <a class="scripts-action scripts-home" href="{'/en/' if en else '/'}">{'Nodvard Deck' if en else 'Nodvard Deck'}</a>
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


# Befehle und Anforderungen der Nodvard-Einträge, die nicht über scripts/ct/ laufen
SONDER = {
    "deck-lxc": dict(
        befehl=["curl -fsSL -o install-deck-lxc.sh {skript}", "less install-deck-lxc.sh", "bash install-deck-lxc.sh"], trockenlauf="DECK_DRY_RUN=1",
        anforderungen_de=["Proxmox VE, als root in der Shell des Knotens", "Internetzugang des Knotens", "Architektur: die des Knotens, die Debian-Vorlage wird dazu gewählt"],
        anforderungen_en=["Proxmox VE, as root in the shell of the node", "Internet access of the node", "Architecture: that of the node, the Debian template is chosen to match"]),
    "deck-compose": dict(
        befehl=["mkdir -p ~/nodvard-deck && cd ~/nodvard-deck", "curl -fsSL -o compose.yml {skript}", "less compose.yml", "docker compose up -d"],
        anforderungen_de=["Docker mit Docker Compose", "Architektur: x86-64 oder arm64 (Raspberry Pi 4 oder 5 mit 64-Bit-System)", "Port 8080 frei"],
        anforderungen_en=["Docker with Docker Compose", "Architecture: x86-64 or arm64 (Raspberry Pi 4 or 5 with a 64-bit system)", "Port 8080 free"]),
    "dock-compose": dict(
        befehl=["mkdir -p ~/nodvard-dock && cd ~/nodvard-dock", "curl -fsSL -o compose.yml {skript}", "less compose.yml", "docker compose up -d"],
        anforderungen_de=["Docker mit Docker Compose", "Architektur: x86-64 oder arm64", "Port 8080 frei"],
        anforderungen_en=["Docker with Docker Compose", "Architecture: x86-64 or arm64", "Port 8080 free"]),
}


def git(*args):
    try:
        result = subprocess.run(["git", *args], cwd=R, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return b""
    return result.stdout if result.returncode == 0 else b""


def skript_verlauf(pfad):
    history = git("log", "-n", "12", "--format=%H%x09%as%x09%s", "--", pfad).decode("utf-8", errors="replace")
    return [line.split("\t", 2) for line in history.splitlines() if line.count("\t") >= 2]


def vervollstaendigen(e):
    """Ergänzt Befehl, Anforderungen und Trockenlauf je nach Art des Eintrags."""
    sid = e["id"]
    e.setdefault("typ", "docker" if sid.endswith("-compose") else "lxc")
    e.setdefault("herkunft", "nodvard")  # Community-Einträge setzen herkunft ausdrücklich
    e.setdefault("geaendert", e.get("getestet"))
    if not e["geaendert"]:
        raise ValueError(f"{sid}: Ein veröffentlichter Eintrag braucht ein Änderungsdatum.")
    sk = e.get("skript", "")
    if sk.startswith("/scripts/ct/"):
        e["ct"] = True
        e["verlauf"] = skript_verlauf(sk.lstrip("/"))
        kandidaten = [e["verlauf"][0][0]] if e["verlauf"] else []
        kandidaten.append(e["commit"])
        stand = next((k for k in dict.fromkeys(kandidaten)
                      if re.fullmatch(r"[0-9a-f]{40}", k)
                      and hashlib.sha256(git("show", f"{k}:{sk.lstrip('/')}")).hexdigest() == e["sha256"]), None)
        e["stand"] = SCRIPT_REPO + stand if stand else None
        e["ansehen"] = (f"https://raw.githubusercontent.com/Nodvard/Nodvard.com/{stand}{sk}" if stand
                        else BASE.rstrip("/") + sk + "?sha256=" + e["sha256"])
        e["befehl"] = [f"curl -fsSL -o {sid}.sh {shlex.quote(e['ansehen'])}", f"less {sid}.sh", f"bash {sid}.sh"]
        e["trockenlauf"] = "NS_DRY_RUN=1"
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
        _, _, _, owner, repo, commit, _ = sk.split("/", 6)
        e["stand"] = f"https://github.com/{owner}/{repo}/commit/{commit}"
        e["befehl"] = [z.replace("{skript}", sk) for z in so["befehl"]]
        e["anforderungen_de"], e["anforderungen_en"] = so["anforderungen_de"], so["anforderungen_en"]
        if "trockenlauf" in so:
            e["trockenlauf"] = so["trockenlauf"]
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


def vorgaben_text(e, en):
    v = e.get("vorgaben") or {}
    if not v:
        return ""
    teile = []
    if v.get("cores"):
        einheit = ("core", "Kern") if v["cores"] == 1 else ("cores", "Kerne")
        teile.append(f"{v['cores']} {einheit[not en]}")
    if v.get("memory"):
        gib = v["memory"] / 1024
        teile.append(f"{gib:g} GiB RAM")
    if v.get("disk"):
        teile.append(f"{v['disk']} GiB {'disk' if en else 'Platte'}")
    return ", ".join(teile)


def seite_rahmen(dst, url, alt_url, title, desc, crumbs, main, en, abschnitt=None):
    src = "en/monitor-proxmox-backups.html" if en else "proxmox-backups-ueberwachen.html"
    s = rd(src)
    s = re.sub(r"<title>[^<]*</title>", f"<title>{esc(title)}</title>", s, count=1)
    s = re.sub(r'(<meta (?:name|property)="(?:description|og:description|twitter:description)" content=")[^"]*"', lambda m: m.group(1) + esc(desc) + '"', s)
    s = re.sub(r'(<meta (?:property|name)="(?:og:title|twitter:title)" content=")[^"]*"', lambda m: m.group(1) + esc(title) + '"', s)
    s = re.sub(r'(<meta property="og:image:alt" content=")[^"]*"', lambda m: m.group(1) + ("Preview image: " if en else "Vorschaubild: ") + esc(title) + '"', s)
    s = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{url}">', s)
    s = s.replace('<meta property="og:site_name" content="Nodvard Deck">', '<meta property="og:site_name" content="Nodvard Scripts">')
    s = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{url}">', s)
    de_url, en_url = (alt_url, url) if en else (url, alt_url)
    alternate = "\n".join(f'<link rel="alternate" hreflang="{lang}" href="{page}">'
                          for lang, page in (("de", de_url), ("en", en_url), ("x-default", de_url)))
    s = re.sub(r'(?:<link rel="alternate" hreflang="[^"]*" href="[^"]*">\n)+', alternate + "\n", s, count=1)
    items = [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}
    s = re.sub(r'<script type="application/ld\+json">.*?</script>', '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False, separators=(",", ":")) + "</script>", s, count=1, flags=re.S)
    if abschnitt in ("docs/", "kategorien.html"):
        s = re.sub(r'\n<script src="[^"]*assets/copy\.js" defer></script>', "", s)
    styles = ('<link rel="preload" href="/assets/fonts/plex-sans-600.woff2" as="font" type="font/woff2" crossorigin>\n'
              '<link rel="preload" href="/assets/fonts/plex-mono-400.woff2" as="font" type="font/woff2" crossorigin>\n'
              '<link rel="stylesheet" href="/assets/scripts.css?v=mehr1">\n')
    s = s.replace("</head>", styles + "</head>", 1)
    if abschnitt == "einreichen.html":
        s = s.replace("</head>", '<link rel="stylesheet" href="/assets/einreichen.css?v=ux3">\n</head>', 1)

    tiefe = dst.count("/") - en
    def up(mo):
        v = mo.group(2)
        if re.match(r"(https?:|//|#|mailto:|tel:|data:|/)", v):
            return mo.group(0)
        return f'{mo.group(1)}="{"../" * tiefe}{v}"'
    s = re.sub(r'(href|src)="([^"]*)"', up, s)
    prefix = "/en/scripts/" if en else "/scripts/"
    feed_title = "New Nodvard Scripts" if en else "Neue Nodvard Scripts"
    head = ('<script>document.documentElement.classList.add("scripts-js")</script>\n'
            f'<link rel="alternate" type="application/rss+xml" href="{prefix}neu.xml" title="{feed_title}">\n'
            f'<script src="{prefix}index-data.js?v=mehr1" defer></script>\n'
            '<script src="/assets/scripts.js?v=mehr1" defer></script>\n')
    if abschnitt == "einreichen.html":
        head += '<script src="/assets/einreichen.js?v=ux3" defer></script>\n'
    s = s.replace("</head>", head + "</head>", 1)
    alt_pfad = posixpath.relpath(alt_url.removeprefix(BASE), posixpath.dirname(dst))
    if alt_url.endswith("/"):
        alt_pfad += "/"
    s = s.replace("<body>", '<body class="scripts-app">', 1)
    start = s.index('<header class="top">')
    end = s.index("</header>", start) + len("</header>")
    s = s[:start] + bereichsnav(en, abschnitt, alt_pfad) + s[end:]
    i = s.index('<main id="content">' if en else '<main id="inhalt">')
    j = s.index("</main>") + len("</main>")
    s = s[:i] + main + s[j:]
    wr(dst, s)


def install_type(e, en):
    return {
        "lxc": ("Proxmox-LXC", "Proxmox LXC"),
        "docker": ("Docker Compose", "Docker Compose"),
    }.get(e["typ"], TYPEN[e["typ"]])[en]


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


def faktliste(rows):
    return '<dl class="script-facts">' + "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in rows) + "</dl>"


PAGE_SIZE = 24
CATEGORY_PREVIEW = 8

KATEGORIE_INTRO = {
    "netzwerk": ("DNS, Netzwerkzugang und Verwaltungsoberflächen für dein Homelab.", "DNS, network access, and administration for your homelab."),
    "sicherheit": ("Werkzeuge für Zugangsdaten und den Zugriff auf deine Dienste.", "Tools for credentials and access to your services."),
    "ueberwachung": ("Sammle Metriken und prüfe die Erreichbarkeit deiner Dienste.", "Collect metrics and check the availability of your services."),
    "medien": ("Organisiere und streame Filme, Musik und Hörbücher.", "Organize and stream movies, music, and audiobooks."),
    "smart-home": ("Verbinde Geräte, Sensoren und Automatisierungen im eigenen Netz.", "Connect devices, sensors, and automations on your own network."),
    "entwicklung": ("Entwicklungswerkzeuge und Dienste für eigenen Code.", "Development tools and services for your own code."),
    "dateien": ("Speichere und synchronisiere Dateien auf deinen Geräten.", "Store and sync files across your devices."),
    "dokumente": ("Digitalisiere, sortiere und archiviere deine Dokumente.", "Digitize, organize, and archive your documents."),
    "dashboards": ("Sammle Links und den Status deiner Dienste auf einer Startseite.", "Bring service links and status together on a home page."),
    "container": ("Verwalte Container und Compose-Stacks im eigenen Homelab.", "Manage containers and Compose stacks in your homelab."),
    "datenbanken": ("Starte Datenbanken für Anwendungen und Messwerte.", "Run databases for applications and time-series data."),
    "ki": ("Führe Sprachmodelle auf deiner eigenen Hardware aus.", "Run language models on your own hardware."),
    "downloads": ("Verwalte Downloads über eine Weboberfläche.", "Manage downloads from a web interface."),
    "backup": ("Lege Sicherungen an und stelle Dateien aus ihnen wieder her.", "Create backups and restore files from them."),
    "spieleserver": ("Betreibe einen Spieleserver für deine eigene Runde.", "Host a game server for your own group."),
    "proxy": ("Leite Anfragen an mehrere Dienste und verwalte ihre Einstiegspunkte.", "Route requests to multiple services and manage their entry points."),
    "nodvard": ("Installiere Nodvard Deck oder Dock auf Proxmox oder mit Docker Compose.", "Install Nodvard Deck or Dock on Proxmox or with Docker Compose."),
}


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
    name = display_name(e, en)
    beschr = e["beschreibung_en" if en else "beschreibung_de"]
    ports = ports_text(e)
    typ = install_type(e, en)
    aliases = e.get("aliasse_en" if en else "aliasse_de", [])
    if not isinstance(aliases, list) or any(not isinstance(alias, str) or not alias.strip() for alias in aliases):
        raise ValueError(f"{sid}: Aliasse müssen eine Liste aus Suchbegriffen sein.")
    alias_search = [suchindex(alias) for alias in aliases]
    search = " ".join((sid, name, *aliases, KATEGORIEN[kat][en], kat, typ, ports,
                       target(e, en), beschr, *(i["image"] for i in images(e))))
    port_numbers = sorted({p if isinstance(p, int) else p["port"] for p in e.get("ports", [])})
    test = e.get("getestet")
    resource = vorgaben_text(e, en)
    if e["typ"] == "docker":
        prepare, download, review, start = e["befehl"]
        dry = "docker compose config"
    else:
        download, review, start = e["befehl"]
        prepare = ""
        dry = f'{e["trockenlauf"]} {start}' if e.get("trockenlauf") else ""
    commands = dict(prepare=prepare, download=download, review=review, dry=dry, start=start)
    filename = shlex.split(review)[-1]
    checksum = e["sha256"]
    commands["checksum"] = checksum
    commands["verify"] = pruefbefehl(checksum, filename)
    v = e.get("vorgaben") or {}
    defaults = {}
    messung = e.get("messung")
    compact = ram_hint = ""
    if messung:
        ram = messung["ram_mib_leerlauf"]
        bereit = dauer(messung["sek_bis_bereit"])
        compact = f"~{ram} MiB RAM · ready in {bereit}" if en else f"~{ram} MiB RAM · bereit in {bereit}"
        if ram * 2 <= v.get("memory", 0):
            ram_hint = (f"Measured at idle: {ram} MiB. You can allocate less RAM and leave room for load." if en else
                        f"Gemessen im Leerlauf: {ram} MiB. Du kannst weniger RAM geben und Reserve für Last einplanen.")
    if e.get("ct"):
        v = e["vorgaben"]
        defaults = {
            "NS_HOSTNAME": v.get("hostname", sid), "NS_BRIDGE": v.get("bridge", "vmbr0"),
            "NS_CORES": str(v["cores"]), "NS_MEMORY": str(v["memory"]), "NS_DISK": str(v["disk"]),
        }
        for field in ("ctid", "storage", "template_storage", "ip", "gateway", "dns"):
            if field in v:
                defaults["NS_" + field.upper()] = str(v[field])
    return dict(id=sid, name=name, description=beschr, category=kat, kind=e["typ"], type=typ,
                kindLabel=TYPEN[e["typ"]][en], logo=logo_pfad(sid), added=e.get("hinzugefuegt", e["geaendert"]),
                target=target(e, en), ports=ports, resource=resource, updated=e["geaendert"],
                ram=f'{v["memory"]} MiB' if v.get("memory") else "",
                disk=f'{v["disk"]} GiB' if v.get("disk") else "",
                measurement=compact, ramHint=ram_hint,
                tested=test, testDate=datum(test, en) if test else "",
                testStatus=datum(test, en) if test else ("Untested" if en else "Ungetestet"),
                search=suchindex(search), nameSearch=suchindex(name), aliasSearch=alias_search,
                portNumbers=port_numbers,
                configurable=bool(e.get("ct")), defaults=defaults,
                fields=[lokales_feld(field, en)
                        for field in e.get("generator_felder", [])],
                source=e["ansehen"],
                commands=commands)


def seiten_index(eintraege, en, pre, beliebt):
    kategorien = {key: labels[en] for key, labels in KATEGORIEN.items()
                  if any(e["kategorie"] == key for e in eintraege)}
    daten = dict(categories=kategorien, entries=[index_eintrag(e, en) for e in eintraege],
                 pageSize=PAGE_SIZE, startingPoints=beliebt)
    wr(pre + "scripts/index-data.js",
       "// Erzeugt aus scripts/katalog.json von tools/katalog_erzeugen.py.\n"
       "const nodvardScripts = " + json.dumps(daten, ensure_ascii=False, separators=(",", ":")) + ";\n")


def symbol(kat=None):
    href = f'/assets/script-icons.svg#{kat}' if kat else ""
    return f'<svg class="script-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="{href}"></use></svg>'


def logo_pfad(sid):
    if sid in {"deck-lxc", "deck-compose", "dock-compose"}:
        return "/assets/favicon.svg"
    for typ in ("svg", "webp"):
        path = f"assets/scripts/logos/{sid}.{typ}"
        if (R / path).is_file():
            return "/" + path
    return ""


def app_logo(sid, kat, size=40, eager=False):
    path = logo_pfad(sid)
    img = (f'<img src="{esc(path)}" width="{size}" height="{size}" alt="" '
           f'loading="{"eager" if eager else "lazy"}" decoding="async">' if path else "")
    return f'<span class="script-app-logo">{img}{symbol(kat)}</span>'


def ui_symbol(key):
    return f'<svg class="scripts-ui-icon" width="20" height="20" aria-hidden="true" focusable="false"><use href="/assets/scripts-ui.svg#{key}"></use></svg>'


def favorit(sid, en):
    label, remove = ("Save to favorites", "Remove from favorites") if en else ("Als Favorit speichern", "Aus Favoriten entfernen")
    return (f'<button class="scripts-action scripts-star" type="button" data-favorite="{esc(sid)}"'
            f' data-label="{label}" data-remove="{remove}" aria-label="{label}" title="{label}" aria-pressed="false" hidden>'
            f'{ui_symbol("star")}</button>')


def karte(e, en, prefix="", heading="h3"):
    data = index_eintrag(e, en) if e else {}
    sid, kat = data.get("id", ""), data.get("category")
    return f"""<li class="script-card">
      {app_logo(sid, kat)}
      <div class="script-card-copy">
        <{heading}><a href="{prefix + sid + '.html' if sid else ''}" data-entry="{sid}" data-card="name">{esc(data.get('name', ''))}</a></{heading}>
        <span class="script-badge" data-card="kindLabel">{esc(data.get('kindLabel', ''))}</span>
      </div>
      {favorit(sid, en)}
      <p class="script-description" data-card="description">{esc(data.get('description', ''))}</p>
      <p class="script-measurement" data-card="measurement"{'' if data.get('measurement') else ' hidden'}>{esc(data.get('measurement', ''))}</p>
    </li>"""


def highlights(entries, heading, en):
    if not entries:
        return ""
    links = []
    for e in entries:
        links.append(f'<li><a href="{esc(e["id"])}.html">{app_logo(e["id"], e["kategorie"], 28)}'
                     f'<span><strong>{esc(display_name(e, en))}</strong><small>{esc(install_type(e, en))}</small></span></a></li>')
    return f'<section class="script-highlight"><h2>{heading}</h2><ul>{"".join(links)}</ul></section>'


def kategorie_links(eintraege, en):
    return [(key, labels[en], count) for key, labels in KATEGORIEN.items()
            if (count := sum(e["kategorie"] == key for e in eintraege))]


def kategorien_seite(eintraege, en):
    links = []
    for key, label, count in kategorie_links(eintraege, en):
        links.append(f'''<li><a href="kategorie/{key}.html">{symbol(key)}<span><strong>{label}</strong>
          <small>{KATEGORIE_INTRO[key][en]}</small></span><b>{count}</b>{ui_symbol("arrow")}</a></li>''')
    return f"""<main id="{'content' if en else 'inhalt'}" class="wrap scripts-categories">
  <header class="scripts-heading"><h1>{'Categories' if en else 'Kategorien'}</h1>
    <p>{len(eintraege)} {'scripts in' if en else 'Skripte in'} {len(links)} {'categories' if en else 'Kategorien'}</p></header>
  <ul class="scripts-category-grid">{''.join(links)}</ul>
</main>"""


def bibliothek(en):
    return f"""<section class="scripts-library" data-library hidden
      data-recent-empty="{'Opened scripts will appear here.' if en else 'Geöffnete Skripte erscheinen hier.'}"
      data-favorite-empty="{'Use the star on a script to save it here.' if en else 'Speichere Skripte über den Stern.'}"
      data-invalid="{'This file is not a Nodvard Scripts favorites export.' if en else 'Die Datei ist kein Favoritenexport von Nodvard Scripts.'}"
      data-imported="{'Favorites imported.' if en else 'Favoriten importiert.'}">
      <div class="scripts-library-tabs" role="group" aria-label="{'Saved scripts' if en else 'Gespeicherte Skripte'}">
        <button type="button" class="scripts-action" data-library-tab="recent" aria-pressed="false" aria-controls="scripts-library-panel">{ui_symbol('clock')} {'Recently viewed' if en else 'Zuletzt angesehen'} <span data-library-count="recent">0</span></button>
        <button type="button" class="scripts-action" data-library-tab="favorites" aria-pressed="false" aria-controls="scripts-library-panel">{ui_symbol('star')} {'Favorites' if en else 'Favoriten'} <span data-library-count="favorites">0</span></button>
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
    name = KATEGORIEN[kategorie][en] if kategorie else "Nodvard Scripts"
    geordnet = sorted(eintraege, key=lambda e: (suchindex(display_name(e, en)), e["id"]))
    kategorien = kategorie_links(eintraege, en)
    sichtbar = [e for e in geordnet if not kategorie or e["kategorie"] == kategorie]

    def filteroption(feld, key, label, count):
        return (f'<label class="script-check"><input type="checkbox" name="{feld}" value="{key}">'
                f'<span>{esc(label)} <small data-facet-count>({count})</small></span></label>')

    typen = "".join(filteroption("typ", key, labels[en], count)
                    for key, labels in TYPEN.items()
                    if (count := sum(e["typ"] == key for e in eintraege)))
    cats = []
    options = []
    groups = []
    for key, label, count in kategorien:
        group = [e for e in geordnet if e["kategorie"] == key][:CATEGORY_PREVIEW]
        path = f"{prefix}kategorie/{key}.html"
        current = ' aria-current="page"' if key == kategorie else ""
        cats.append(f'<li><a href="{path}"{current}>{symbol(key)} <span>{label}</span><b>{count}</b></a></li>')
        options.append(filteroption("kategorie", key, label, count))
        if not kategorie:
            groups.append(f"""<section class="scripts-group" data-category-group="{key}" aria-labelledby="category-{key}">
      <header>{symbol(key)}<div><h2 id="category-{key}">{label}</h2><p>{KATEGORIE_INTRO[key][en]}</p></div>
        <a href="{path}">{'All' if en else 'Alle'} {count} {ui_symbol('arrow')}</a></header>
      <ul class="script-grid">{''.join(karte(e, en) for e in group)}</ul>
    </section>""")
    cards = "\n".join(karte(e, en, prefix, "h2") for e in sichtbar) if kategorie else ""
    groups_html = "\n".join(groups)
    spalten = ["App", "Type" if en else "Typ", "RAM", "Disk" if en else "Platte",
               "Last real test" if en else "Letzter Echttest"]
    th = "".join(f'<th scope="col">{label}</th>' for label in spalten)
    th += f'<th scope="col"><span class="sr">{"Favorites" if en else "Favoriten"}</span></th>'
    td = "".join(f'<td role="cell" data-cell="{key}"><span class="script-cell-label" aria-hidden="true">{label}</span><span data-value></span></td>'
                 for key, label in zip(("kindLabel", "ram", "disk", "testStatus"), spalten[1:]))
    sortierungen = (("", "Nach Kategorie", "By category"), ("newest", "Neueste", "Newest"),
                    ("updated", "Zuletzt aktualisiert", "Last updated"), ("tested", "Zuletzt getestet", "Last tested"),
                    ("name", "Name", "Name"))
    sort_buttons = "".join(f'<button type="button" data-sort="{key}" aria-pressed="{str(not key).lower()}">{labels[en]}</button>'
                           for key, *labels in sortierungen)
    kat_zahl = len(kategorien)
    anzahl = len(sichtbar)
    if kategorie:
        intro = KATEGORIE_INTRO[kategorie][en]
        count = f"{anzahl} " + (("Skript", "script") if anzahl == 1 else ("Skripte", "scripts"))[en]
        crumbs = brotkrumen(en, [("Nodvard Scripts", "../"), (name, "")])
    else:
        intro = ("Installers for Proxmox VE and Docker Compose." if en else "Installer für Proxmox VE und Docker Compose.")
        count = f"{anzahl} {'scripts in' if en else 'Skripte in'} {kat_zahl} {'categories' if en else 'Kategorien'}"
        crumbs = ""
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-catalog" data-base="{prefix}" data-category="{kategorie}">
  {crumbs}
  <header class="scripts-heading">
    <div class="script-category-title">{symbol(kategorie) if kategorie else ''}<h1>{esc(name)}</h1></div>
    <p>{intro}</p>
    <p class="scripts-catalog-count">{count}</p>
  </header>
  <div class="scripts-catalog-layout">
    <aside class="scripts-rail">
      <h2><a href="{prefix}kategorien.html">{'Categories' if en else 'Kategorien'}</a></h2>
      <ul>{''.join(cats)}</ul>
      <a class="scripts-rail-feed" href="{prefix}neu.xml">{ui_symbol('rss')} {'New scripts via RSS' if en else 'Neue Skripte als RSS'}</a>
    </aside>
    <div class="scripts-catalog-body">
      {bibliothek(en)}
      <div class="script-tools" data-werkzeuge hidden>
        <div class="scripts-sort" role="group" aria-label="{'Sort by' if en else 'Sortieren nach'}">{sort_buttons}</div>
        <div class="scripts-toolbar">
          <div class="script-search">
            <label class="sr" for="skripte-suche">{'Filter scripts' if en else 'Skripte filtern'}</label>
            {ui_symbol('search')}<input type="search" id="skripte-suche" placeholder="{'Filter by app or port' if en else 'Nach App oder Port filtern'}" autocomplete="off">
          </div>
          <div class="scripts-types" role="group" aria-label="{'Type' if en else 'Typ'}">{typen}</div>
          <button type="button" class="scripts-action script-filter-toggle" aria-controls="skripte-filter" aria-expanded="false" data-filter-toggle>{ui_symbol('filter')} <span data-filter-label>Filter</span></button>
          <div class="script-view" role="group" aria-label="{'View' if en else 'Ansicht'}">
            <button type="button" data-view="cards" aria-pressed="true" aria-label="{'Grid' if en else 'Raster'}" title="{'Grid' if en else 'Raster'}">{ui_symbol('grid')}</button>
            <button type="button" data-view="list" aria-pressed="false" aria-label="{'List' if en else 'Liste'}" title="{'List' if en else 'Liste'}">{ui_symbol('list')}</button>
          </div>
        </div>
        <dialog class="scripts-dialog scripts-filter-dialog" id="skripte-filter" aria-labelledby="scripts-filter-heading">
          <header><h2 id="scripts-filter-heading">Filter</h2>
          <form method="dialog"><button class="scripts-action" aria-label="{'Close filters' if en else 'Filter schließen'}">{ui_symbol('close')}</button></form></header>
          <fieldset><legend>{'Category' if en else 'Kategorie'}</legend>
            <div class="script-filter-options">{''.join(options)}</div>
          </fieldset>
          <label class="script-check"><input type="checkbox" id="skripte-test"> {'Real-world tests only' if en else 'Nur echt getestet'}</label>
          <form class="scripts-filter-submit" method="dialog"><button class="scripts-action">{'Show scripts' if en else 'Skripte anzeigen'}</button></form>
        </dialog>
        <div class="script-active" data-active hidden>
          <ul aria-label="{'Active filters' if en else 'Aktive Filter'}" data-chips
              data-remove="{'Remove filter' if en else 'Filter entfernen'}"></ul>
          <button type="button" class="scripts-action" data-reset>{'Clear all' if en else 'Alle löschen'}</button>
        </div>
      </div>
      <section class="script-results" aria-label="{'Scripts' if en else 'Skripte'}">
        <div class="script-results-heading">
          <p id="skripte-zahl" data-one="{'1 match' if en else '1 Treffer'}"
             data-many="{{n}} {'matches' if en else 'Treffer'}"
             data-partial="{{n}} {'matches · {shown} shown' if en else 'Treffer · {shown} angezeigt'}" role="status">{count}</p>
          <p data-preview{' hidden' if kategorie else ''}>{'Preview' if en else 'Vorschau'}: {CATEGORY_PREVIEW} {'per category' if en else 'pro Kategorie'}</p>
        </div>
        <div data-groups{' hidden' if kategorie else ''}>{groups_html}</div>
        <ul class="script-grid" data-skripte{' hidden' if not kategorie else ''}>{cards}</ul>
        <table class="script-table" role="table" aria-label="{'Scripts' if en else 'Skripte'}" hidden>
          <thead><tr>{th}</tr></thead>
          <tbody data-list></tbody>
        </table>
        <template id="script-row-template"><tr role="row"><th scope="row" role="rowheader">{app_logo('', None)}<a></a></th>{td}<td role="cell">{favorit('', en)}</td></tr></template>
        <template id="script-card-template">{karte(None, en, heading="h2")}</template>
        <div class="script-empty" hidden>
          <p>{'No matches. Try a shorter search or remove a filter.' if en else 'Keine Treffer. Kürze den Suchbegriff oder entferne einen Filter.'}</p>
        </div>
        <button type="button" class="scripts-action" data-more hidden>{'Load more' if en else 'Weitere laden'}</button>
      </section>
    </div>
  </div>
  <p class="scripts-mobile-feed"><a href="{prefix}neu.xml">{ui_symbol("rss")} {'New scripts via RSS' if en else 'Neue Skripte als RSS'}</a></p>
</div>
</main>"""


def brotkrumen(en, items):
    links = "".join(f'<li><a href="{esc(url)}">{esc(name)}</a></li>' for name, url in items[:-1])
    return (f'<nav class="script-crumbs" aria-label="{"Breadcrumb" if en else "Brotkrumen"}"><ol>'
            f'{links}<li aria-current="page">{esc(items[-1][0])}</li></ol></nav>')


def pruefbefehl(checksum, filename):
    return f"printf '%s\\n' '{checksum}  {filename}' | sha256sum --check --strict"


def wartungsabschnitte(e, en):
    if not e.get("ct"):
        return ""
    sid = e["id"]
    download, _, start = e["befehl"]
    verify = pruefbefehl(e["sha256"], sid + ".sh")
    prompt = "CT ID" if en else "CT-ID"
    abschnitte = []
    for action, description in WARTUNG.items():
        titel = AKTIONEN[action][en]
        aufruf = f'NS_AKTION={action} NS_CTID="$ctid"'
        eingabe = f"read -r -p '{prompt} ' ctid"
        if action == "sichern":
            eingabe += " &&\n" + ("read -r -p 'Backup storage ' storage" if en else "read -r -p 'Sicherungsspeicher ' storage")
            aufruf += ' NS_BACKUP_STORAGE="$storage"'
        befehl = f"{eingabe} &&\n{download} &&\n{verify} &&\n{aufruf} {start}"
        abschnitte.append(f'''<section class="scripts-detail-panel" id="{action}" data-detail-action>
        <header class="scripts-install-head"><h2>{titel}</h2>
          <a class="scripts-action" href="generator.html?skript={sid}&amp;aktion={action}">{'Open in generator' if en else 'Im Generator öffnen'}</a></header>
        <p>{description[en]}</p>
        {command(sid, action, titel, befehl, en)}
      </section>''')
    return "\n      ".join(abschnitte)


def messung_html(e, en):
    messung = e.get("messung")
    if not messung:
        return ""
    ram, disk, bereit, reboot = (messung[k] for k in ("ram_mib_leerlauf", "platte_mib", "sek_bis_bereit", "sek_nach_neustart"))
    rows = [("Idle RAM" if en else "RAM im Leerlauf", f"{ram} MiB"),
            ("Disk used" if en else "Belegte Platte", f"{disk} MiB"),
            ("Time to ready" if en else "Zeit bis bereit", dauer(bereit)),
            ("After restart" if en else "Nach Neustart", dauer(reboot)),
            ("Containers" if en else "Container", f'{messung["lxc_anzahl"]} LXC · {messung["container_anzahl"]} Docker')]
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
        <p>{hinweis} · {zeit(messung["datum"], en)} · <code>{esc(messung["version"])}</code></p>
        {bild}
      </section>'''


def testverlauf_html(e, en):
    verlauf = e.get("testverlauf", [])
    version = e.get("test_version") or e.get("version")
    if not verlauf and e.get("getestet") and version:
        verlauf = [dict(bestanden=True, datum=e["getestet"], version=version)]
    items = []
    for test in verlauf:
        passed = test["bestanden"]
        label = ("Passed" if en else "Bestanden") if passed else ("Failed" if en else "Fehlgeschlagen")
        items.append(f'<li data-result="{"passed" if passed else "failed"}"><strong>{label}</strong> '
                     f'<code>{esc(test["version"])}</code> {zeit(test["datum"], en)}</li>')
    if not items:
        return ""
    return f'<h3>{"Recent real tests" if en else "Letzte Echttests"}</h3><ul class="scripts-test-history">{"".join(items)}</ul>'


def detail(e, en, related, app_daten):
    sid = e["id"]
    name = display_name(e, en)
    L = "en" if en else "de"
    reqs = "".join(f"<li>{esc(r)}</li>" for r in e["anforderungen_" + L])
    is_lxc = e["typ"] == "lxc"
    if is_lxc:
        where = "Run as root in the shell of the Proxmox node." if en else "Auf dem Proxmox-Knoten als root ausführen."
        changes = ("Creates an unprivileged Debian 13 container, installs Docker and starts the app in it."
                   if en else "Legt einen unprivilegierten Debian-13-Container an, installiert Docker und startet darin die Anwendung.")
        preparation = ""
        download, read, start = e["befehl"]
        filename = download.split()[3]
    else:
        where = ("Run on the Docker host in a shell with access to Docker Compose."
                 if en else "Auf dem Docker-Host in einer Shell mit Zugriff auf Docker Compose ausführen.")
        changes = ("Downloads a Compose file and starts the container with a persistent data volume."
                   if en else "Lädt eine Compose-Datei herunter und startet den Container mit einem persistenten Daten-Volume.")
        prepare, download, read, start = e["befehl"]
        filename = "compose.yml"
        preparation = command(sid, "prepare", "Create and open the folder" if en else "Ordner anlegen und öffnen", prepare, en)
    review = command(sid, "review", "Read the downloaded file" if en else "Heruntergeladene Datei lesen", read, en)
    verify = command(sid, "verify", "Calculate SHA-256" if en else "SHA-256 berechnen", f"sha256sum {filename}", en)
    dry = ""
    if e.get("trockenlauf"):
        dry = command(sid, "dry", "Show planned changes" if en else "Geplante Änderungen anzeigen", e["trockenlauf"] + " " + start, en)
    elif not is_lxc:
        dry = command(sid, "preview", "Preview the Compose configuration" if en else "Compose-Konfiguration anzeigen", "docker compose config", en)
    stand = e["stand"].rsplit("/", 1)[-1] if e["stand"] else ""
    rows = [("Installation" if en else "Installationsart", esc(install_type(e, en))),
            ("Target system" if en else "Zielsystem", esc(target(e, en))),
            ("Ports", esc(ports_text(e)))]
    vt = vorgaben_text(e, en)
    test_rows = [("Last real test" if en else "Letzter Echttest",
                  zeit(e["getestet"], en) if e.get("getestet") else ("Untested" if en else "Ungetestet"))]
    if e.get("getestet"):
        environment = ("Docker host" if en else "Docker-Host") if e["typ"] == "docker" else "Proxmox VE"
        if e.get("test_proxmox"):
            environment += " " + e["test_proxmox"]
        if e.get("test_arch"):
            environment += " · " + e["test_arch"]
        test_rows.append(("Test environment" if en else "Testumgebung", esc(environment)))
    if e.get("test_version"):
        test_rows.append(("Tested product version" if en else "Getestete Produktversion", esc(e["test_version"])))
    test_rows.append(("Resource defaults" if en else "Ressourcenvorgaben", esc(vt) if vt else "—"))
    image_refs = []
    for info in images(e):
        ref = info["image"]
        if info.get("version"):
            ref += ":" + info["version"]
        image_refs.append(f"<code>{esc(ref)}</code>")
    if image_refs:
        if sid == "deck-lxc" and not e.get("version"):
            image_refs[0] += (" (published version, determined during installation)" if en
                              else " (veröffentlichte Version, wird beim Installieren ermittelt)")
        test_rows.append(("Images" if len(image_refs) > 1 else "Image", "<br>".join(image_refs)))
    summary = faktliste(test_rows)
    if stand:
        rows.append(("Download commit" if en else "Download-Commit", f'<a href="{esc(e["stand"])}"><code>{stand[:12]}</code></a>'))
    ablauf = ""
    if e.get("ct"):
        ablauf = ("""    <h2>How the script works</h2>
    <ul>
      <li>It loads the shared library from <code>nodvard.com/scripts/lib/lxc.sh</code> and checks its SHA-256 checksum, which is written into the script. If the checksum does not match, it stops.</li>
      <li>It checks that it runs as root on a Proxmox VE node and that the node reaches the Debian package server.</li>
      <li>In a terminal it asks for container ID, host name, storage for the template and for the container, cores, memory, disk and network bridge, and Enter accepts the default shown. Without a terminal you must set <code>NS_CTID</code>, <code>NS_HOSTNAME</code>, <code>NS_TEMPLATE_STORAGE</code>, <code>NS_STORAGE</code>, <code>NS_CORES</code>, <code>NS_MEMORY</code>, <code>NS_DISK</code> and <code>NS_BRIDGE</code>.</li>
      <li>It uses DHCP by default. For a static address, set <code>NS_IP</code> and <code>NS_GATEWAY</code> together. Set <code>NS_DNS</code> if you need a specific name server.</li>
      <li>It picks the Debian 13 template that matches the architecture of the node, downloads it if needed and creates an unprivileged container that starts again after a restart of the node.</li>
      <li>It waits for DNS in the container, installs Docker and Docker Compose from the Debian packages, writes <code>/opt/%s/compose.yml</code> with fixed image versions and starts the services.</li>
      <li>At the end it shows the address, the port and the first step. With <code>NS_DRY_RUN=1</code> it only prints the planned commands.</li>
      <li>If something fails, it asks in a terminal whether to remove the new container. With <code>NS_REMOVE_ON_ERROR=1</code> it removes it, otherwise the container stays for troubleshooting.</li>
    </ul>
""" if en else """    <h2>So arbeitet das Skript</h2>
    <ul>
      <li>Es lädt die gemeinsame Bibliothek von <code>nodvard.com/scripts/lib/lxc.sh</code> und prüft ihre SHA-256-Prüfsumme, die im Skript steht. Stimmt sie nicht, bricht es ab.</li>
      <li>Es prüft, dass es als root auf einem Proxmox-VE-Knoten läuft und der Knoten den Debian-Paketserver erreicht.</li>
      <li>Im Terminal fragt es Container-ID, Hostname, Speicher für die Vorlage und für den Container, Kerne, Arbeitsspeicher, Platte und Netzwerkbrücke ab, und Enter übernimmt den angezeigten Wert. Ohne Terminal musst du <code>NS_CTID</code>, <code>NS_HOSTNAME</code>, <code>NS_TEMPLATE_STORAGE</code>, <code>NS_STORAGE</code>, <code>NS_CORES</code>, <code>NS_MEMORY</code>, <code>NS_DISK</code> und <code>NS_BRIDGE</code> setzen.</li>
      <li>Standardmäßig nutzt es DHCP. Für eine feste Adresse setze <code>NS_IP</code> und <code>NS_GATEWAY</code> gemeinsam. Mit <code>NS_DNS</code> kannst du einen bestimmten Nameserver wählen.</li>
      <li>Es wählt die Debian-13-Vorlage passend zur Architektur des Knotens, lädt sie bei Bedarf herunter und legt einen unprivilegierten Container an, der nach einem Neustart des Knotens wieder startet.</li>
      <li>Es wartet im Container auf DNS, installiert Docker und Docker Compose aus den Debian-Paketen, schreibt <code>/opt/%s/compose.yml</code> mit festen Image-Versionen und startet die Dienste.</li>
      <li>Am Ende zeigt es Adresse, Port und den ersten Schritt. Mit <code>NS_DRY_RUN=1</code> zeigt es nur die geplanten Befehle.</li>
      <li>Geht etwas schief, fragt es im Terminal, ob der neue Container entfernt werden soll. Mit <code>NS_REMOVE_ON_ERROR=1</code> entfernt es ihn, sonst bleibt er zur Fehlersuche erhalten.</li>
    </ul>
""") % sid
    kat = e["kategorie"]
    crumbs = brotkrumen(en, [("Nodvard Scripts", "./"), (KATEGORIEN[kat][en], f"kategorie/{kat}.html"), (name, "")])
    related_links = ""
    if related:
        related_links = highlights(related, "Related scripts" if en else "Ähnliche Skripte", en)
    crumbs = crumbs.replace('href="./"', 'href="./" data-catalog-back', 1)
    note = '<p class="lang-note">The Deck and Dock app interfaces are currently in German.</p>' if en and not e.get("ct") else ""
    result = outcome(e, en)
    file_label = ("View script" if en else "Skript ansehen") if is_lxc else ("View Compose file" if en else "Compose-Datei ansehen")
    hinweise = e.get("hinweise_" + L)
    if isinstance(hinweise, str):
        hinweise = [hinweise]
    hinweise_html = ""
    if hinweise:
        items = "".join(f"<li>{esc(hinweis)}</li>" for hinweis in hinweise)
        hinweise_html = f'<section class="scripts-detail-panel"><h2>{"Notes" if en else "Hinweise"}</h2><ul>{items}</ul></section>'
    label = ("Customize in the generator" if en else "Im Generator anpassen") if e.get("ct") else (
        "Open in the generator" if en else "Im Generator öffnen")
    generator_link = f'<a class="scripts-action scripts-primary" href="generator.html?skript={esc(sid)}">{ui_symbol("code")} {label}</a>'
    actions = AKTIONEN if e.get("ct") else {"install": AKTIONEN["install"]}
    anchors = [("about", ("Über", "About")), *actions.items(),
               ("details", ("Details", "Details")), ("changes", ("Änderungen", "Changes"))]
    tabs = "".join(f'<li><a href="#{key}"{" data-detail-tab" if key in actions else ""}>{labels[en]}</a></li>'
                   for key, labels in anchors)
    changelog = "".join(f'<li>{zeit(tag, en)} {esc(titel)} '
                        f'<a href="{SCRIPT_REPO}{commit}"><code>{commit[:12]}</code></a></li>'
                        for commit, tag, titel in e.get("verlauf", []))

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
            return "—"
        url = snapshot.get(url_key)
        return external(url, snapshot[key]) if url else esc(snapshot[key])

    version_value = version_link("version", "versionsquelle")
    if sid == "ollama":
        version_value = f'Ollama {version_value}<br>Open WebUI {version_link("version_oberflaeche", "versionsquelle_oberflaeche")}'
    source_name = urlsplit(e["quellcode"]).path.strip("/")
    source = external(e["quellcode"], source_name)
    if (stars := snapshot.get("sterne")) is not None:
        if snapshot.get("sterne_gerundet"):
            compact = f"{stars / 1000:.1f}"
            amount = compact + "k" if en else compact.replace(".", ",") + " Tsd."
        else:
            amount = f"{stars:,}" if en else f"{stars:,}".replace(",", ".")
        source += f'<span class="scripts-stars" aria-label="{amount} GitHub {"stars" if en else "Sterne"}">{ui_symbol("star")} {amount}</span>'
    version_label = "Latest version" if en else "Neueste Version"
    if not snapshot.get("version") and e["typ"] == "docker" and e.get("version"):
        version_label = "Image tag" if en else "Image-Tag"
        version_value = f'<code>{esc(e["version"])}</code>'
    app_facts = [(version_label, version_value),
                 ("License" if en else "Lizenz", license_name),
                 ("Website" if en else "Webseite", external(app_url, urlsplit(app_url).netloc.removeprefix("www."))),
                 ("Docs" if en else "Doku", external(docs_url, "Open" if en else "Öffnen")),
                 (("Image source" if en else "Quellcode des Images") if sid == "minecraft" else
                  ("Source" if en else "Quellcode"), source)]
    if e.get("quellcode_oberflaeche"):
        app_facts.append(("Web interface" if en else "Weboberfläche",
                          external(e["quellcode_oberflaeche"], "Open WebUI")))
    if e.get("quellcode_app"):
        app_facts.append(("Game license" if en else "Spiel-Lizenz", external(e["quellcode_app"], "Minecraft EULA")))

    getest = e.get("getestet")
    real_test = zeit(getest, en) if getest else ("Untested" if en else "Ungetestet")
    date_added = zeit(e["hinzugefuegt"], en)
    date_changed = zeit(e["geaendert"], en)
    script_facts = [("Category" if en else "Kategorie", f'<a href="kategorie/{kat}.html">{KATEGORIEN[kat][en]}</a>'),
                    ("Origin" if en else "Herkunft", esc(HERKUNFT[e["herkunft"]][en])),
                    ("Added" if en else "Hinzugefügt", date_added),
                    ("Last updated" if en else "Zuletzt geändert", date_changed),
                    ("Last real test" if en else "Letzter Echttest", real_test),
                    ("File" if en else "Datei", external(e["ansehen"], file_label)),
                    ("Checksum" if en else "Prüfsumme", f'<code class="scripts-checksum">{esc(e["sha256"])}</code>')]
    architecture = e.get("architektur") or ("x86-64 / ARM64" if e["typ"] == "docker" else
                                          ("amd64 (tested), arm64 not yet tested" if en else "amd64 (getestet), arm64 noch ungetestet"))
    test_badge = (("Tested on " if en else "Echt getestet am ") + real_test) if getest else real_test
    v = e.get("vorgaben") or {}
    defaults = [("Ports", esc(ports_text(e)) or "—"), ("System", esc(target(e, en))),
                ("Architecture" if en else "Architektur", esc(architecture)),
                ("CPU cores" if en else "CPU-Kerne", esc(v.get("cores", "—"))),
                ("RAM", f'{v["memory"]} MiB' if v.get("memory") else "—"),
                ("Disk" if en else "Platte", f'{v["disk"]} GiB' if v.get("disk") else "—")]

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
    {app_logo(sid, kat, 72, eager=True)}
    <div class="scripts-detail-title">
      <h1>{esc(name)}</h1>
      <p class="script-badges"><span class="script-badge">{TYPEN[e["typ"]][en]}</span>
        <span class="script-badge">{esc(architecture)}</span>
        <span class="script-badge scripts-test-badge">{ui_symbol('check')} {test_badge}</span></p>
    </div>
    <div class="scripts-detail-actions">
      <a class="scripts-action" href="{esc(issue)}">{ui_symbol('issue')} {'Report a problem' if en else 'Problem melden'}</a>
      {favorit(sid, en)}
      <button type="button" class="scripts-action" data-share data-copied="{'Link copied.' if en else 'Link kopiert.'}"
        aria-label="{share_label}" title="{share_label}" hidden>{ui_symbol('share')}</button>
      <span role="status" data-share-status></span>
    </div>
  </header>
  <nav class="scripts-detail-tabs" aria-label="{'On this page' if en else 'Auf dieser Seite'}"><ul>{tabs}</ul></nav>
  <div class="scripts-detail-layout">
    <div class="prose docs scripts-detail-main">
      <section class="scripts-detail-panel" id="about">
        <h2>{'About' if en else 'Über'}</h2>
        <p>{esc(e["beschreibung_lang_" + L])}</p>
        {note}
      </section>
      <section class="scripts-detail-panel" id="install" data-detail-action>
        <header class="scripts-install-head"><h2>{'Install' if en else 'Installieren'}</h2>{generator_link}</header>
        <p><strong>{where}</strong> {changes}</p>
        <details class="scripts-requirements"><summary>{'Requirements' if en else 'Voraussetzungen'}</summary><ul>{reqs}</ul></details>
        <ol class="scripts-install-steps" role="list">
          <li><h3>{'Download' if en else 'Herunterladen'}</h3>
            {preparation}{command(sid, "download", "Download the file" if en else "Datei herunterladen", download, en)}</li>
          <li><h3>{'Review and verify' if en else 'Datei lesen und prüfen'}</h3>
            {review}{verify}
            {command(sid, "sha", "Expected SHA-256" if en else "Erwartete SHA-256-Prüfsumme", e["sha256"], en)}</li>
          <li><h3>{'Preview' if en else 'Vorschau ausführen'}</h3>{dry}</li>
          <li><h3>{'Start' if en else 'Starten'}</h3>{command(sid, "start", "Start installation" if en else "Installation starten", start, en)}</li>
        </ol>
      </section>
      {wartungsabschnitte(e, en)}
      {hinweise_html}
      <section class="scripts-detail-panel scripts-outcome">
        {result}
      </section>
      {messung_html(e, en)}
      <section class="scripts-detail-panel" id="details">
        <h2>{'Test details' if en else 'Testdetails'}</h2>
        {summary}
        {faktliste(rows)}
        {testverlauf_html(e, en)}
        {f'<details class="scripts-requirements"><summary>{"How the script works" if en else "So arbeitet das Skript"}</summary>{ablauf}</details>' if ablauf else ''}
        <p><a href="{'docs/#how-it-works' if en else 'docs/#ablauf'}">{'LXC installer docs' if en else 'Doku zu den LXC-Installern'}</a></p>
      </section>
      <section class="scripts-detail-panel scripts-changes" id="changes">
        <h2>{'Changes' if en else 'Änderungen'}</h2>
        {faktliste([("Added" if en else "Hinzugefügt", date_added), ("Last updated" if en else "Zuletzt geändert", date_changed)])}
        {f'<ol class="scripts-changelog">{changelog}</ol>' if changelog else ''}
      </section>
      {related_links}
    </div>
    <aside class="scripts-detail-aside" aria-label="{'Script facts' if en else 'Skriptdaten'}">
      <section><h2>{ui_symbol('app')} App</h2>{faktliste(app_facts)}</section>
      <section><h2>{ui_symbol('code')} {'Script' if en else 'Skript'}</h2>{faktliste(script_facts)}</section>
      <section><h2>{ui_symbol('settings')} {'Defaults' if en else 'Vorgaben'}</h2>{faktliste(defaults)}</section>
    </aside>
  </div>
</div>
</main>"""


def command(sid, key, heading, value, en):
    cid = f"cmd-{sid}-{key}"
    copy, done = ("Copy", "Copied") if en else ("Kopieren", "Kopiert")
    return f"""<div class="cmd">
      <div class="cmd-head"><span>{heading}</span><span class="sr" role="status"></span><button type="button" aria-label="{copy} – {heading}" data-done="{done}" hidden data-copy="{cid}">{copy}</button></div>
      <pre tabindex="0"><code id="{cid}"{" data-live-command" if sid == "generator" else ""}>{esc(value)}</code></pre>
    </div>"""


def outcome(e, en):
    heading = "<h2>After installation</h2>" if en else "<h2>Nach der Installation</h2>"
    sid = e["id"]
    host = "&lt;your-server&gt;" if en else "&lt;dein-server&gt;"
    if sid.startswith("deck-"):
        logs = "docker compose logs nodvard-deck"
        if sid == "deck-lxc":
            logs = "pct exec &lt;CTID&gt; -- sh -c 'cd /opt/nodvard-deck &amp;&amp; docker compose logs nodvard-deck'"
            host = "&lt;container-ip&gt;"
        link = "../get-started.html#in-your-browser" if en else "../loslegen.html#im-browser"
        result = (f'Open <code>http://{host}:8080</code>. Get the setup code with <code>{logs}</code>, then <a href="{link}">follow the setup wizard</a>.' if en
                  else f'Öffne <code>http://{host}:8080</code>. Hole den Einrichtungscode mit <code>{logs}</code> und <a href="{link}">folge dem Einrichtungsassistenten</a>.')
    elif sid == "dock-compose":
        link = "../dock.html#install" if en else "../dock.html#installieren"
        result = (f'Open <code>http://{host}:8080</code> and get the setup code with <code>docker compose logs nodvard-dock</code>. <a href="{link}">Dock setup</a>' if en
                  else f'Öffne <code>http://{host}:8080</code> und hole den Einrichtungscode mit <code>docker compose logs nodvard-dock</code>. <a href="{link}">Dock einrichten</a>')
    else:
        info = e.get("echttest") or {}
        if info:
            port = info["port"]
            proto = info.get("protokoll", "http")
            if info.get("ziel") == "loopback":
                host = "127.0.0.1"
            else:
                host = "&lt;container-ip&gt;"
            prefix = f"{proto}://" if proto in ("http", "https") else ""
            address = f"<code>{prefix}{host}:{port}{esc(info.get('pfad', ''))}</code>"
            if sid == "vaultwarden":
                address = f"<code>{host}:{port}</code>"
            result = (f"Service address {address}." if en else f"Dienstadresse {address}.")
            first = e.get("erster_schritt_" + ("en" if en else "de"))
            result += " " + esc(first) if first else ""
        else:
            result = ("Use the address and first step printed by the installer." if en
                      else "Nutze die Adresse und den ersten Schritt, die der Installer ausgibt.")
    return f"{heading}<p>{result}</p>"


def dokulink(anchor, en):
    return f'<a href="docs/#{anchor}">{"Field documentation" if en else "Doku zum Feld"}</a>'


def eingabefelder(felder, en, optional=()):
    teile = []
    for name, muster, tastatur, labels, hilfe in felder:
        default_help = ""
        if name in optional:
            default_help = (" Leave blank to choose on the node." if en
                            else " Leer lassen, um am Knoten auszuwählen.")
        teile.append(f"""      <div class="script-field">
        <label for="{name}">{labels[en]}</label>
        <input id="{name}" name="{name}" inputmode="{tastatur}" data-pattern="{esc(muster)}" aria-describedby="{name}-help {name}-error">
        <small id="{name}-help">{hilfe[en]}{default_help}</small>
        <small>{dokulink(name, en)}</small>
        <small class="script-error" id="{name}-error" aria-live="polite"></small>
      </div>""")
    return "\n".join(teile)


def generator(eintraege, en):
    groups = []
    for kat, labels in KATEGORIEN.items():
        links = "".join(f'<li><a href="{esc(e["id"])}.html">{esc(display_name(e, en))}</a></li>'
                        for e in eintraege if e["kategorie"] == kat)
        if links:
            groups.append(f'<details><summary>{labels[en]}</summary><ul>{links}</ul></details>')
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
    steps = []
    step_labels = {
        "download": ("1 Herunterladen", "1 Download"),
        "verify": ("2 Prüfen", "2 Verify"),
        "dry": ("3 Probelauf", "3 Dry run"),
        "start": ("4 Starten", "4 Start"),
    }
    for key, label in step_labels.items():
        source = ""
        if key == "verify":
            source = ('<p class="script-expected-checksum">SHA-256 <code data-expected-checksum></code></p>'
                      f'<p><a data-generator-source href="./">{"View source file" if en else "Quelldatei ansehen"}</a></p>')
        dry_label = ' data-dry-label="' + ("4 Start (dry run)" if en else "4 Starten (Trockenlauf)") + '"' if key == "start" else ""
        steps.append(f'<li data-step="{key}"{dry_label}>{command("generator", key, label[en], "", en)}{source}</li>')
    optional = ("NS_CTID", "NS_STORAGE", "NS_TEMPLATE_STORAGE")
    aktionen = "".join(f'<button type="button" class="scripts-action" data-aktion="{key}" '
                       f'aria-pressed="{"true" if key == "install" else "false"}">{label[en]}</button>'
                       for key, label in AKTIONEN.items())
    wartungstexte = "".join(f'<p data-wartung="{key}" hidden>{label[en]}</p>' for key, label in WARTUNG.items())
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
      <input id="generator-search" type="text" role="combobox" aria-autocomplete="list" aria-haspopup="listbox"
             aria-controls="generator-suggestions" aria-expanded="false" aria-describedby="generator-matches"
             placeholder="{'Name, category, port or image' if en else 'Name, Kategorie, Port oder Image'}" autocomplete="off" spellcheck="false">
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
  <div class="script-generator-layout" data-generator-layout data-doc-label="{'Field documentation' if en else 'Doku zum Feld'}" hidden>
    <section class="script-selection" aria-label="{'Selected script' if en else 'Gewähltes Skript'}">
      <div class="script-card-title">{symbol()}<div>
        <p class="script-kat" data-selected="category"></p><h2 data-selected="name"></h2>
      </div><span class="script-badge" data-selected="type"></span></div>
      <p data-selected="description"></p>
      <dl class="script-facts">
        <div><dt>{'Resource defaults' if en else 'Ressourcenvorgaben'}</dt><dd data-selected="resource"></dd></div>
        <div><dt>Ports</dt><dd data-selected="ports"></dd></div>
        <div><dt>{'Last real test' if en else 'Letzter Echttest'}</dt><dd data-selected="testDate"></dd></div>
      </dl>
      <p data-standard hidden>{'This entry uses the standard commands from its guide.' if en else 'Dieser Eintrag verwendet die Standardbefehle aus der Anleitung.'}</p>
      <a data-generator-detail href="./">{'Guide and checksum' if en else 'Anleitung und Prüfsumme'}</a>
      <div class="script-action-tabs" data-action-tabs role="group" aria-label="{'Script action' if en else 'Skriptaktion'}" hidden>{aktionen}</div>
    </section>
    <form class="script-form" id="generator-einstellungen" tabindex="-1" data-generator {messages} autocomplete="off" novalidate>
      <div class="script-form-head">
        <h2>{'Installation settings' if en else 'Installationseinstellungen'}</h2>
        <div class="script-setting-tools">
          <a href="#generator-befehle">{'Jump to commands' if en else 'Zu den Befehlen'}</a>
          <button type="button" class="btn" data-generator-reset>{'Reset to defaults' if en else 'Auf Vorgaben zurücksetzen'}</button>
        </div>
      </div>
      <fieldset>
        <legend>{'Basics' if en else 'Grundlagen'}</legend>
{eingabefelder(FELDER[:2], en, optional)}
      </fieldset>
      <fieldset>
        <legend>{'Resources' if en else 'Ressourcen'}</legend>
{eingabefelder(FELDER[2:5], en)}
        <p class="note-small" data-ram-hint hidden></p>
      </fieldset>
      <fieldset data-network>
        <legend>{'Network' if en else 'Netzwerk'}</legend>
        <div class="script-field">
          <label for="generator-ip-mode">{'IPv4 configuration' if en else 'IPv4-Konfiguration'}</label>
          <select id="generator-ip-mode"><option value="dhcp">DHCP</option><option value="static">{'Static IP' if en else 'Feste IP'}</option></select>
          <small>{dokulink("NS_IP", en)}</small>
        </div>
{eingabefelder(FELDER[5:6], en)}
        <div class="script-network-fields" data-static hidden>
{eingabefelder(NETZWERKFELDER, en)}
        </div>
      </fieldset>
      <fieldset>
        <legend>{'Storage' if en else 'Speicher'}</legend>
{eingabefelder(FELDER[6:], en, optional)}
      </fieldset>
      <fieldset>
        <legend>{'Advanced' if en else 'Erweitert'}</legend>
        <div class="script-field">
          <label class="script-check" for="NS_DRY_RUN"><input type="checkbox" id="NS_DRY_RUN" name="NS_DRY_RUN" value="1">
            {'Use dry run for the start command' if en else 'Startbefehl als Trockenlauf ausgeben'}</label>
          <small>{dokulink("NS_DRY_RUN", en)}</small>
        </div>
        <div class="script-field">
          <label for="NS_REMOVE_ON_ERROR">{'Cleanup on failure' if en else 'Aufräumen bei Fehler'}</label>
          <select id="NS_REMOVE_ON_ERROR" name="NS_REMOVE_ON_ERROR">
            <option value="">{'Ask in the terminal' if en else 'Im Terminal nachfragen'}</option>
            <option value="0">{'Keep the container' if en else 'Container behalten'}</option>
            <option value="1">{'Remove the new container' if en else 'Neuen Container entfernen'}</option>
          </select>
          <small>{dokulink("NS_REMOVE_ON_ERROR", en)}</small>
        </div>
        <div class="script-app-fields" data-app-fields></div>
      </fieldset>
      <p class="note-small">{pruefung}</p>
    </form>
    <div class="script-output" id="generator-befehle" tabindex="-1">
      <h2>{'Installation commands' if en else 'Installationsbefehle'}</h2>
      <p data-proxmox><strong>{'Run on the Proxmox node as root.' if en else 'Auf dem Proxmox-Knoten als root ausführen.'}</strong></p>
      <p data-docker hidden><strong>{'Run on the Docker host in a shell with Docker Compose access.' if en else 'Auf dem Docker-Host in einer Shell mit Docker-Compose-Zugriff ausführen.'}</strong></p>
      <p data-invalid-command role="status" hidden>{'Correct the highlighted fields to see the dry run and start commands.' if en else 'Korrigiere die markierten Felder, um Probelauf und Startbefehl zu sehen.'}</p>
      <ol class="script-command-list">{''.join(steps)}</ol>
      <p class="script-share"><a data-share href="./">{'Link to these settings' if en else 'Link zu diesen Einstellungen'}</a>
      <span>{'The address contains these settings. Share it only if the values can be public.' if en else 'Die Adresse enthält diese Einstellungen. Teile sie nur, wenn die Werte öffentlich sein dürfen.'}</span></p>
    </div>
    <div class="script-mobile-switch" role="group" aria-label="{'Generator sections' if en else 'Generatorbereiche'}">
      <button type="button" data-panel="settings" aria-controls="generator-einstellungen" aria-pressed="true">{'Settings' if en else 'Einstellungen'}</button>
      <button type="button" data-panel="commands" aria-controls="generator-befehle" aria-pressed="false">{'Commands' if en else 'Befehle'}</button>
    </div>
    <section class="script-maintenance scripts-detail-panel" data-maintenance hidden>
      <h2 data-action-title></h2>
      <p><strong>{'Run on the Proxmox node as root.' if en else 'Auf dem Proxmox-Knoten als root ausführen.'}</strong></p>
      {wartungstexte}
      <div class="script-maintenance-fields">
        <div class="script-field"><label for="maintenance-ctid">{'Existing CT ID' if en else 'Bestehende CT-ID'}</label>
          <input id="maintenance-ctid" inputmode="numeric" required pattern="[1-9][0-9]{{2,8}}" aria-describedby="maintenance-ctid-help">
          <small id="maintenance-ctid-help">{'Enter 3 to 9 digits, starting at 100.' if en else 'Gib 3 bis 9 Ziffern ein, ab 100.'}</small></div>
        <div class="script-field" data-backup-field hidden><label for="maintenance-storage">{'Backup storage' if en else 'Sicherungsspeicher'}</label>
          <input id="maintenance-storage" required pattern="[a-zA-Z0-9][a-zA-Z0-9_.\\-]*" aria-describedby="maintenance-storage-help">
          <small id="maintenance-storage-help">{'Proxmox storage ID with backup content enabled.' if en else 'ID eines Proxmox-Speichers mit aktivierten Sicherungen.'}</small></div>
      </div>
      <div data-maintenance-command hidden>{command('generator', 'maintenance', 'Verified command' if en else 'Befehl mit Prüfsumme', '', en)}</div>
    </section>
  </div>
  <p class="script-generator-docs"><a href="{'docs/#dry-run' if en else 'docs/#trockenlauf'}">{'Variables and dry run in the docs' if en else 'Variablen und Trockenlauf in der Doku'}</a></p>
</div>
</main>"""



def doku(en):
    sprache = "en" if en else "de"
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-guide">
{rd(f"tools/scripts_doku.{sprache}.inc").rstrip()}
</div>
</main>"""


def sitemap_eintrag(sm, url):
    loc = f"<loc>{url}</loc>"
    if loc in sm:
        return sm
    return sm.replace("</urlset>", f"  <url>\n    {loc}\n    <lastmod>{date.today().isoformat()}</lastmod>\n  </url>\n</urlset>")


def main(refresh=False, app_data_file=None):
    if refresh:
        logos_ok = logos_holen(R)
        apps_ok = app_daten_holen(R)
    else:
        logos_ok = apps_ok = True
    katalog = json.loads(rd("scripts/katalog.json"))
    skripte = katalog["skripte"] if isinstance(katalog, dict) else katalog
    eintraege = [vervollstaendigen(e) for e in skripte if e.get("getestet") or e.get("veroeffentlicht") is True]
    validiere(eintraege)
    beliebt = katalog.get("beliebte_einstiege", []) if isinstance(katalog, dict) else []
    cache = app_data_file or R / "scripts/app-daten.json"
    app_daten = read_json(cache, {"apps": {}})["apps"]
    kategorien = {kat: [e for e in eintraege if e["kategorie"] == kat] for kat in KATEGORIEN}
    sm = rd("sitemap.xml")
    for en in (False, True):
        pre = "en/" if en else ""
        alt_pre = "" if en else "en/"
        url = BASE + pre + "scripts/"
        alt = BASE + alt_pre + "scripts/"
        title = "Nodvard Scripts: install Deck, Dock and apps" if en else "Nodvard Scripts: Deck, Dock und Apps installieren"
        desc = ("Install scripts for Nodvard Deck, Dock and homelab apps with a command to copy, requirements, ports and the date of the last real test."
                if en else "Installationsskripte für Nodvard Deck, Dock und Homelab-Apps mit Befehl zum Kopieren, Anforderungen, Ports und Datum des letzten Echttests.")
        crumbs = [("Nodvard Deck", BASE + pre), ("Nodvard Scripts", url)]
        seite_rahmen(pre + "scripts/index.html", url, alt, title, desc, crumbs,
                     uebersicht(eintraege, en), en, abschnitt="")
        seiten_index(eintraege, en, pre, beliebt)
        wr(pre + "scripts/neu.xml", rss(eintraege, en, BASE, display_name))
        for kat, entries in kategorien.items():
            ziel = f"kategorie/{kat}.html"
            if not entries:
                datei = R / pre / "scripts" / ziel
                if datei.is_file():
                    datei.unlink()
                    sm = re.sub(r"\s*<url>\s*<loc>" + re.escape(url + ziel) + r"</loc>.*?</url>", "", sm, flags=re.S)
                continue
            name = KATEGORIEN[kat][en]
            seite_rahmen(pre + "scripts/" + ziel, url + ziel, alt + ziel, f"{name} | Nodvard Scripts",
                         KATEGORIE_INTRO[kat][en], crumbs + [(name, url + ziel)],
                         uebersicht(eintraege, en, kat), en, abschnitt="kategorien.html")
            sm = sitemap_eintrag(sm, url + ziel)
        for ziel, datei, inhalt, titel, beschreibung in (
            ("kategorien.html", "kategorien.html", kategorien_seite(eintraege, en),
             ("Skriptkategorien", "Script categories"),
             ("Alle Kategorien mit ihren Skripten.", "All categories and their scripts.")),
            ("generator.html", "generator.html", generator(eintraege, en),
             ("Befehlsgenerator", "Command generator"),
             ("Bereite die Installationsbefehle für dein Homelab vor.",
              "Prepare installation commands for your homelab.")),
            ("docs/", "docs/index.html", doku(en),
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
        ids = {e["id"] for e in eintraege}
        for datei in sorted((R / pre / "scripts").glob("*.html")):
            if datei.name != "index.html" and datei.name not in ABSCHNITTE and datei.stem not in ids:
                datei.unlink()
                sm = re.sub(r"\s*<url>\s*<loc>" + re.escape(url + datei.name) + r"</loc>.*?</url>", "", sm, flags=re.S)
        for e in eintraege:
            name = display_name(e, en)
            dtitle = f"{name} | Nodvard Scripts"
            if len(dtitle) > 60:
                dtitle = name
            ddesc = (e["beschreibung_" + ("en" if en else "de")] + (" Command, requirements, ports and checksum." if en else " Befehl, Anforderungen, Ports und Prüfsumme."))[:155]
            durl = f"{url}{e['id']}.html"
            dalt = f"{alt}{e['id']}.html"
            kat = e["kategorie"]
            related = sorted((other for other in kategorien[kat] if other is not e),
                             key=lambda other: display_name(other, en).casefold())[:4]
            seite_rahmen(f"{pre}scripts/{e['id']}.html", durl, dalt, dtitle, ddesc,
                         crumbs + [(KATEGORIEN[kat][en], f"{url}kategorie/{kat}.html"), (name, durl)],
                         detail(e, en, related, app_daten), en, abschnitt="")
            sm = sitemap_eintrag(sm, durl)
        sm = sitemap_eintrag(sm, url)
    wr("sitemap.xml", sm)
    anzahl = len(eintraege)
    print(f"{anzahl} {'Skript' if anzahl == 1 else 'Skripte'}, Seiten erzeugt")
    return logos_ok and apps_ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=pathlib.Path, default=R)
    parser.add_argument("--aktualisieren", action="store_true", help="App-Daten und Logos aus dem Netz aktualisieren")
    parser.add_argument("--app-daten", type=pathlib.Path, help="Alternativer lokaler App-Datenstand für Tests")
    args = parser.parse_args()
    R = args.root.resolve()
    raise SystemExit(0 if main(args.aktualisieren, args.app_daten) else 1)
