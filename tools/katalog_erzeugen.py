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

R = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
BASE = "https://nodvard.com/"
KATEGORIEN = {
    "netzwerk": ("Netzwerk", "Networking"), "sicherheit": ("Sicherheit", "Security"), "ueberwachung": ("Überwachung", "Monitoring"),
    "medien": ("Medien", "Media"), "smart-home": ("Smart Home", "Smart home"), "entwicklung": ("Entwicklung", "Development"),
    "nodvard": ("Nodvard", "Nodvard"),
}
MONATE_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
TYPEN = {"lxc": ("LXC", "LXC"), "vm": ("VM", "VM"), "docker": ("Docker", "Docker"),
         "proxmox-werkzeug": ("Proxmox-Werkzeug", "Proxmox tool")}
HERKUNFT = {"nodvard": ("Geprüft von Nodvard", "Verified by Nodvard"), "community": ("Community", "Community")}
ABSCHNITTE = {"": ("Katalog", "Catalog"), "generator.html": ("Generator", "Generator"), "docs/": ("Doku", "Docs")}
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
        befehl=["curl -fsSL -o install-deck-lxc.sh {skript} &&", "less install-deck-lxc.sh &&", "bash install-deck-lxc.sh"], trockenlauf="DECK_DRY_RUN=1",
        anforderungen_de=["Proxmox VE, als root in der Shell des Knotens", "Internetzugang des Knotens", "Architektur: die des Knotens, die Debian-Vorlage wird dazu gewählt"],
        anforderungen_en=["Proxmox VE, as root in the shell of the node", "Internet access of the node", "Architecture: that of the node, the Debian template is chosen to match"]),
    "deck-compose": dict(
        befehl=["mkdir -p ~/nodvard-deck && cd ~/nodvard-deck &&", "curl -fsSL -o compose.yml {skript} &&", "docker compose up -d"],
        anforderungen_de=["Docker mit Docker Compose", "Architektur: x86-64 oder arm64 (Raspberry Pi 4 oder 5 mit 64-Bit-System)", "Port 8080 frei"],
        anforderungen_en=["Docker with Docker Compose", "Architecture: x86-64 or arm64 (Raspberry Pi 4 or 5 with a 64-bit system)", "Port 8080 free"]),
    "dock-compose": dict(
        befehl=["mkdir -p ~/nodvard-dock && cd ~/nodvard-dock &&", "curl -fsSL -o compose.yml {skript} &&", "docker compose up -d"],
        anforderungen_de=["Docker mit Docker Compose", "Architektur: x86-64 oder arm64", "Port 8080 frei"],
        anforderungen_en=["Docker with Docker Compose", "Architecture: x86-64 or arm64", "Port 8080 free"]),
}


def vervollstaendigen(e):
    """Ergänzt Befehl, Anforderungen und Trockenlauf je nach Art des Eintrags."""
    sid = e["id"]
    e.setdefault("typ", "docker" if sid.endswith("-compose") else "lxc")
    e.setdefault("herkunft", "nodvard" if e["kategorie"] == "nodvard" else "community")
    e.setdefault("geaendert", e["getestet"])
    sk = e.get("skript", "")
    if sk.startswith("/scripts/ct/"):
        e["ct"] = True
        e["befehl"] = [f"curl -fsSL -o {sid}.sh https://nodvard.com{sk} &&", f"less {sid}.sh &&", f"bash {sid}.sh"]
        e["ansehen"] = sk
        e["trockenlauf"] = "NS_DRY_RUN=1"
        e["anforderungen_de"] = ["Proxmox VE, als root in der Shell des Knotens", "Internetzugang des Knotens",
                                 "Aktiver Speicher für Debian-13-Vorlagen und für Container", "Netzwerkbrücke mit IPv4-DHCP"]
        e["anforderungen_en"] = ["Proxmox VE, as root in the shell of the node", "Internet access of the node",
                                 "Active storage for Debian 13 templates and for containers", "Network bridge with IPv4 DHCP"]
    else:
        so = SONDER[sid]
        e["ansehen"] = sk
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
                   lambda m: m[1] + f'\n<script src="{m[2]}assets/{skript}" defer></script>', s, count=1)
    if abschnitt == "docs/":
        s = re.sub(r'\n<script src="[^"]*assets/copy\.js" defer></script>', "", s)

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


def display_name(e, en):
    return e.get("name_en", e["name"]) if en else e["name"]


def karte(e, en):
    sid, name = e["id"], display_name(e, en)
    beschr = e["beschreibung_en" if en else "beschreibung_de"]
    kat = KATEGORIEN[e["kategorie"]][en]
    typ = TYPEN[e["typ"]][en]
    ports = ports_text(e)
    meta = " · ".join(filter(None, (ports, vorgaben_text(e, en))))
    suche = " ".join([sid, name, beschr, kat, typ, e.get("image", ""), ports])
    return f"""    <li class="script-card" data-kat="{esc(e['kategorie'])}" data-typ="{esc(e['typ'])}" data-name="{esc(name)}"
        data-geaendert="{esc(e['geaendert'])}" data-getestet="{esc(e['getestet'])}" data-suche="{esc(suche)}">
      <p class="script-kat">{esc(kat)}</p>
      <h2><a href="{esc(sid)}.html">{esc(name)}</a></h2>
      <p class="script-badges">{abzeichen(e, en)}</p>
      <p>{esc(beschr)}</p>
      <p class="script-meta">{esc(meta)}</p>
      <dl class="script-dates">
        <div><dt>{'Updated' if en else 'Geändert'}</dt><dd>{zeit(e['geaendert'], en)}</dd></div>
        <div><dt>{'Tested' if en else 'Getestet'}</dt><dd>{zeit(e['getestet'], en)}</dd></div>
      </dl>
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
    mitmachen = "../community.html#get-involved" if en else "../community.html#mitmachen"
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
    <p id="skripte-zahl" data-text="{{n}} {'results' if en else 'Treffer'}" data-singular="{{n}} {'result' if en else 'Treffer'}" role="status"></p>
  </div>
  <ul class="script-grid" data-skripte>
{cards}
  </ul>
  <p id="skripte-leer" hidden>{'No matches.' if en else 'Keine Treffer.'} <button type="button" data-reset>{'Reset filters' if en else 'Filter zurücksetzen'}</button></p>
  <div class="script-catalog-foot">
    <p>{'Read the downloaded file and compare its checksum before continuing. Each guide explains where to run the commands and what they change.' if en else 'Lies die heruntergeladene Datei und vergleiche ihre Prüfsumme. Jede Anleitung erklärt, wo du die Befehle ausführst und was sie ändern.'}</p>
    <p>{info}</p>
    <p>{'More installers are listed after a real-world test.' if en else 'Weitere Installer kommen nach ihrem Echttest hinzu.'}</p>
    <a href="{mitmachen}">{'Contribute a script' if en else 'Skript einreichen'}</a>
  </div>
</div>
</main>"""


def detail(e, en):
    sid = e["id"]
    name = display_name(e, en)
    sprache = "en" if en else "de"
    beschreibung = e["beschreibung_" + sprache]
    kategorie = KATEGORIEN[e["kategorie"]][en]
    reqs = "".join(f"<li>{esc(req)}</li>" for req in e["anforderungen_" + sprache])
    rows = [(("Category" if en else "Kategorie"), esc(kategorie))]
    if e.get("ports"):
        rows.append(("Ports", esc(ports_text(e))))
    vorgaben = vorgaben_text(e, en) or ("Resources of the Docker host" if en else "Ressourcen des Docker-Hosts")
    rows.append((("Defaults" if en else "Vorgaben"), esc(vorgaben)))
    if e.get("image"):
        image = e["image"] + (":" + e["version"] if e.get("version") else "")
        version = ""
        if sid == "deck-lxc":
            version = (" Published version selected during installation." if en else " Die veröffentlichte Version wird bei der Installation ermittelt.")
        rows.append(("Image", f"<code>{esc(image)}</code>{version}"))
    if e.get("quelle"):
        quelle = {"deck-compose": "../get-started.html" if en else "../loslegen.html",
                  "dock-compose": "../dock.html"}.get(sid, e["quelle"])
        rows.append((("Source" if en else "Quelle"), f'<a href="{esc(quelle)}">{"Project documentation" if en else "Dokumentation des Projekts"}</a>'))
    rows.extend([
        (("SHA-256 of the file" if en else "SHA-256 der Datei"), f"<code>{esc(e['sha256'])}</code>"),
        (("Last updated" if en else "Zuletzt geändert"), zeit(e["geaendert"], en)),
        (("Last real test" if en else "Letzter Echttest"), zeit(e["getestet"], en)),
    ])
    tabelle = "".join(f'<tr><th scope="row">{label}</th><td>{value}</td></tr>' for label, value in rows)
    befehl = esc("\n".join(e["befehl"]))
    tipp = ""
    if e.get("trockenlauf"):
        dry = f"<code>{esc(e['trockenlauf'])}</code>"
        tipp = (f"<p>To preview the planned changes, put {dry} before the final command.</p>" if en
                else f"<p>Setze {dry} vor den letzten Befehl, um die geplanten Änderungen anzuzeigen.</p>")
    hinweise = e.get("hinweise_" + sprache)
    if isinstance(hinweise, str):
        hinweise = [hinweise]
    hinweise_html = ""
    if hinweise:
        items = "".join(f"<li>{esc(hinweis)}</li>" for hinweis in hinweise)
        hinweise_html = f"<h2>{'Known notes' if en else 'Bekannte Hinweise'}</h2><ul>{items}</ul>"
    if e.get("ct"):
        generator_link = f'<a href="generator.html?skript={esc(sid)}">{"Customize the command" if en else "Befehl anpassen"}</a>'
        script_url = "../../scripts/ct/" + sid + ".sh" if en else "ct/" + sid + ".sh"
    else:
        generator_link = ('<a href="generator.html">LXC command generator</a> for installers in the shared library'
                          if en else '<a href="generator.html">LXC-Befehlsgenerator</a> für Installer mit der gemeinsamen Bibliothek')
        script_url = e["ansehen"]
    script_label = (("View Compose file" if en else "Compose-Datei ansehen") if e["typ"] == "docker"
                    else ("View script" if en else "Skript ansehen"))
    note = '    <p class="lang-note">The Nodvard app interface is currently in German.</p>\n' if en and e["herkunft"] == "nodvard" else ""
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap script-detail">
  {bereichsnav(en, None)}
  <header class="page-head">
    <p class="script-kat">{esc(kategorie)}</p>
    <h1>{esc(name)}</h1>
    <p class="lead">{esc(beschreibung)}</p>
    <p class="script-badges">{abzeichen(e, en)}</p>
{note}  </header>
  <div class="prose docs">
    <h2>{'Requirements' if en else 'Anforderungen'}</h2>
    <ul>{reqs}</ul>
    <h2>{'Command' if en else 'Befehl'}</h2>
    <p>{'Read the downloaded file and compare its SHA-256 checksum before you continue.' if en else 'Lies die heruntergeladene Datei und vergleiche ihre SHA-256-Prüfsumme, bevor du fortfährst.'}</p>
    <div class="cmd">
      <div class="cmd-head"><span>{'In a terminal' if en else 'Im Terminal'}</span><span class="sr" role="status"></span><button type="button" data-done="{'Copied' if en else 'Kopiert'}" hidden data-copy="cmd-{sid}">{'Copy' if en else 'Kopieren'}</button></div>
      <pre tabindex="0"><code id="cmd-{sid}">{befehl}</code></pre>
    </div>
    {tipp}
    <ul class="script-doc-links"><li><a href="{esc(script_url)}">{script_label}</a></li><li>{generator_link}</li></ul>
    <h2 id="script-facts">{'At a glance' if en else 'Auf einen Blick'}</h2>
    <div class="tablewrap"><table aria-labelledby="script-facts"><tbody>{tabelle}</tbody></table></div>
    {hinweise_html}
    <p><a href="{'docs/#how-it-works' if en else 'docs/#ablauf'}">{'Read the LXC installer docs' if en else 'Doku zu den LXC-Installern lesen'}</a></p>
  </div>
</div>
</main>"""


def generator(eintraege, en):
    optionen = []
    for e in sorted(eintraege, key=lambda e: display_name(e, en).casefold()):
        if not e.get("ct"):
            continue
        quelle = esc(BASE.rstrip("/") + e["skript"])
        v = e["vorgaben"]
        optionen.append(f'<option value="{esc(e["id"])}" data-url="{quelle}" data-cores="{v["cores"]}" '
                        f'data-memory="{v["memory"]}" data-disk="{v["disk"]}">{esc(e["name"])}</option>')
    felder = []
    for name, muster, tastatur, labels, hilfe in FELDER:
        felder.append(f"""      <div>
        <label for="{name}">{labels[en]}</label>
        <input id="{name}" name="{name}" inputmode="{tastatur}" pattern="{esc(muster)}" aria-describedby="{name}-help" required>
        <small id="{name}-help">{hilfe[en]}</small>
      </div>""")
    intro = ("Set the values for an LXC installer. Then copy the command into the Proxmox node's shell."
             if en else "Setze die Werte für einen LXC-Installer. Kopiere danach den Befehl in die Shell des Proxmox-Knotens.")
    pruefung = ("The installer checks on the node whether the CT ID is available and the storage supports the required content. The network bridge needs IPv4 DHCP."
                if en else "Der Installer prüft am Knoten, ob die CT-ID frei ist und die gewählten Speicher die nötigen Inhalte unterstützen. Die Netzwerkbrücke braucht IPv4-DHCP.")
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
{chr(10).join(felder)}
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
    eintraege = [vervollstaendigen(e) for e in skripte if e.get("getestet")]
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
        ):
            seite_rahmen(pre + "scripts/" + datei, url + ziel, alt + ziel, f"{titel[en]} | Nodvard Scripts",
                         beschreibung[en], crumbs + [(ABSCHNITTE[ziel][en], url + ziel)], inhalt, en, skript=js, abschnitt=ziel)
            sm = sitemap_eintrag(sm, url + ziel)
        ids = {e["id"] for e in eintraege}
        for datei in sorted((R / pre / "scripts").glob("*.html")):
            if datei.name not in {"index.html", "generator.html"} and datei.stem not in ids:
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
