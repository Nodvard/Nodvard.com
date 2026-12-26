"""Erzeugt die Seite "Module" (/module/ und /en/modules/): mitgelieferte Module, eigene Module bauen, Prüfregeln für die Liste.
Die Liste der mitgelieferten Module steht in tools/module_daten.json (aus der README des Deck-Repos). Aufruf im Repository-Ordner."""
import html
import json
import pathlib
import re
import sys

NL = chr(10)
R = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
BASE = "https://nodvard.com/"
GH = "https://github.com/nodvard/deck/"


def rd(f):
    return (R / f).read_text(encoding="utf-8")


def wr(f, s):
    p = R / f
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8", newline="\n")


def esc(t):
    return html.escape(str(t), quote=True)


def rahmen(en, dst, url, alt_url, title, desc, main):
    s = rd("en/monitor-proxmox-backups.html" if en else "proxmox-backups-ueberwachen.html")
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
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Nodvard Deck", "item": BASE + ("en/" if en else "")},
        {"@type": "ListItem", "position": 2, "name": "Modules" if en else "Module", "item": url}]}
    s = re.sub(r'<script type="application/ld\+json">.*?</script>', '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False, separators=(",", ":")) + "</script>", s, count=1, flags=re.S)

    def up(mo):
        v = mo.group(2)
        if re.match(r"(https?:|//|#|mailto:|tel:|data:|/)", v):
            return mo.group(0)
        return f'{mo.group(1)}="../{v}"'
    s = re.sub(r'(href|src)="([^"]*)"', up, s)
    s = re.sub(r'(<a class="lang" href=")[^"]*"', lambda m: m.group(1) + alt_url.replace(BASE, "../../" if en else "../") + '"', s, count=1)
    i = s.index('<main id="content">' if en else '<main id="inhalt">')
    j = s.index("</main>") + len("</main>")
    wr(dst, s[:i] + main + s[j:])


def karten(daten, en):
    out = []
    for m in daten:
        kat = ("Servers and infrastructure" if en else "Server und Infrastruktur") if m["kat"] == "infra" else ("More modules" if en else "Weitere Module")
        beta = (" · Beta" if not en else " · beta") if m["beta"] else ""
        out.append(f"""    <article class="script-card">
      <p class="script-kat">{kat}{beta}</p>
      <h3>{esc(m['name_en' if en else 'name_de'])}</h3>
      <p>{esc(m['desc_en' if en else 'desc_de'])}</p>
    </article>""")
    return "\n".join(out)


VERIFY = "PYTHONPATH=sdk/python python -c \"from pathlib import Path; from nodvard_sdk import load_manifest; print(load_manifest(Path('extensions/hello-world/extension.toml')).entrypoint)\""
MANIFEST = """[extension]
id          = "mein-modul"
name        = "Mein Modul"
version     = "0.1.0"
api_version = "0.1.0"
entrypoint  = "nodvard_deck_ext_mein_modul:Extension"
permissions = ["hosts.read", "audit.write"]"""


def cmd(idv, head, text, done, copy):
    return (f'<div class="cmd">\n      <div class="cmd-head"><span>{head}</span><span class="sr" role="status"></span>'
            f'<button type="button" data-done="{done}" hidden data-copy="{idv}">{copy}</button></div>\n'
            f'      <pre><code id="{idv}">{html.escape(text, quote=False)}</code></pre>\n    </div>')


def haupt(daten, en):
    k = karten(daten, en)
    if en:
        return f"""<main id="content">
<div class="wrap">
  <header class="page-head">
    <h1>Modules</h1>
    <p class="lead">Nodvard Deck is built from modules. Here is what a module is, which modules Deck already ships with, how you build your own and which rules a module has to meet to be listed here.</p>
    <p class="lang-note"><strong>Note:</strong> This website and the guides are in English. The app interface is German only for now.</p>
  </header>
  <div class="prose">
    <h2>What a module is</h2>
    <p>A module (in the code: an extension) adds a page, a tile or a connection to Deck, for example Proxmox, Docker or Synology. The core does not know about any particular module. It knows capabilities, a module declares which ones it fulfills, and the core uses them generically. Each module can be switched on or off on its own. In the manifest it lists the rights it asks of the core, and the core enforces them on every call.</p>
    <h2>Modules that come with Deck</h2>
    <p>These modules are part of Deck. The ones marked beta work but are not as well tested as the rest. The example module <code>hello-world</code> and the old network guide are not part of the standard image.</p>
  </div>
  <div class="script-grid">
{k}
  </div>
  <div class="prose">
    <h2>Building your own modules</h2>
    <p>The SDK (<a href="{GH}tree/main/sdk/python">sdk/python</a>) and the template extension (<a href="{GH}tree/main/extensions/hello-world">extensions/hello-world</a>) in the repository are under PolyForm Noncommercial 1.0.0 like the rest of Deck: the source code is viewable and it is free for personal use. The specification is the document <a href="{GH}blob/main/docs/en/EXTENSION-API.md">The Extension Interface</a>.</p>
    <p>A module consists of a manifest (<code>extension.toml</code>), an entry class in Python, optionally a settings schema and a frontend bundle. A minimal manifest looks like this:</p>
    {cmd("cmd-manifest", "extension.toml", MANIFEST, "Copied", "Copy")}
    <p>From the repository you can check the manifest and the loading of the template without any other services:</p>
    {cmd("cmd-verify", "In a terminal", VERIFY, "Copied", "Copy")}
    <h2>Rules for the list</h2>
    <p>Community modules that Nodvard has checked are to be listed on this page. A module gets in if it meets these rules:</p>
    <ul>
      <li><strong>Rights in the manifest:</strong> The module lists all rights it needs in <code>permissions</code>, as few as possible. If a name is unknown, the module is not loaded.</li>
      <li><strong>No foreign secrets:</strong> The module only reads secrets that its manifest names, for example <code>secrets.read:mein-modul-*</code>, and no secrets of other modules.</li>
      <li><strong>Real test by Nodvard:</strong> Nodvard tries the module on a real installation. The date of the test is shown next to the module.</li>
    </ul>
    <h2>The honest state</h2>
    <p>Today community modules can only be included through a custom image build: you select the module in <code>NODVARD_DECK_EXTENSIONS</code> when you build the image (see <a href="{GH}blob/main/deploy/README.md#bauen">module selection when building</a>).</p>
    <p><strong>Checked community modules:</strong> none yet. This list is empty until the first module has passed the rules.</p>
    <p>You built a module or have an idea? Tell us on <a href="https://discord.gg/gTTs7qMabt">Discord</a>. More about Deck is in the <a href="../features.html">feature overview</a>.</p>
  </div>
</div>
</main>"""
    return f"""<main id="inhalt">
<div class="wrap">
  <header class="page-head">
    <h1>Module</h1>
    <p class="lead">Nodvard Deck besteht aus Modulen. Hier steht, was ein Modul ist, welche Module Deck schon mitbringt, wie du eigene baust und welche Regeln ein Modul erfüllen muss, um hier in der Liste zu stehen.</p>
  </header>
  <div class="prose">
    <h2>Was ein Modul ist</h2>
    <p>Ein Modul (im Code: eine Erweiterung) bringt eine Seite, eine Kachel oder eine Verbindung in Deck, zum Beispiel Proxmox, Docker oder Synology. Der Kern kennt kein bestimmtes Modul. Er kennt Fähigkeiten, ein Modul erklärt, welche es erfüllt, und der Kern nutzt sie allgemein. Jedes Modul lässt sich einzeln an- und abschalten. Im Manifest nennt es die Rechte, die es vom Kern verlangt, und der Kern setzt sie bei jedem Aufruf durch.</p>
    <h2>Module, die Deck mitbringt</h2>
    <p>Diese Module gehören zu Deck. Die mit Beta funktionieren, sind aber noch nicht so gründlich erprobt wie der Rest. Das Beispielmodul <code>hello-world</code> und der frühere Netzwerk-Wegweiser gehören nicht zum Standardimage.</p>
  </div>
  <div class="script-grid">
{k}
  </div>
  <div class="prose">
    <h2>Eigene Module bauen</h2>
    <p>Das SDK (<a href="{GH}tree/main/sdk/python">sdk/python</a>) und die Vorlage (<a href="{GH}tree/main/extensions/hello-world">extensions/hello-world</a>) im Repository stehen wie der Rest von Deck unter PolyForm Noncommercial 1.0.0: Der Quelltext ist einsehbar, für den privaten Gebrauch kostet es nichts. Die Beschreibung steht im Dokument <a href="{GH}blob/main/docs/02-EXTENSION-API.md">Die Erweiterungs-Schnittstelle</a> (Englisch: <a href="{GH}blob/main/docs/en/EXTENSION-API.md">The Extension Interface</a>).</p>
    <p>Ein Modul besteht aus einem Manifest (<code>extension.toml</code>), einer Einstiegsklasse in Python und optional einem Einstellungsschema und einem Frontend-Bündel. Ein minimales Manifest sieht so aus:</p>
    {cmd("cmd-manifest", "extension.toml", MANIFEST, "Kopiert", "Kopieren")}
    <p>Im Repository prüfst du das Manifest und das Laden der Vorlage ohne weitere Dienste:</p>
    {cmd("cmd-verify", "Im Terminal", VERIFY, "Kopiert", "Kopieren")}
    <h2>Regeln für die Liste</h2>
    <p>Auf dieser Seite sollen Community-Module stehen, die Nodvard geprüft hat. Ein Modul kommt hinein, wenn es diese Regeln erfüllt:</p>
    <ul>
      <li><strong>Rechte im Manifest:</strong> Das Modul nennt alle Rechte, die es braucht, in <code>permissions</code>, so wenige wie möglich. Ist ein Name unbekannt, wird das Modul nicht geladen.</li>
      <li><strong>Keine fremden Geheimnisse:</strong> Das Modul liest nur Geheimnisse, die sein Manifest nennt, zum Beispiel <code>secrets.read:mein-modul-*</code>, und keine Geheimnisse anderer Module.</li>
      <li><strong>Echttest durch Nodvard:</strong> Nodvard probiert das Modul auf einer echten Installation aus. Das Datum des Tests steht beim Modul.</li>
    </ul>
    <h2>Der ehrliche Stand</h2>
    <p>Heute lassen sich Community-Module nur über einen eigenen Image-Bau einbinden: Du wählst das Modul beim Bauen in <code>NODVARD_DECK_EXTENSIONS</code> aus (siehe <a href="{GH}blob/main/deploy/README.md#bauen">Modulauswahl beim Bauen</a>).</p>
    <p><strong>Geprüfte Community-Module:</strong> noch keine. Die Liste bleibt leer, bis das erste Modul die Regeln erfüllt.</p>
    <p>Du hast ein Modul gebaut oder eine Idee? Sag es auf <a href="https://discord.gg/gTTs7qMabt">Discord</a>. Mehr zu Deck steht in der <a href="../funktionen.html">Funktionsübersicht</a>.</p>
  </div>
</div>
</main>"""


def main():
    daten = json.loads(rd("tools/module_daten.json"))
    sm = rd("sitemap-seiten.xml")
    heute = "2026-12-26"
    de_url, en_url = BASE + "module/", BASE + "en/modules/"
    for en in (False, True):
        pre = "en/modules/" if en else "module/"
        alt = de_url if en else en_url
        url = en_url if en else de_url
        title = "Nodvard Deck modules: what ships, build your own" if en else "Nodvard Deck: Module, eigene Module bauen"
        desc = ("Which modules Nodvard Deck ships with, how to build your own with the SDK and which rules a module must meet to be listed."
                if en else "Welche Module Nodvard Deck mitbringt, wie du eigene mit dem SDK baust und welche Regeln ein Modul für die Liste erfüllen muss.")
        rahmen(en, pre + "index.html", url, alt, title, desc, haupt(daten, en))
        if f"<loc>{url}</loc>" not in sm:
            zeilen = ["  <url>", f"    <loc>{url}</loc>", f"    <lastmod>{heute}</lastmod>",
                      f'    <xhtml:link rel="alternate" hreflang="de" href="{de_url}"/>',
                      f'    <xhtml:link rel="alternate" hreflang="en" href="{en_url}"/>',
                      f'    <xhtml:link rel="alternate" hreflang="x-default" href="{de_url}"/>', "  </url>"]
            sm = sm.replace("</urlset>", NL.join(zeilen) + NL + "</urlset>")
    wr("sitemap-seiten.xml", sm)
    n = 0
    for p in sorted(R.rglob("*.html")):
        rel = p.relative_to(R).as_posix()
        if ".git" in p.parts or rel.startswith(("module/", "en/modules/")):
            continue
        t = p.read_text(encoding="utf-8")
        en = rel.startswith("en/")
        feat = "features.html" if en else "funktionen.html"
        name = "Features" if en else "Funktionen"
        ziel = "modules/" if en else "module/"
        pat = re.compile(r'<li><a href="([^"]*)' + re.escape(feat) + '">' + name + "</a></li>")
        treffer = list(pat.finditer(t))
        if not treffer or f'{ziel}">' in t[treffer[-1].end():treffer[-1].end() + 200]:
            continue
        m = treffer[-1]
        neu = f'<li><a href="{m.group(1)}{ziel}">{"Modules" if en else "Module"}</a></li>'
        wr(rel, t[:m.end()] + neu + t[m.end():])
        n += 1
    for rel, en in (("funktionen.html", False), ("en/features.html", True)):
        t = rd(rel)
        j = t.index('<li><a href="docs/">')
        k = t.index("</li>", j) + len("</li>")
        zeile = ('<li><a href="modules/">Modules: what ships with Deck and how to build your own</a></li>' if en
                 else '<li><a href="module/">Module: was Deck mitbringt und wie du eigene baust</a></li>')
        if zeile not in t:
            wr(rel, t[:k] + NL + "      " + zeile + t[k:])
    print("Seiten erzeugt, Fusszeilen-Verweise:", n)


main()
