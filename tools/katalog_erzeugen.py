"""Erzeugt Katalog, Detailseiten, Generator, Doku und Sitemap auf Deutsch und Englisch.
Aufruf im Repository-Ordner: python tools/katalog_erzeugen.py
Es erscheinen getestete und ausdrücklich veröffentlichte Einträge."""
import html
import json
import pathlib
import posixpath
import re
import shlex
import sys
import unicodedata
from datetime import date
from scripts_einreichen import einreichen

R = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
BASE = "https://nodvard.com/"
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
ABSCHNITTE = {"": ("Katalog", "Catalog"), "generator.html": ("Generator", "Generator"),
              "docs/": ("Doku", "Docs"), "einreichen.html": ("Mitmachen", "Contribute")}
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


def abzeichen(e, en):
    typ = TYPEN[e["typ"]][en]
    herkunft = HERKUNFT[e["herkunft"]][en]
    return (f'<span class="script-badge">{typ}</span> '
            f'<span class="script-badge script-badge-{e["herkunft"]}">{herkunft}</span>')


def bereichsnav(en, abschnitt, pfad="./"):
    if abschnitt == "docs/":
        pfad = "../"
    links = []
    for ziel, labels in ABSCHNITTE.items():
        aktuell = ' aria-current="page"' if ziel == abschnitt else ""
        links.append(f'<li><a href="{pfad}{ziel}"{aktuell}>{labels[en]}</a></li>')
    return f'<nav class="script-nav" aria-label="Nodvard Scripts"><ul>{"".join(links)}</ul></nav>'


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
        e["stand"] = f"https://github.com/Nodvard/Nodvard.com/commit/{e['commit']}"
        e["ansehen"] = f"https://raw.githubusercontent.com/Nodvard/Nodvard.com/{e['commit']}{sk}"
        e["befehl"] = [f"curl -fsSL -o {sid}.sh {e['ansehen']}", f"less {sid}.sh", f"bash {sid}.sh"]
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


def seite_rahmen(dst, url, alt_url, title, desc, crumbs, main, en, skript=None, abschnitt=None):
    src = "en/monitor-proxmox-backups.html" if en else "proxmox-backups-ueberwachen.html"
    s = rd(src)
    s = re.sub(r"<title>[^<]*</title>", f"<title>{esc(title)}</title>", s, count=1)
    s = re.sub(r'(<meta (?:name|property)="(?:description|og:description|twitter:description)" content=")[^"]*"', lambda m: m.group(1) + esc(desc) + '"', s)
    s = re.sub(r'(<meta (?:property|name)="(?:og:title|twitter:title)" content=")[^"]*"', lambda m: m.group(1) + esc(title) + '"', s)
    s = re.sub(r'(<meta property="og:image:alt" content=")[^"]*"', lambda m: m.group(1) + ("Preview image: " if en else "Vorschaubild: ") + esc(title) + '"', s)
    s = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{url}">', s)
    s = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{url}">', s)
    de_url, en_url = (alt_url, url) if en else (url, alt_url)
    alternate = "\n".join(f'<link rel="alternate" hreflang="{lang}" href="{page}">'
                          for lang, page in (("de", de_url), ("en", en_url), ("x-default", de_url)))
    s = re.sub(r'(?:<link rel="alternate" hreflang="[^"]*" href="[^"]*">\n)+', alternate + "\n", s, count=1)
    items = [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}
    s = re.sub(r'<script type="application/ld\+json">.*?</script>', '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False, separators=(",", ":")) + "</script>", s, count=1, flags=re.S)
    s = re.sub(r'assets/site\.css(?:\?[^"]*)?"', 'assets/site.css?v=ux3"', s, count=1)
    if skript:
        s = re.sub(r'(<script src="([^"]*)assets/copy\.js" defer></script>)',
                   lambda m: m[1] + f'\n<script src="{m[2]}assets/{skript}?v=ux3" defer></script>', s, count=1)
    if abschnitt == "docs/":
        s = re.sub(r'\n<script src="[^"]*assets/copy\.js" defer></script>', "", s)
    if abschnitt == "einreichen.html":
        s = s.replace("</head>", '<link rel="stylesheet" href="/assets/einreichen.css?v=ux3">\n</head>', 1)

    tiefe = dst.count("/") - en
    def up(mo):
        v = mo.group(2)
        if re.match(r"(https?:|//|#|mailto:|tel:|data:|/)", v):
            return mo.group(0)
        return f'{mo.group(1)}="{"../" * tiefe}{v}"'
    s = re.sub(r'(href|src)="([^"]*)"', up, s)
    if skript and (skript == "einreichen.js" or abschnitt in ("", "generator.html") or "/kategorie/" in dst):
        indexpfad = "../" if "/kategorie/" in dst else ""
        s = re.sub(r'(\n<script src="[^"]*assets/(?:scripts|einreichen)\.js\?v=ux3" defer></script>)',
                   lambda m: f'\n<script src="{indexpfad}index-data.js?v=ux3" defer></script>' + m[1], s, count=1)
    if skript == "einreichen.js":
        s = re.sub(r'(<script src=")([^"]*)einreichen\.js\?v=ux3" defer></script>',
                   lambda m: f'<script src="{m[2]}scripts.js?v=ux3" defer></script>\n' + m[0], s, count=1)
    alt_pfad = posixpath.relpath(alt_url.removeprefix(BASE), posixpath.dirname(dst))
    if alt_url.endswith("/"):
        alt_pfad += "/"
    s = re.sub(r'(<a class="lang" href=")[^"]*"', lambda m: m[1] + alt_pfad + '"', s)
    s = s.replace('<details class="nav-scripts">', '<details class="nav-scripts nav-scripts-active">', 1)
    if abschnitt is not None and '<details class="nav-scripts' in s:
        katalogpfad = "../" * tiefe + "scripts/"
        ziel = f'href="{katalogpfad}{abschnitt}"'
        start = s.index('<details class="nav-scripts')
        end = s.index("</details>", start)
        s = s[:start] + s[start:end].replace(ziel, ziel + ' aria-current="page"', 1) + s[end:]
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
    commands["verify"] = f"printf '%s\\n' '{checksum}  {filename}' | sha256sum --check --strict"
    v = e.get("vorgaben") or {}
    defaults = {}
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
                target=target(e, en), ports=ports, resource=resource, updated=e["geaendert"],
                ram=f'{v["memory"]} MiB' if v.get("memory") else "",
                disk=f'{v["disk"]} GiB' if v.get("disk") else "",
                tested=test, testDate=datum(test, en) if test else "",
                testStatus=datum(test, en) if test else ("Untested" if en else "Ungetestet"),
                search=suchindex(search), nameSearch=suchindex(name), aliasSearch=alias_search,
                portNumbers=port_numbers,
                configurable=bool(e.get("ct")), defaults=defaults,
                fields=[lokales_feld(field, en)
                        for field in e.get("generator_felder", [])],
                source=e["ansehen"],
                commands=commands)


def seiten_index(eintraege, en, pre):
    kategorien = {key: labels[en] for key, labels in KATEGORIEN.items()
                  if any(e["kategorie"] == key for e in eintraege)}
    daten = dict(categories=kategorien, entries=[index_eintrag(e, en) for e in eintraege],
                 pageSize=PAGE_SIZE)
    wr(pre + "scripts/index-data.js",
       "// Erzeugt aus scripts/katalog.json von tools/katalog_erzeugen.py.\n"
       "const nodvardScripts = " + json.dumps(daten, ensure_ascii=False, separators=(",", ":")) + ";\n")


def symbol(kat=None):
    href = f'/assets/script-icons.svg#{kat}' if kat else ""
    return f'<svg class="script-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="{href}"></use></svg>'


def karte(e, en, prefix="", heading="h3"):
    """Die gleiche Struktur dient als Vorlage für dynamische Treffer."""
    e = index_eintrag(e, en) if e else None
    sid, kat = (e["id"], e["category"]) if e else ("", None)
    name = e["name"] if e else ""
    def fact(key, label):
        value = (e[key] or "—") if e else ""
        return f'<div><dt>{label}</dt><dd data-card="{key}">{esc(value)}</dd></div>'
    cta = "Open guide" if en else "Anleitung öffnen"
    cta_name = f' aria-label="{cta} – {esc(name)}"' if e else ""
    return f"""<li class="script-card">
      <div class="script-card-title">
        {symbol(kat)}
        <div><p class="script-kat" data-card="category">{esc(KATEGORIEN[kat][en]) if kat else ''}</p>
        <{heading} data-card="name">{esc(name)}</{heading}></div>
        <span class="script-badge" data-card="type">{esc(e['type']) if e else ''}</span>
      </div>
      <p class="script-description" data-card="description">{esc(e['description']) if e else ''}</p>
      <dl class="script-facts">
        {fact("target", "Target" if en else "Zielsystem")}
        {fact("ports", "Ports")}
        {fact("resource", "Resources" if en else "Ressourcen")}
        {fact("testDate", "Last real test" if en else "Letzter Echttest")}
      </dl>
      <a class="script-card-link" href="{prefix + sid + '.html' if e else ''}"{cta_name}>{cta}<span aria-hidden="true"> →</span></a>
    </li>"""


def highlights(entries, heading, en, dated=False):
    if not entries:
        return ""
    links = []
    for e in entries:
        extra = zeit(e["geaendert"], en) if dated else esc(install_type(e, en))
        links.append(f'<li><a href="{esc(e["id"])}.html">{symbol(e["kategorie"])}'
                     f'<span><strong>{esc(display_name(e, en))}</strong><small>{extra}</small></span></a></li>')
    return f'<section class="script-highlight"><h2>{heading}</h2><ul>{"".join(links)}</ul></section>'


def uebersicht(eintraege, en, beliebt, kategorie=""):
    prefix = "../" if kategorie else ""
    name = KATEGORIEN[kategorie][en] if kategorie else "Nodvard Scripts"
    geordnet = sorted(eintraege, key=lambda e: (suchindex(display_name(e, en)), e["id"]))
    sichtbar = [e for e in geordnet if not kategorie or e["kategorie"] == kategorie]
    neu = sorted(geordnet, key=lambda e: e["geaendert"], reverse=True)[:4]
    ids = {e["id"]: e for e in eintraege}
    starter = [ids[sid] for sid in beliebt if sid in ids]
    def filteroption(feld, key, label):
        return (f'<label class="script-check"><input type="checkbox" name="{feld}" value="{key}">'
                f'<span>{esc(label)} <small data-facet-count></small></span></label>')

    typen = "".join(filteroption("typ", key, install_type({"typ": key}, en))
                    for key in TYPEN if any(e["typ"] == key for e in eintraege))
    cats = []
    options = []
    for key, labels in KATEGORIEN.items():
        count = sum(e["kategorie"] == key for e in eintraege)
        if count:
            cats.append(f'<li><a href="{prefix}kategorie/{key}.html">{symbol(key)} {labels[en]} <span>{count}</span></a></li>')
            options.append(filteroption("kategorie", key, labels[en]))
    fallback = sichtbar if kategorie else sichtbar[:PAGE_SIZE]
    cards = "\n".join(karte(e, en, prefix) for e in fallback)
    intro = ("Proxmox installers and Docker Compose setups with commands, requirements and test details."
             if en else "Proxmox-Installer und Docker-Compose-Vorlagen mit Befehlen, Anforderungen und Testdaten.")
    crumbs = ""
    if kategorie:
        intro = KATEGORIE_INTRO[kategorie][en]
        crumbs = brotkrumen(en, [("Nodvard Scripts", "../"), (name, "")])
    spalten = ["App", "Installation" if en else "Installationsart", "RAM", "Disk" if en else "Platte",
               "Last real test" if en else "Letzter Echttest"]
    th = "".join(f'<th scope="col">{label}</th>' for label in spalten)
    td = "".join(f'<td role="cell" data-cell="{key}"><span class="script-cell-label" aria-hidden="true">{label}</span><span data-value></span></td>'
                 for key, label in zip(("type", "ram", "disk", "testStatus"), spalten[1:]))
    anzahl = len(sichtbar)
    skript_label = ("Skript", "script")[en] if anzahl == 1 else ("Skripte", "scripts")[en]
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-catalog" data-base="{prefix}" data-category="{kategorie}">
  {bereichsnav(en, None if kategorie else "", prefix or "./")}
  {crumbs}
  <header class="page-head">
    <div class="script-category-title">{symbol(kategorie) if kategorie else ''}<h1>{esc(name)}</h1></div>
    <p class="lead">{intro}</p>
  </header>
  <section class="script-library" aria-labelledby="catalog-heading">
    <div class="script-library-heading">
      <h2 id="catalog-heading">{'Browse scripts' if en else 'Skripte entdecken'}</h2>
      <a class="btn" href="{prefix}generator.html">{'Open command generator' if en else 'Befehlsgenerator öffnen'}</a>
    </div>
    <div class="script-tools" data-werkzeuge hidden>
      <div class="script-search">
        <label for="skripte-suche">{'Search scripts' if en else 'Skripte suchen'}</label>
        <input type="search" id="skripte-suche" placeholder="{'App, task or port, e.g. 8096' if en else 'App, Aufgabe oder Port, z. B. 8096'}" autocomplete="off">
      </div>
      <button type="button" class="btn script-filter-toggle" aria-controls="skripte-filter" aria-expanded="false" data-filter-toggle>Filter (0)</button>
      <div class="script-filters" id="skripte-filter" hidden>
        <fieldset><legend>{'Category' if en else 'Kategorie'}</legend>
          <div class="script-filter-options">{''.join(options)}</div>
        </fieldset>
        <fieldset><legend>{'Installation' if en else 'Installationsart'}</legend>
          <div class="script-filter-options">{typen}</div>
        </fieldset>
        <div class="script-sort"><label for="skripte-sortierung">{'Sort by' if en else 'Sortieren nach'}</label>
          <select id="skripte-sortierung">
            <option value="">{'Relevance or name (A to Z)' if en else 'Relevanz oder Name (A bis Z)'}</option>
            <option value="name">{'Name (A to Z)' if en else 'Name (A bis Z)'}</option>
            <option value="updated">{'Last updated' if en else 'Zuletzt geändert'}</option>
            <option value="tested">{'Last tested' if en else 'Zuletzt getestet'}</option>
          </select></div>
        <label class="script-check"><input type="checkbox" id="skripte-test"> {'Real-world tests only' if en else 'Nur echt getestet'}</label>
      </div>
      <div class="script-active" data-active hidden>
        <ul aria-label="{'Active filters' if en else 'Aktive Filter'}" data-chips
            data-remove="{'Remove filter' if en else 'Filter entfernen'}"></ul>
        <button type="button" class="btn" data-reset>{'Clear all' if en else 'Alle löschen'}</button>
      </div>
    </div>
    <details class="script-category-links">
      <summary>{'Browse category pages' if en else 'Kategorieseiten anzeigen'}</summary>
      <ul>{''.join(cats)}</ul>
    </details>
  </section>
  <div class="script-highlights"{' hidden' if kategorie else ''}>
    {highlights(starter, "Popular starting points" if en else "Beliebte Einstiege", en) if not kategorie else ""}
    {highlights(neu, "Recently added" if en else "Neu hinzugekommen", en, dated=True) if not kategorie else ""}
  </div>
  <section class="script-results" aria-labelledby="results-heading">
    <div class="script-results-heading">
      <h2 id="results-heading">{'Scripts' if en else 'Skripte'}</h2>
      <p id="skripte-zahl" data-one="{'1 match' if en else '1 Treffer'}"
         data-many="{{n}} {'matches' if en else 'Treffer'}"
         data-partial="{{n}} {'matches · {shown} shown' if en else 'Treffer · {shown} angezeigt'}" role="status">{anzahl} {skript_label}</p>
      <div class="script-view" role="group" aria-label="{'View' if en else 'Ansicht'}" hidden>
        <button type="button" data-view="cards" aria-pressed="true">{'Cards' if en else 'Karten'}</button>
        <button type="button" data-view="list" aria-pressed="false">{'Compact list' if en else 'Kompakte Liste'}</button>
      </div>
    </div>
    <ul class="script-grid" data-skripte aria-labelledby="results-heading">
{cards}
    </ul>
    <table class="script-table" role="table" aria-labelledby="results-heading" hidden>
      <thead><tr>{th}</tr></thead>
      <tbody data-list></tbody>
    </table>
    <template id="script-row-template"><tr role="row"><th scope="row" role="rowheader"><a></a></th>{td}</tr></template>
    <template id="script-card-template">{karte(None, en)}</template>
    <div class="script-empty" hidden>
      <p>{'No matches. Try a shorter search or remove a filter.' if en else 'Keine Treffer. Kürze den Suchbegriff oder entferne einen Filter.'}</p>
    </div>
    <button type="button" class="btn" data-more hidden>{'Load more' if en else 'Weitere laden'}</button>
    <noscript><p>{'Use the category pages above to browse every entry.' if en else 'Über die Kategorieseiten oben erreichst du alle Skripte.'}</p></noscript>
  </section>
  <div class="script-catalog-foot">
    <p>{'Read the downloaded file and compare its checksum before continuing. Each guide explains where to run the commands and what they change.' if en else 'Lies die heruntergeladene Datei und vergleiche ihre Prüfsumme. Jede Anleitung erklärt, wo du die Befehle ausführst und was sie ändern.'}</p>
    <p><a href="https://github.com/Nodvard/Nodvard.com/blob/main/scripts/LICENSE">{'LXC installer license (MIT)' if en else 'Lizenz der LXC-Installer (MIT)'}</a></p>
    <a href="{prefix}einreichen.html">{'Request or submit a script' if en else 'Skript wünschen oder einreichen'}</a>
  </div>
</div>
</main>"""


def brotkrumen(en, items):
    links = "".join(f'<li><a href="{esc(url)}">{esc(name)}</a></li>' for name, url in items[:-1])
    return (f'<nav class="script-crumbs" aria-label="{"Breadcrumb" if en else "Brotkrumen"}"><ol>'
            f'{links}<li aria-current="page">{esc(items[-1][0])}</li></ol></nav>')


def detail(e, en, related):
    sid = e["id"]
    name = display_name(e, en)
    L = "en" if en else "de"
    beschr = e["beschreibung_" + L]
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
    stand = e["stand"].rsplit("/", 1)[-1]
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
    rows.append(("Download commit" if en else "Download-Commit", f'<a href="{esc(e["stand"])}"><code>{stand[:12]}</code></a>'))
    rows.append(("Last updated" if en else "Zuletzt geändert", zeit(e["geaendert"], en)))
    facts = faktliste(rows)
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
        related_links = highlights(related, "Similar scripts" if en else "Ähnliche Skripte", en).replace("script-highlight", "script-highlight script-related")
    back = f'<p class="script-back"><a href="./" data-catalog-back>← {"Back to catalog" if en else "Zurück zum Katalog"}</a></p>'
    note = '    <p class="lang-note">The Deck and Dock app interfaces are currently in German.</p>\n' if en and not e.get("ct") else ""
    result = outcome(e, en)
    file_label = ("View script" if is_lxc else "View Compose file") if en else ("Skript ansehen" if is_lxc else "Compose-Datei ansehen")
    source = e.get("quelle")
    if sid == "deck-compose":
        source = "../get-started.html" if en else "../loslegen.html"
    if sid == "dock-compose":
        source = "../dock.html"
    hinweise = e.get("hinweise_" + L)
    if isinstance(hinweise, str):
        hinweise = [hinweise]
    hinweise_html = ""
    if hinweise:
        items = "".join(f"<li>{esc(hinweis)}</li>" for hinweis in hinweise)
        hinweise_html = f"<h2>{'Known notes' if en else 'Bekannte Hinweise'}</h2><ul>{items}</ul>"
    label = "Customize in the generator" if en else "Im Generator anpassen"
    if not e.get("ct"):
        label = "Open commands in the generator" if en else "Befehle im Generator öffnen"
    generator_link = f'<a class="btn btn-main" href="generator.html?skript={esc(sid)}">{label}</a>'
    source_link = f'<p><a href="{esc(source)}">{"Documentation" if en else "Dokumentation"}</a></p>' if source else ""
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-detail">
  {bereichsnav(en, None)}
  {crumbs}
  <header class="page-head">
    {back}
    <h1>{esc(name)}</h1>
    <div class="script-test-summary">{summary}</div>
    <p class="lead">{esc(beschr)}</p>
    <div class="script-detail-tools"><p class="script-badges">{symbol(kat)} {abzeichen(e, en)}</p>{generator_link}</div>
{note}  </header>
  <div class="prose docs">
    <h2>{'Before you start' if en else 'Vor dem Start'}</h2>
    <p><strong>{where}</strong> {changes}</p>
    <ul>{reqs}</ul>
    <div class="script-actions">
      {preparation}
      {command(sid, "download", "Download" if en else "Herunterladen", download, en)}
      <h3>{'Check the file' if en else 'Datei prüfen'}</h3>
      <p><a href="{esc(e['ansehen'])}">{file_label}</a></p>
      {review}
      {verify}
      {command(sid, "sha", "Expected SHA-256" if en else "Erwartete SHA-256-Prüfsumme", e["sha256"], en)}
      {dry}
      {command(sid, "start", "Start installation" if en else "Installation starten", start, en)}
    </div>
    <h2>{'At a glance' if en else 'Auf einen Blick'}</h2>
    {facts}
    {result}
    {source_link}
    {hinweise_html}
{ablauf}
    <p><a href="{'docs/#how-it-works' if en else 'docs/#ablauf'}">{'Read the LXC installer docs' if en else 'Doku zu den LXC-Installern lesen'}</a></p>
    {related_links}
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
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-guide script-generator">
  {bereichsnav(en, "generator.html")}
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
  </div>
  <p class="script-generator-docs"><a href="{'docs/#dry-run' if en else 'docs/#trockenlauf'}">{'Variables and dry run in the docs' if en else 'Variablen und Trockenlauf in der Doku'}</a></p>
</div>
</main>"""



def doku(en):
    sprache = "en" if en else "de"
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-guide">
  {bereichsnav(en, "docs/")}
{rd(f"tools/scripts_doku.{sprache}.inc").rstrip()}
</div>
</main>"""


def sitemap_eintrag(sm, url):
    loc = f"<loc>{url}</loc>"
    if loc in sm:
        return sm
    return sm.replace("</urlset>", f"  <url>\n    {loc}\n    <lastmod>{date.today().isoformat()}</lastmod>\n  </url>\n</urlset>")


def main():
    katalog = json.loads(rd("scripts/katalog.json"))
    skripte = katalog["skripte"] if isinstance(katalog, dict) else katalog
    eintraege = [vervollstaendigen(e) for e in skripte if e.get("getestet") or e.get("veroeffentlicht") is True]
    beliebt = katalog.get("beliebte_einstiege", []) if isinstance(katalog, dict) else []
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
                     uebersicht(eintraege, en, beliebt), en, skript="scripts.js", abschnitt="")
        seiten_index(eintraege, en, pre)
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
                         uebersicht(eintraege, en, beliebt, kat), en, skript="scripts.js")
            sm = sitemap_eintrag(sm, url + ziel)
        for ziel, datei, inhalt, js, titel, beschreibung in (
            ("generator.html", "generator.html", generator(eintraege, en), "scripts.js",
             ("Befehlsgenerator", "Command generator"),
             ("Bereite die Installationsbefehle für dein Homelab vor.",
              "Prepare installation commands for your homelab.")),
            ("docs/", "docs/index.html", doku(en), None,
             ("Doku zu Nodvard Scripts", "Nodvard Scripts documentation"),
             ("Voraussetzungen, Variablen, Trockenlauf, Updates und Fehlersuche für die LXC-Installer.",
              "Requirements, variables, dry runs, updates and troubleshooting for the LXC installers.")),
            ("einreichen.html", "einreichen.html", einreichen(en, KATEGORIEN, bereichsnav), "einreichen.js",
             ("Skript wünschen oder einreichen", "Request or submit a script"),
             ("Schlage eine App vor oder reiche ein getestetes LXC-Skript über Discord oder GitHub ein.",
              "Suggest an app or submit a tested LXC script through Discord or GitHub.")),
        ):
            seite_rahmen(pre + "scripts/" + datei, url + ziel, alt + ziel, f"{titel[en]} | Nodvard Scripts",
                         beschreibung[en], crumbs + [(ABSCHNITTE[ziel][en], url + ziel)], inhalt, en, skript=js, abschnitt=ziel)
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
                         detail(e, en, related), en, skript="scripts.js")
            sm = sitemap_eintrag(sm, durl)
        sm = sitemap_eintrag(sm, url)
    wr("sitemap.xml", sm)
    anzahl = len(eintraege)
    print(f"{anzahl} {'Skript' if anzahl == 1 else 'Skripte'}, Seiten erzeugt")


if __name__ == "__main__":
    main()
