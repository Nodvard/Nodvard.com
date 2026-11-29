"""Erzeugt Katalog, Detailseiten, Generator, Doku und Sitemap auf Deutsch und Englisch.
Aufruf im Repository-Ordner: python tools/katalog_erzeugen.py
Es erscheinen nur Einträge mit gesetztem Feld "getestet"."""
import html
import json
import pathlib
import posixpath
import re
import sys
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
IPV4 = rf"{IPV4_OCTET}(?:\.{IPV4_OCTET}){{3}}"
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


def bereichsnav(en, abschnitt):
    pfad = "../" if abschnitt == "docs/" else "./"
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
    e.setdefault("geaendert", e["getestet"])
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
    s = re.sub(r'<link rel="alternate" hreflang="de" href="[^"]*">', f'<link rel="alternate" hreflang="de" href="{de_url}">', s)
    s = re.sub(r'<link rel="alternate" hreflang="en" href="[^"]*">', f'<link rel="alternate" hreflang="en" href="{en_url}">', s)
    s = re.sub(r'<link rel="alternate" hreflang="x-default" href="[^"]*">', f'<link rel="alternate" hreflang="x-default" href="{de_url}">', s)
    items = [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}
    s = re.sub(r'<script type="application/ld\+json">.*?</script>', '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False, separators=(",", ":")) + "</script>", s, count=1, flags=re.S)
    if skript:
        s = re.sub(r'(<script src="([^"]*)assets/copy\.js" defer></script>)',
                   lambda m: m[1] + f'\n<script src="{m[2]}assets/{skript}?v=2" defer></script>', s, count=1)
        s = re.sub(r'assets/site\.css(?:\?[^"]*)?"', 'assets/site.css?v=0150e"', s, count=1)
    if abschnitt == "docs/":
        s = re.sub(r'\n<script src="[^"]*assets/copy\.js" defer></script>', "", s)
    if abschnitt == "einreichen.html":
        s = s.replace("</head>", f'<link rel="stylesheet" href="{"../" * dst.count("/")}assets/einreichen.css">\n</head>', 1)

    tiefe = dst.count("/") - en
    def up(mo):
        v = mo.group(2)
        if re.match(r"(https?:|//|#|mailto:|tel:|data:|/)", v):
            return mo.group(0)
        return f'{mo.group(1)}="{"../" * tiefe}{v}"'
    s = re.sub(r'(href|src)="([^"]*)"', up, s)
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
    return "Docker host" if en else "Docker-Host"


def display_name(e, en):
    return e.get("name_en", e["name"]) if en else e["name"]


def product(e):
    return {"deck-lxc": "Nodvard Deck", "deck-compose": "Nodvard Deck",
            "dock-compose": "Nodvard Dock"}.get(e["id"], e["name"])


def images(e):
    hauptimage = [e] if e.get("image") else []
    return hauptimage + e.get("nebenimages", [])


def faktliste(rows):
    return '<dl class="script-facts">' + "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in rows) + "</dl>"


def karte(e, en):
    sid = e["id"]
    name = display_name(e, en)
    beschr = e["beschreibung_en" if en else "beschreibung_de"]
    kat = KATEGORIEN[e["kategorie"]][1 if en else 0]
    ports = ports_text(e)
    medium = install_type(e, en)
    system = target(e, en)
    vt = vorgaben_text(e, en)
    suche = " ".join([name, beschr, kat, medium, system, product(e), ports,
                      *(info["image"] for info in images(e))]).lower()
    rows = [("Product" if en else "Produkt", esc(product(e))),
            ("Installation" if en else "Installationsart", esc(medium)),
            ("Target system" if en else "Zielsystem", esc(system)),
            ("Ports", esc(ports))]
    if vt:
        rows.append(("Resource defaults" if en else "Vorgaben für Ressourcen", esc(vt)))
    rows.append(("Last real test" if en else "Letzter Echttest",
                 f'<time datetime="{e["getestet"]}">{datum(e["getestet"], en)}</time>'))
    rows.append(("Last updated" if en else "Zuletzt geändert", zeit(e["geaendert"], en)))
    facts = faktliste(rows)
    return f"""    <li class="script-card" data-kat="{esc(e['kategorie'])}" data-typ="{e['typ']}" data-suche="{esc(suche)}" data-name="{esc(name)}" data-geaendert="{esc(e['geaendert'])}" data-getestet="{esc(e['getestet'])}">
      <p class="script-kat">{esc(kat)}</p>
      <h2><a href="{sid}.html">{esc(name)}</a></h2>
      <p class="script-badges">{abzeichen(e, en)}</p>
      <p>{esc(beschr)}</p>
      {facts}
      <p class="script-links"><a href="{sid}.html" aria-label="{'Open guide' if en else 'Anleitung öffnen'} – {esc(name)}">{'Open guide' if en else 'Anleitung öffnen'}</a></p>
    </li>"""


def uebersicht(eintraege, en):
    kats = {e["kategorie"] for e in eintraege}
    chips = [f'<button type="button" data-filter="alle" aria-pressed="true">{"All" if en else "Alle"}</button>']
    chips.extend(f'<button type="button" data-filter="{k}" aria-pressed="false">{labels[en]}</button>'
                 for k, labels in KATEGORIEN.items() if k in kats)
    typen = "".join(f'<option value="{key}">{labels[en]}</option>' for key, labels in TYPEN.items())
    cards = "\n".join(karte(e, en) for e in sorted(eintraege, key=lambda e: display_name(e, en).casefold()))
    intro = ("Choose an installer for Proxmox or a Docker Compose setup for Deck or Dock. Each entry shows the command, requirements and date of its real-world test."
             if en else "Finde einen Installer für Proxmox oder eine Docker-Compose-Vorlage für Deck oder Dock. Zu jedem Eintrag findest du den Befehl, die Anforderungen und das Datum des Echttests.")
    info = ("""The installers in <code>scripts/ct/</code> are under the <a href="https://github.com/Nodvard/Nodvard.com/blob/main/scripts/LICENSE">MIT license</a>. Deck and Dock use PolyForm Noncommercial 1.0.0 and their source code is available."""
            if en else """Die Installer unter <code>scripts/ct/</code> stehen unter der <a href="https://github.com/Nodvard/Nodvard.com/blob/main/scripts/LICENSE">MIT-Lizenz</a>. Deck und Dock stehen unter PolyForm Noncommercial 1.0.0, ihr Quelltext ist einsehbar.""")
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-catalog">
  {bereichsnav(en, "")}
  <header class="page-head">
    <h1>Nodvard Scripts</h1>
    <p class="lead">{intro}</p>
  </header>
  <div class="script-tools" data-werkzeuge hidden>
    <div class="script-search">
      <label for="skripte-suche">{'Search scripts' if en else 'Skripte suchen'}</label>
      <input type="search" id="skripte-suche" placeholder="{'Name, port or image' if en else 'Name, Port oder Image'}" autocomplete="off">
    </div>
    <div class="script-filters">
      <div>
        <label for="skripte-typ">{'Type' if en else 'Typ'}</label>
        <select id="skripte-typ"><option value="alle">{'All types' if en else 'Alle Typen'}</option>{typen}</select>
      </div>
      <div>
        <label for="skripte-sortierung">{'Sort by' if en else 'Sortieren nach'}</label>
        <select id="skripte-sortierung">
          <option value="name">{'Name (A to Z)' if en else 'Name (A bis Z)'}</option>
          <option value="geaendert">{'Last updated' if en else 'Zuletzt geändert'}</option>
          <option value="getestet">{'Last tested' if en else 'Zuletzt getestet'}</option>
        </select>
      </div>
    </div>
    <fieldset class="script-categories">
      <legend>{'Categories' if en else 'Kategorien'}</legend>
      <div class="script-chips">{''.join(chips)}</div>
    </fieldset>
    <p id="skripte-zahl" data-text="{{n}} {'scripts' if en else 'Skripte'}" data-singular="{{n}} {'script' if en else 'Skript'}" role="status"></p>
  </div>
  <ul class="script-grid" data-skripte>
{cards}
  </ul>
  <p id="skripte-leer" hidden>{'No matches.' if en else 'Keine Treffer.'} <button type="button" data-reset>{'Reset filters' if en else 'Filter zurücksetzen'}</button></p>
  <div class="script-catalog-foot">
    <p>{'Read the downloaded file and compare its checksum before continuing. Each guide explains where to run the commands and what they change.' if en else 'Lies die heruntergeladene Datei und vergleiche ihre Prüfsumme. Jede Anleitung erklärt, wo du die Befehle ausführst und was sie ändern.'}</p>
    <p>{info}</p>
    <p>{'More installers are listed after a real-world test.' if en else 'Weitere Installer kommen nach ihrem Echttest hinzu.'}</p>
    <a href="einreichen.html">{'Request or submit a script' if en else 'Skript wünschen oder einreichen'}</a>
  </div>
</div>
</main>"""


def detail(e, en):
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
    if vt:
        rows.append(("Defaults" if en else "Vorgaben", esc(vt)))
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
        rows.append(("Images" if len(image_refs) > 1 else "Image", "<br>".join(image_refs)))
    rows.append(("Download commit" if en else "Download-Commit", f'<a href="{esc(e["stand"])}"><code>{stand[:12]}</code></a>'))
    rows.append(("Last real test" if en else "Letzter Echttest", f'<time datetime="{e["getestet"]}">{datum(e["getestet"], en)}</time>'))
    for key, labels in (("test_version", ("Getestete Produktversion", "Tested product version")),
                        ("test_proxmox", ("Getestetes Proxmox VE", "Tested Proxmox VE")),
                        ("test_arch", ("Getestete Architektur", "Tested architecture"))):
        if e.get(key):
            rows.append((labels[en], esc(e[key])))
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
    back = f'<p><a href="./">{"All scripts" if en else "Alle Skripte"}</a></p>'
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
    generator_link = ""
    if e.get("ct"):
        label = "Customize the command" if en else "Befehl anpassen"
        generator_link = f'<p><a href="generator.html?skript={esc(sid)}">{label}</a></p>'
    source_link = f'<p><a href="{esc(source)}">{"Documentation" if en else "Dokumentation"}</a></p>' if source else ""
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-detail">
  {bereichsnav(en, None)}
  <header class="page-head">
    {back}
    <h1>{esc(name)}</h1>
    <p class="lead">{esc(beschr)}</p>
    <p class="script-badges">{abzeichen(e, en)}</p>
{note}  </header>
  <div class="prose docs">
    <h2>{'Before you start' if en else 'Vor dem Start'}</h2>
    <p><strong>{where}</strong> {changes}</p>
    <ul>{reqs}</ul>
    {generator_link}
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
    {source_link}
    {hinweise_html}
{ablauf}    {result}
    <p><a href="{'docs/#how-it-works' if en else 'docs/#ablauf'}">{'Read the LXC installer docs' if en else 'Doku zu den LXC-Installern lesen'}</a></p>
    {back}
  </div>
</div>
</main>"""


def command(sid, key, heading, value, en):
    cid = f"cmd-{sid}-{key}"
    copy, done = ("Copy", "Copied") if en else ("Kopieren", "Kopiert")
    return f"""<div class="cmd">
      <div class="cmd-head"><span>{heading}</span><span class="sr" role="status"></span><button type="button" aria-label="{copy} – {heading}" data-done="{done}" hidden data-copy="{cid}">{copy}</button></div>
      <pre><code id="{cid}">{esc(value)}</code></pre>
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
        result = ("Use the address and first step printed by the installer. For more details, follow the application documentation linked above."
                  if en else "Nutze die Adresse und den ersten Schritt, die der Installer ausgibt. Weitere Schritte stehen in der oben verlinkten App-Dokumentation.")
    return f"{heading}<p>{result}</p>"


def eingabefelder(felder, en, pflicht=False):
    required = " required" if pflicht else ""
    return "\n".join(f"""      <div>
        <label for="{name}">{labels[en]}</label>
        <input id="{name}" name="{name}" inputmode="{tastatur}" pattern="{esc(muster)}" aria-describedby="{name}-help"{required}>
        <small id="{name}-help">{hilfe[en]}</small>
      </div>""" for name, muster, tastatur, labels, hilfe in felder)


def generator(eintraege, en):
    optionen = []
    for e in sorted(eintraege, key=lambda e: e["name"].casefold()):
        if not e.get("ct"):
            continue
        quelle = esc(e["ansehen"])
        v = e["vorgaben"]
        optionen.append(f'<option value="{esc(e["id"])}" data-url="{quelle}" data-cores="{v["cores"]}" '
                        f'data-memory="{v["memory"]}" data-disk="{v["disk"]}">{esc(e["name"])}</option>')
    intro = ("Set the values for an LXC installer. Then copy the command into the Proxmox node's shell."
             if en else "Setze die Werte für einen LXC-Installer. Kopiere danach den Befehl in die Shell des Proxmox-Knotens.")
    pruefung = ("The installer checks on the node whether the CT ID is available and the storage supports the required content."
                if en else "Der Installer prüft am Knoten, ob die CT-ID frei ist und die gewählten Speicher die nötigen Inhalte unterstützen.")
    dhcp = ("Leave all three fields empty to use IPv4 DHCP."
            if en else "Lass alle drei Felder leer, um IPv4-DHCP zu verwenden.")
    ip_fehlt = ("Enter a static IPv4 address to use a gateway or name server."
                if en else "Gib eine feste IPv4-Adresse an, um Gateway oder Nameserver zu setzen.")
    gateway_falsch = ("Enter a different IPv4 address in the same subnet."
                      if en else "Gib eine andere IPv4-Adresse im selben Subnetz ein.")
    host_falsch = ("Enter a host address. The network and broadcast addresses are reserved for prefixes below /31."
                   if en else "Gib eine Hostadresse ein. Bei Präfixen unter /31 sind Netz- und Broadcastadresse reserviert.")
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-guide">
  {bereichsnav(en, "generator.html")}
  <header class="page-head">
    <h1>{'LXC command generator' if en else 'LXC-Befehlsgenerator'}</h1>
    <p class="lead">{intro}</p>
  </header>
  <noscript><p>{'The generator requires JavaScript. See the catalog for standard commands and the docs for configuration variables.'
                  if en else 'Der Generator braucht JavaScript. Standardbefehle findest du im Katalog und die Variablen in der Doku.'}</p></noscript>
  <form class="script-form" data-generator hidden autocomplete="off">
    <div>
      <label for="generator-skript">{'Script' if en else 'Skript'}</label>
      <select id="generator-skript" name="skript" required>{''.join(optionen)}</select>
      <small><a data-generator-detail href="./">{'Script details and checksum' if en else 'Skriptdetails und Prüfsumme'}</a></small>
    </div>
    <fieldset aria-describedby="generator-checks">
      <legend>{'Container settings' if en else 'Container-Einstellungen'}</legend>
{eingabefelder(FELDER, en, pflicht=True)}
    </fieldset>
    <fieldset aria-describedby="generator-dhcp" data-network data-ip-missing="{esc(ip_fehlt)}"
      data-gateway-subnet="{esc(gateway_falsch)}" data-host-address="{esc(host_falsch)}">
      <legend>{'IPv4 network' if en else 'IPv4-Netzwerk'}</legend>
      <p class="note-small" id="generator-dhcp">{dhcp}</p>
{eingabefelder(NETZWERKFELDER, en)}
    </fieldset>
    <p class="note-small" id="generator-checks">{pruefung}</p>
    <button type="submit" class="btn btn-main">{'Generate command' if en else 'Befehl erzeugen'}</button>
  </form>
  <div class="script-output" data-generator-output hidden>
    <h2 tabindex="-1">{'Installation command' if en else 'Installationsbefehl'}</h2>
    <div class="cmd">
      <div class="cmd-head"><span>Proxmox VE</span><span class="sr" role="status"></span><button type="button" data-copy="generator-command" data-done="{'Copied' if en else 'Kopiert'}" hidden>{'Copy' if en else 'Kopieren'}</button></div>
      <pre tabindex="0"><code id="generator-command"></code></pre>
    </div>
  </div>
  <p><a href="{'docs/#dry-run' if en else 'docs/#trockenlauf'}">{'Variables and dry run in the docs' if en else 'Variablen und Trockenlauf in der Doku'}</a></p>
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
    eintraege = [vervollstaendigen(e) for e in skripte if e.get("getestet") is not None]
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
                     uebersicht(eintraege, en), en, skript="scripts.js", abschnitt="")
        for ziel, datei, inhalt, js, titel, beschreibung in (
            ("generator.html", "generator.html", generator(eintraege, en), "scripts.js",
             ("LXC-Befehlsgenerator", "LXC command generator"),
             ("Erzeuge einen Installationsbefehl mit deinen Werten für Proxmox VE.",
              "Build an LXC installation command with your settings for Proxmox VE.")),
            ("docs/", "docs/index.html", doku(en), None,
             ("Doku zu Nodvard Scripts", "Nodvard Scripts documentation"),
             ("Voraussetzungen, Variablen, Trockenlauf, Updates und Fehlersuche für die LXC-Installer.",
              "Requirements, variables, dry runs, updates and troubleshooting for the LXC installers.")),
            ("einreichen.html", "einreichen.html", einreichen(en, KATEGORIEN, bereichsnav), "einreichen.js",
             ("Skript wünschen oder einreichen", "Request or submit a script"),
             ("Schlage eine App vor oder reiche ein getestetes Proxmox-Skript über Discord oder GitHub ein.",
              "Suggest an app or submit a tested Proxmox script through Discord or GitHub.")),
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
            seite_rahmen(f"{pre}scripts/{e['id']}.html", durl, dalt, dtitle, ddesc,
                         crumbs + [(name, durl)], detail(e, en), en)
            sm = sitemap_eintrag(sm, durl)
        sm = sitemap_eintrag(sm, url)
    wr("sitemap.xml", sm)
    print(f"{len(eintraege)} Skripte, Seiten erzeugt")


main()
