"""Erzeugt die Seiten von Nodvard Scripts aus scripts/katalog.json: die Übersicht mit Suche und Kategorien
und je Skript eine Detailseite, deutsch und englisch. Aufruf im Repository-Ordner: python tools/katalog_erzeugen.py
Es erscheinen nur Einträge mit gesetztem Feld "getestet"."""
import html
import json
import pathlib
import re
import sys
from datetime import date

R = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
BASE = "https://nodvard.com/"
KATEGORIEN = {
    "netzwerk": ("Netzwerk", "Networking"), "sicherheit": ("Sicherheit", "Security"), "ueberwachung": ("Überwachung", "Monitoring"),
    "medien": ("Medien", "Media"), "smart-home": ("Smart Home", "Smart home"),
    "dashboards": ("Dashboards", "Dashboards"), "dateien": ("Dateien", "Files"), "dokumente": ("Dokumente", "Documents"),
    "entwicklung": ("Entwicklung", "Development"), "ki": ("KI", "AI"), "downloads": ("Downloads", "Downloads"),
    "backup": ("Backup", "Backup"), "datenbank": ("Datenbanken", "Databases"),
    "spieleserver": ("Spieleserver", "Game servers"), "proxy": ("Proxy", "Proxy"),
    "nodvard": ("Nodvard", "Nodvard"),
}
MONATE_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def rd(f):
    return (R / f).read_text(encoding="utf-8")


def wr(f, s):
    p = R / f
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8", newline="\n")


def esc(t):
    return html.escape(str(t), quote=True)


def datum(iso, en):
    d = date.fromisoformat(iso)
    return f"{d.day} {MONATE_EN[d.month - 1]} {d.year}" if en else f"{d.day}.{d.month}.{d.year}"


# Befehle und Anforderungen der Nodvard-Einträge, die nicht über scripts/ct/ laufen
SONDER = {
    "deck-lxc": dict(
        befehl=["curl -fsSL -o install-deck-lxc.sh {skript}", "less install-deck-lxc.sh", "bash install-deck-lxc.sh"], trockenlauf="DECK_DRY_RUN=1",
        anforderungen_de=["Proxmox VE, als root in der Shell des Knotens", "Internetzugang des Knotens", "Architektur: die des Knotens, die Debian-Vorlage wird dazu gewählt"],
        anforderungen_en=["Proxmox VE, as root in the shell of the node", "Internet access of the node", "Architecture: that of the node, the Debian template is chosen to match"]),
    "deck-compose": dict(
        befehl=["mkdir ~/nodvard-deck && cd ~/nodvard-deck", "curl -fsSL -o compose.yml {skript}", "docker compose up -d"],
        anforderungen_de=["Docker mit Docker Compose", "Architektur: x86-64 oder arm64 (Raspberry Pi 4 oder 5 mit 64-Bit-System)", "Port 8080 frei"],
        anforderungen_en=["Docker with Docker Compose", "Architecture: x86-64 or arm64 (Raspberry Pi 4 or 5 with a 64-bit system)", "Port 8080 free"]),
    "dock-compose": dict(
        befehl=["mkdir ~/nodvard-dock && cd ~/nodvard-dock", "curl -fsSL -o compose.yml {skript}", "docker compose up -d"],
        anforderungen_de=["Docker mit Docker Compose", "Architektur: x86-64 oder arm64", "Port 8080 frei"],
        anforderungen_en=["Docker with Docker Compose", "Architecture: x86-64 or arm64", "Port 8080 free"]),
}


def vervollstaendigen(e):
    """Ergänzt Befehl, Anforderungen und Trockenlauf je nach Art des Eintrags."""
    sid = e["id"]
    sk = e.get("skript", "")
    if sk.startswith("/scripts/ct/"):
        e["ct"] = True
        e["befehl"] = [f"curl -fsSL -o {sid}.sh https://nodvard.com{sk}", f"less {sid}.sh", f"bash {sid}.sh"]
        e["ansehen"] = "https://nodvard.com" + sk
        e["trockenlauf"] = "NS_DRY_RUN=1"
        e["anforderungen_de"] = ["Proxmox VE, als root in der Shell des Knotens", "Internetzugang des Knotens",
                                 "Aktiver Speicher für Debian-13-Vorlagen und für Container", "Netzwerkbrücke mit DHCP oder statischer IPv4-Adresse"]
        e["anforderungen_en"] = ["Proxmox VE, as root in the shell of the node", "Internet access of the node",
                                 "Active storage for Debian 13 templates and for containers", "Network bridge with DHCP or a static IPv4 address"]
        if sid == "minecraft":
            e["anforderungen_de"].append("Minecraft-EULA lesen und bei Zustimmung den letzten Befehl mit NS_MINECRAFT_EULA=true starten")
            e["anforderungen_en"].append("Read the Minecraft EULA and prefix the final command with NS_MINECRAFT_EULA=true if you accept it")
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
        teile.append(f"{v['cores']} {'cores' if en else 'Kerne'}")
    if v.get("memory"):
        gib = v["memory"] / 1024
        teile.append(f"{gib:g} GiB RAM")
    if v.get("disk"):
        teile.append(f"{v['disk']} GiB {'disk' if en else 'Platte'}")
    return ", ".join(teile)


def seite_rahmen(dst, url, alt_url, title, desc, crumbs, main, en, mit_js=False):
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
    if mit_js:
        s = re.sub(r'(<script src="([^"]*)assets/copy\.js" defer></script>)', lambda m: m.group(1) + f'\n<script src="{m.group(2)}assets/scripts.js" defer></script>', s, count=1)

    def up(mo):
        v = mo.group(2)
        if re.match(r"(https?:|//|#|mailto:|tel:|data:|/)", v):
            return mo.group(0)
        return f'{mo.group(1)}="../{v}"'
    s = re.sub(r'(href|src)="([^"]*)"', up, s)
    s = re.sub(r'(<a class="lang" href=")[^"]*"', lambda m: m.group(1) + alt_url.replace(BASE, "../../" if en else "../") + '"', s, count=1)
    i = s.index('<main id="content">' if en else '<main id="inhalt">')
    j = s.index("</main>") + len("</main>")
    s = s[:i] + main + s[j:]
    wr(dst, s)


def karte(e, en):
    sid = e["id"]
    name = e["name"]
    beschr = e["beschreibung_en" if en else "beschreibung_de"]
    kat = KATEGORIEN[e["kategorie"]][1 if en else 0]
    ports = ports_text(e)
    meta = []
    if ports:
        meta.append("Port " + ports)
    vt = vorgaben_text(e, en)
    if vt:
        meta.append(vt)
    images = [e.get("image", ""), *(info["image"] for info in e.get("nebenimages", []))]
    suche = " ".join([name, beschr, kat, *images, ports]).lower()
    getest = datum(e["getestet"], en)
    return f"""    <article class="script-card" data-kat="{esc(e['kategorie'])}" data-suche="{esc(suche)}">
      <p class="script-kat">{esc(kat)}</p>
      <h2><a href="{sid}.html">{esc(name)}</a></h2>
      <p>{esc(beschr)}</p>
      <p class="script-meta">{esc(' · '.join(meta))}</p>
      <p class="script-tested">{'Last real test' if en else 'Letzter Echttest'}: <time datetime="{e['getestet']}">{getest}</time></p>
    </article>"""


def uebersicht(eintraege, en):
    kats = [k for k in KATEGORIEN if any(e["kategorie"] == k for e in eintraege)]
    chips = [f'<button type="button" data-filter="alle" aria-pressed="true">{"All" if en else "Alle"}</button>'] + [
        f'<button type="button" data-filter="{k}" aria-pressed="false">{KATEGORIEN[k][1 if en else 0]}</button>' for k in kats]
    cards = "\n".join(karte(e, en) for e in eintraege)
    if en:
        return f"""<main id="content">
<div class="wrap">
  <header class="page-head">
    <h1>Nodvard Scripts</h1>
    <p class="lead">Install scripts for Nodvard Deck, Nodvard Dock and apps for your homelab. Every script on this page has been tried on a real machine, and each page shows the command, the requirements and the date of the last real test.</p>
    <p class="lang-note"><strong>Note:</strong> This website and the guides are in English. The app interface is German only for now.</p>
  </header>
  <div class="script-tools" data-werkzeuge hidden>
    <label class="sr" for="skripte-suche">Search scripts</label>
    <input type="search" id="skripte-suche" placeholder="Search scripts, ports or images" autocomplete="off">
    <div class="script-chips" role="group" aria-label="Categories">{''.join(chips)}</div>
    <p id="skripte-zahl" data-text="{{n}} scripts" aria-live="polite"></p>
  </div>
  <div class="script-grid" data-skripte>
{cards}
  </div>
  <p id="skripte-leer" hidden>No script matches. Try another word or choose “All”.</p>
  <div class="prose">
    <h2>Look at a script before you run it</h2>
    <p>Download every script first and read it, then run it. You run it as root on a Proxmox node, so try it first on a node where a mistake does no harm. The pages show a SHA-256 checksum for each file so that you can compare. Nodvard Deck and Dock are beta. The license of Deck and Dock is PolyForm Noncommercial 1.0.0: the source code is viewable, and it is free for personal use.</p>
    <h2>Contribute</h2>
    <p>You can suggest scripts as a pull request in the <a href="https://github.com/Nodvard/Nodvard.com">repository of this website</a>. Before a script is listed, Nodvard tries it on a real Proxmox node. The rules are in <a href="https://github.com/Nodvard/Nodvard.com/blob/main/scripts/CONTRIBUTING.md">CONTRIBUTING</a>, the scripts are under the <a href="https://github.com/Nodvard/Nodvard.com/blob/main/scripts/LICENSE">MIT license</a>. Deck itself stays under PolyForm Noncommercial.</p>
    <h2>More scripts</h2>
    <p>More scripts will follow here. This list only shows scripts that have been tried on a real machine, so it grows slowly. Questions and ideas are welcome on <a href="https://discord.gg/gTTs7qMabt">Discord</a>.</p>
  </div>
</div>
</main>"""
    return f"""<main id="inhalt">
<div class="wrap">
  <header class="page-head">
    <h1>Nodvard Scripts</h1>
    <p class="lead">Installationsskripte für Nodvard Deck, Nodvard Dock und Apps für dein Homelab. Jedes Skript auf dieser Seite wurde auf einem echten Rechner ausprobiert, und jede Seite zeigt den Befehl, die Anforderungen und das Datum des letzten Echttests.</p>
  </header>
  <div class="script-tools" data-werkzeuge hidden>
    <label class="sr" for="skripte-suche">Skripte suchen</label>
    <input type="search" id="skripte-suche" placeholder="Skripte, Ports oder Images suchen" autocomplete="off">
    <div class="script-chips" role="group" aria-label="Kategorien">{''.join(chips)}</div>
    <p id="skripte-zahl" data-text="{{n}} Skripte" aria-live="polite"></p>
  </div>
  <div class="script-grid" data-skripte>
{cards}
  </div>
  <p id="skripte-leer" hidden>Kein Skript passt. Probier ein anderes Wort oder wähle „Alle“.</p>
  <div class="prose">
    <h2>Sieh dir ein Skript an, bevor du es ausführst</h2>
    <p>Lade jedes Skript zuerst herunter und lies es, dann führst du es aus. Du führst es als root auf einem Proxmox-Knoten aus, probier es also zuerst auf einem Knoten aus, auf dem ein Fehler keinen Schaden anrichtet. Die Seiten zeigen zu jeder Datei eine SHA-256-Prüfsumme zum Vergleichen. Nodvard Deck und Dock sind Beta. Die Lizenz von Deck und Dock ist PolyForm Noncommercial 1.0.0: Der Quelltext ist einsehbar, für den privaten Gebrauch kostet es nichts.</p>
    <h2>Mitmachen</h2>
    <p>Skripte schlägst du als Pull Request im <a href="https://github.com/Nodvard/Nodvard.com">Repository dieser Webseite</a> vor. Bevor ein Skript in der Liste steht, probiert Nodvard es auf einem echten Proxmox-Knoten aus. Die Regeln stehen in <a href="https://github.com/Nodvard/Nodvard.com/blob/main/scripts/CONTRIBUTING.md">CONTRIBUTING</a>, die Skripte stehen unter der <a href="https://github.com/Nodvard/Nodvard.com/blob/main/scripts/LICENSE">MIT-Lizenz</a>. Deck selbst bleibt unter PolyForm Noncommercial.</p>
    <h2>Weitere Skripte</h2>
    <p>Weitere Skripte folgen hier. Die Liste zeigt nur Skripte, die auf einem echten Rechner ausprobiert wurden, deshalb wächst sie langsam. Fragen und Ideen sind auf <a href="https://discord.gg/gTTs7qMabt">Discord</a> willkommen.</p>
  </div>
</div>
</main>"""


def detail(e, en):
    sid = e["id"]
    name = e["name"]
    L = "en" if en else "de"
    beschr = e["beschreibung_" + L]
    kat = KATEGORIEN[e["kategorie"]][1 if en else 0]
    cmd = html.escape("\n".join(e["befehl"]), quote=False)
    copy_label, done = ("Copy", "Copied") if en else ("Kopieren", "Kopiert")
    reqs = "".join(f"<li>{esc(r)}</li>" for r in e["anforderungen_" + L])
    rows = [(("Category" if en else "Kategorie"), esc(kat))]
    if e.get("ports"):
        rows.append(("Ports", esc(ports_text(e))))
    vt = vorgaben_text(e, en)
    if vt:
        rows.append((("Defaults" if en else "Vorgaben"), esc(vt)))
    if e.get("image"):
        ver = f" {esc(e['version'])}" if e.get("version") else ((" (veröffentlichte Version, wird beim Installieren ermittelt)" if not en else " (published version, determined during installation)") if e["id"] == "deck-lxc" else "")
        link = f' (<a href="{esc(e["quelle"])}">{"official documentation" if en else "offizielle Dokumentation"}</a>)' if e.get("quelle") else ""
        images = [f"<code>{esc(e['image'])}</code>{ver}{link}"]
        images += [f"<code>{esc(info['image'])}:{esc(info['version'])}</code>" for info in e.get("nebenimages", [])]
        rows.append(("Images" if len(images) > 1 else "Image", "<br>".join(images)))
    rows.append((("SHA-256 of the file" if en else "SHA-256 der Datei"), f"<code>{esc(e['sha256'])}</code>"))
    rows.append((("Last real test" if en else "Letzter Echttest"), f'<time datetime="{e["getestet"]}">{datum(e["getestet"], en)}</time>'))
    tabelle = "<div class=\"tablewrap\"><table>" + "".join(f"<tr><th scope=\"row\">{a}</th><td>{b}</td></tr>" for a, b in rows) + "</table></div>"
    tipp = ""
    if e.get("trockenlauf"):
        tipp = (f"<p>With <code>{esc(e['trockenlauf'])}</code> in front of the last command the script only prints the planned commands.</p>" if en
                else f"<p>Mit <code>{esc(e['trockenlauf'])}</code> vor dem letzten Befehl zeigt das Skript nur die geplanten Befehle.</p>")
    ablauf = ""
    if e.get("ct"):
        ablauf = ("""    <h2>How the script works</h2>
    <ul>
      <li>It loads the shared library from <code>nodvard.com/scripts/lib/lxc.sh</code> and checks its SHA-256 checksum, which is written into the script. If the checksum does not match, it stops.</li>
      <li>It checks that it runs as root on a Proxmox VE node and that the node reaches the Debian package server.</li>
      <li>In a terminal it asks for container ID, host name, storage for the template and for the container, cores, memory, disk and network bridge, and Enter accepts the default shown. Without a terminal you must set <code>NS_CTID</code>, <code>NS_HOSTNAME</code>, <code>NS_TEMPLATE_STORAGE</code>, <code>NS_STORAGE</code>, <code>NS_CORES</code>, <code>NS_MEMORY</code>, <code>NS_DISK</code> and <code>NS_BRIDGE</code>.</li>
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
      <li>Es wählt die Debian-13-Vorlage passend zur Architektur des Knotens, lädt sie bei Bedarf herunter und legt einen unprivilegierten Container an, der nach einem Neustart des Knotens wieder startet.</li>
      <li>Es wartet im Container auf DNS, installiert Docker und Docker Compose aus den Debian-Paketen, schreibt <code>/opt/%s/compose.yml</code> mit festen Image-Versionen und startet die Dienste.</li>
      <li>Am Ende zeigt es Adresse, Port und den ersten Schritt. Mit <code>NS_DRY_RUN=1</code> zeigt es nur die geplanten Befehle.</li>
      <li>Geht etwas schief, fragt es im Terminal, ob der neue Container entfernt werden soll. Mit <code>NS_REMOVE_ON_ERROR=1</code> entfernt es ihn, sonst bleibt er zur Fehlersuche erhalten.</li>
    </ul>
""") % sid
    zurueck = ('<p><a href="./">Back to all scripts</a></p>' if en else '<p><a href="./">Zurück zu allen Skripten</a></p>')
    note = '    <p class="lang-note"><strong>Note:</strong> This website and the guides are in English. The app interface is German only for now.</p>\n' if en else ""
    return f"""<main id="{'content' if en else 'inhalt'}">
<div class="wrap">
  <header class="page-head">
    <p class="script-kat">{esc(kat)}</p>
    <h1>{esc(name)}</h1>
    <p class="lead">{esc(beschr)}</p>
{note}  </header>
  <div class="prose docs">
    <h2>{'Command' if en else 'Befehl'}</h2>
    <div class="cmd">
      <div class="cmd-head"><span>{'In a terminal' if en else 'Im Terminal'}</span><span class="sr" role="status"></span><button type="button" data-done="{done}" hidden data-copy="cmd-{sid}">{copy_label}</button></div>
      <pre><code id="cmd-{sid}">{cmd}</code></pre>
    </div>
    {tipp}
    <p><a href="{esc(e['ansehen'])}">{'View script' if en else 'Skript ansehen'}</a></p>
    <h2>{'Requirements' if en else 'Anforderungen'}</h2>
    <ul>{reqs}</ul>
    <h2>{'At a glance' if en else 'Auf einen Blick'}</h2>
    {tabelle}
{ablauf}    {zurueck}
  </div>
</div>
</main>"""


def main():
    katalog = json.loads(rd("scripts/katalog.json"))
    skripte = katalog["skripte"] if isinstance(katalog, dict) else katalog
    eintraege = [vervollstaendigen(e) for e in skripte if e.get("getestet")]
    sm = rd("sitemap.xml")
    heute = date.today().isoformat()
    for en in (False, True):
        pre = "en/" if en else ""
        alt_pre = "" if en else "en/"
        url = BASE + pre + "scripts/"
        alt = BASE + alt_pre + "scripts/"
        title = "Nodvard Scripts: install Deck, Dock and apps" if en else "Nodvard Scripts: Deck, Dock und Apps installieren"
        desc = ("Install scripts for Nodvard Deck, Dock and homelab apps with a command to copy, requirements, ports and the date of the last real test."
                if en else "Installationsskripte für Nodvard Deck, Dock und Homelab-Apps mit Befehl zum Kopieren, Anforderungen, Ports und Datum des letzten Echttests.")
        seite_rahmen(pre + "scripts/index.html", url, alt, title, desc, [("Nodvard Deck", BASE + ("en/" if en else "")), ("Nodvard Scripts", url)],
                     uebersicht(eintraege, en), en, mit_js=True)
        ids = {e["id"] for e in eintraege}
        for datei in sorted((R / pre / "scripts").glob("*.html")):
            if datei.name != "index.html" and datei.stem not in ids:
                datei.unlink()
                sm = re.sub(r"\s*<url>\s*<loc>" + re.escape(url + datei.name) + r"</loc>.*?</url>", "", sm, flags=re.S)
        for e in eintraege:
            dtitle = f"{e['name']} | Nodvard Scripts"
            if len(dtitle) > 60:
                dtitle = e["name"]
            ddesc = (e["beschreibung_" + ("en" if en else "de")] + (" Command, requirements, ports and checksum." if en else " Befehl, Anforderungen, Ports und Prüfsumme."))[:155]
            durl = f"{url}{e['id']}.html"
            dalt = f"{alt}{e['id']}.html"
            seite_rahmen(f"{pre}scripts/{e['id']}.html", durl, dalt, dtitle, ddesc,
                         [("Nodvard Deck", BASE + ("en/" if en else "")), ("Nodvard Scripts", url), (e["name"], durl)], detail(e, en), en)
            if durl not in sm:
                sm = sm.replace("</urlset>", f"  <url>\n    <loc>{durl}</loc>\n    <lastmod>{heute}</lastmod>\n  </url>\n</urlset>")
        if url not in sm:
            sm = sm.replace("</urlset>", f"  <url>\n    <loc>{url}</loc>\n    <lastmod>{heute}</lastmod>\n  </url>\n</urlset>")
    wr("sitemap.xml", sm)
    print(f"{len(eintraege)} Skripte, Seiten erzeugt")


main()
