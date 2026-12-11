"""Setzt lastmod in den Sitemaps auf das Datum des letzten Commits der jeweiligen Seite.

Aufruf im Repository-Ordner: python -B tools/sitemap_lastmod.py
Die Seite einer Adresse ist ihre Datei im Repository. Das Datum stammt aus
git log -1 --format=%cs -- <datei>. Nach dem Einchecken noch einmal ausführen und die
Sitemaps nachchecken, denn ein Commit kennt sein eigenes Datum erst danach.
"""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://nodvard.com/"
TEILE = ("sitemap-seiten.xml", "sitemap-ratgeber.xml", "sitemap-scripts.xml")


def datei_zu_url(url):
    pfad = url.removeprefix(ORIGIN)
    return pfad + "index.html" if pfad == "" or pfad.endswith("/") else pfad


def commit_datum(pfad, wurzel=ROOT):
    ergebnis = subprocess.run(["git", "log", "-1", "--format=%cs", "--", pfad], cwd=wurzel,
                              capture_output=True, text=True, check=False)
    return ergebnis.stdout.strip()


def aktualisieren(wurzel=ROOT):
    letzte = {}
    for name in TEILE:
        datei = wurzel / name
        text = datei.read_text(encoding="utf-8")

        def ersetzen(match):
            block = match[0]
            url = re.search(r"<loc>(.*?)</loc>", block).group(1)
            datum = commit_datum(datei_zu_url(url), wurzel)
            if not datum:
                return block
            if "<lastmod>" in block:
                block = re.sub(r"<lastmod>.*?</lastmod>", f"<lastmod>{datum}</lastmod>", block)
            else:
                block = block.replace("</loc>", f"</loc>\n    <lastmod>{datum}</lastmod>", 1)
            letzte.setdefault(name, []).append(datum)
            return block

        neu = re.sub(r"<url>.*?</url>", ersetzen, text, flags=re.S)
        if neu != text:
            datei.write_text(neu, encoding="utf-8", newline="\n")
    index = wurzel / "sitemap.xml"
    text = index.read_text(encoding="utf-8")
    for name, daten in letzte.items():
        text = re.sub(r"(<loc>" + re.escape(ORIGIN + name) + r"</loc>\s*<lastmod>).*?(</lastmod>)",
                      lambda m: m[1] + max(daten) + m[2], text)
    index.write_text(text, encoding="utf-8", newline="\n")
    return {name: len(daten) for name, daten in letzte.items()}


if __name__ == "__main__":
    print(aktualisieren())
