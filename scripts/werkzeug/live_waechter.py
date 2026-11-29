"""Vergleicht ausgelieferte Befehle und Releases mit einem freigegebenen Git-Stand."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urljoin, urlsplit
from urllib.request import Request

from einreichung_pruefen import eindeutig
from katalog_daten import WURZEL, sha256
from manifest_daten import MANIFEST, SIGNATUR
from versionen_pruefen import OPENER

sys.path.insert(0, str(WURZEL / "tools"))
from scripts_freigabe import COMMIT, signatur_pruefen


WEB = "https://nodvard.com/"
RAW = "https://raw.githubusercontent.com/Nodvard/Nodvard.com/"


def git(wurzel, *args):
    return subprocess.run(["git", *args], cwd=wurzel, check=True, stdout=subprocess.PIPE,
                          timeout=30).stdout


def laden(url):
    with OPENER.open(Request(url, headers={"User-Agent": "Nodvard-Scripts-Waechter/1",
                                          "Cache-Control": "no-cache"}), timeout=20) as response:
        daten = response.read(2_000_001)
    if len(daten) > 2_000_000:
        raise ValueError("Antwort zu groß.")
    return daten


def dateien(wurzel, stand):
    namen = git(wurzel, "ls-tree", "-r", "--name-only", stand, "--", "scripts", "en/scripts", "assets")
    return [pfad for pfad in namen.decode().splitlines()
            if re.fullmatch(r"(?:en/)?scripts/(?:.+\.html|index-data\.js|katalog\.json|start\.sh)", pfad)
            or re.fullmatch(r"assets/[^/]+\.js", pfad)]


def pruefen(wurzel, stand, schluessel=None, abruf=laden):
    probleme = []
    pfade = dateien(wurzel, stand)
    if not {"scripts/generator.html", "en/scripts/generator.html", "assets/scripts.js"} <= set(pfade):
        raise ValueError("Im freigegebenen Stand fehlen die Generator-Dateien.")
    erwartet = {pfad: git(wurzel, "show", f"{stand}:{pfad}") for pfad in pfade}
    urls = {pfad: pfad for pfad in pfade}
    for pfad, roh in erwartet.items():
        if pfad.endswith("/index.html"):
            urls[pfad.removesuffix("index.html")] = pfad
        if pfad.endswith(".html"):
            for src in re.findall(rb'<script\b[^>]*\bsrc="([^"]+)"', roh):
                teile = urlsplit(urljoin(WEB + pfad, src.decode("utf-8")))
                ziel = teile.path.lstrip("/")
                if teile.netloc == urlsplit(WEB).netloc and ziel in erwartet and teile.query:
                    urls[f"{ziel}?{teile.query}"] = ziel
    for url, pfad in sorted(urls.items()):
        try:
            if abruf(WEB + url) != erwartet[pfad]:
                probleme.append(f"Website weicht ab: {url}")
        except (OSError, ValueError) as fehler:
            probleme.append(f"Website nicht prüfbar: {url}: {fehler}")

    release = json.loads(git(wurzel, "show", f"{stand}:scripts/freigabe.json"))["commit"]
    if release is None:
        return probleme
    if not COMMIT.fullmatch(release) or not schluessel:
        raise ValueError("Für das Release wird ein unabhängig bezogener öffentlicher Schlüssel benötigt.")
    base = RAW + release + "/"
    manifest = abruf(base + MANIFEST.as_posix())
    signatur = abruf(base + SIGNATUR.as_posix())
    signatur_pruefen(manifest, signatur, schluessel.read_bytes())
    if manifest != git(wurzel, "show", f"{release}:{MANIFEST.as_posix()}"):
        probleme.append("Ausgeliefertes Manifest weicht von der freigegebenen Datei ab.")
    daten = json.loads(manifest, object_pairs_hook=eindeutig)
    if daten["expires"] <= time.time():
        probleme.append("Das ausgelieferte Release ist abgelaufen.")
    datei_hashes = {"scripts/lib/lxc.sh": daten["lxc_sha256"]}
    for sid, entry in daten["entries"].items():
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", sid):
            raise ValueError("Ungültige ID im Release-Manifest.")
        unterordner, endung = {"lxc": ("ct", "sh"), "compose": ("release", "yml")}[entry["kind"]]
        datei_hashes[f"scripts/{unterordner}/{sid}.{endung}"] = entry["sha256"]
    for pfad, soll in datei_hashes.items():
        try:
            if sha256(abruf(base + pfad)) != soll:
                probleme.append(f"Release-Datei weicht ab: {pfad}")
        except (OSError, ValueError) as fehler:
            probleme.append(f"Release-Datei nicht prüfbar: {pfad}: {fehler}")
    return probleme


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-stand", required=True, help="Freigegebener vollständiger Website-Commit")
    parser.add_argument("--schluessel", type=Path, help="Unabhängig bezogener öffentlicher PEM-Schlüssel")
    args = parser.parse_args()
    if not COMMIT.fullmatch(args.web_stand):
        parser.error("--web-stand muss eine vollständige Commit-ID sein.")
    try:
        probleme = pruefen(WURZEL, args.web_stand, args.schluessel)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as fehler:
        parser.exit(1, f"Fehler: {fehler}\n")
    if probleme:
        parser.exit(1, "\n".join(probleme) + "\n")
    print("Ausgelieferte Website und konfigurierte Release-Dateien stimmen überein.")


if __name__ == "__main__":
    main()
