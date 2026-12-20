"""Trägt die Inhaltsbilder jeder Seite als <image:image> in die Teil-Sitemaps ein.

Aufruf im Repository-Ordner: python -B tools/sitemap_bilder.py
Mit --pruefen wird nichts geschrieben; der Aufruf endet mit Fehler, wenn eine Sitemap nicht
zu den Seiten passt oder ein Bild keinen Bildtext hat.

Als Inhaltsbild zählt jedes <img> einer Seite, dessen Datei unter assets/img/ liegt und ein
Foto- oder Screenshot-Format hat. Logos, Favicons, SVG-Symbole und Partner-Logos liegen an
anderen Orten und kommen nicht in die Sitemap. Ein Bild ohne Bildtext (alt) wird nicht
eingetragen und gemeldet. Vorhandene Einträge werden bei jedem Lauf neu aus der Seite gebaut.
"""

import sys
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import unquote, urljoin, urlsplit
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sitemap_lastmod import ORIGIN, TEILE, datei_zu_url  # noqa: E402

BILD_NAMENSRAUM = "http://www.google.com/schemas/sitemap-image/1.1"
BILD_ORDNER = "assets/img/"
BILD_ENDUNGEN = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}
BILD_BLOCK = re.compile(r"\n[ \t]*<image:image>.*?</image:image>", re.S)


class Bilder(HTMLParser):
    """Sammelt die <img>-Elemente einer Seite in der Reihenfolge des Auftretens."""

    def __init__(self):
        super().__init__()
        self.bilder = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "img" and attrs.get("src"):
            self.bilder.append((attrs["src"], (attrs.get("alt") or "").strip()))


def ist_inhaltsbild(url):
    teile = urlsplit(url)
    pfad = unquote(teile.path).lstrip("/")
    return (teile.netloc == urlsplit(ORIGIN).netloc and pfad.startswith(BILD_ORDNER)
            and Path(pfad).suffix.lower() in BILD_ENDUNGEN)


def seitenbilder(url, wurzel=ROOT):
    """Bild-Adressen der Seite und die Adressen ohne Bildtext."""
    datei = wurzel / datei_zu_url(url)
    if not datei.is_file():
        return [], []
    seite = Bilder()
    seite.feed(datei.read_text(encoding="utf-8"))
    seite.close()
    gefunden, ohne_text = [], []
    for src, alt in seite.bilder:
        adresse = urljoin(url, src)
        if not ist_inhaltsbild(adresse):
            continue
        if not alt:
            ohne_text.append(adresse)
        elif adresse not in gefunden:
            gefunden.append(adresse)
    return gefunden, ohne_text


def bilder_eintragen(text, wurzel=ROOT):
    """Setzt die Bild-Einträge in den Text einer Teil-Sitemap, gibt Text und Probleme zurück."""
    probleme = []

    def ersetzen(treffer):
        block = BILD_BLOCK.sub("", treffer[0])
        adresse = re.search(r"<loc>(.*?)</loc>", block)
        if adresse is None:
            return block
        url = adresse[1]
        bilder, ohne_text = seitenbilder(url, wurzel)
        probleme.extend(f"{url}: Bild ohne Bildtext ({bild})" for bild in ohne_text)
        if not bilder:
            return block
        ende = block.rindex("</url>")
        eintraege = "".join(
            f"\n    <image:image>\n      <image:loc>{escape(bild)}</image:loc>\n    </image:image>"
            for bild in bilder)
        return block[:ende].rstrip() + eintraege + "\n  " + block[ende:]

    neu = re.sub(r"<url>.*?</url>", ersetzen, text, flags=re.S)
    kopf = re.search(r"<urlset[^>]*>", neu)
    if "<image:image>" in neu and kopf and "xmlns:image=" not in kopf[0]:
        deklaration = f' xmlns:image="{BILD_NAMENSRAUM}"'
        neu = neu.replace(kopf[0], kopf[0][:-1] + deklaration + ">", 1)
    return neu, probleme


def aktualisieren(wurzel=ROOT, schreiben=True):
    """Bearbeitet alle Teil-Sitemaps, gibt Bildzahlen je Datei, Abweichungen und Probleme zurück."""
    anzahl, abweichend, probleme = {}, [], []
    for name in TEILE:
        datei = wurzel / name
        text = datei.read_text(encoding="utf-8")
        neu, offen = bilder_eintragen(text, wurzel)
        probleme.extend(offen)
        anzahl[name] = neu.count("<image:image>")
        if neu != text:
            abweichend.append(name)
            if schreiben:
                datei.write_text(neu, encoding="utf-8", newline="\n")
    return anzahl, abweichend, probleme


def main(argumente):
    nur_pruefen = "--pruefen" in argumente
    anzahl, abweichend, probleme = aktualisieren(schreiben=not nur_pruefen)
    for problem in probleme:
        print(problem)
    for name in abweichend:
        print(f"{name}: " + ("passt nicht zu den Seiten, python -B tools/sitemap_bilder.py ausführen"
                             if nur_pruefen else "aktualisiert"))
    print(", ".join(f"{name}: {zahl} Bilder" for name, zahl in anzahl.items()))
    return bool(probleme or (nur_pruefen and abweichend))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
