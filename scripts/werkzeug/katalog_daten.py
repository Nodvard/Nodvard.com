"""Gemeinsame Katalogfunktionen für die Werkzeuge."""

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[2]
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def lesen(pfad):
    return json.loads(pfad.read_text(encoding="utf-8"))


def skripte(katalog):
    """Unterstützt auch Katalogdateien im bisherigen Listenformat."""
    return katalog["skripte"] if isinstance(katalog, dict) else katalog


def sha256(daten):
    return hashlib.sha256(daten).hexdigest()


def installer(eintrag):
    """Gibt nur Pfade der in diesem Repo gepflegten Installer zurück."""
    app = eintrag["id"]
    if not ID.fullmatch(app):
        raise ValueError(f"Ungültige App-ID {app!r}")
    pfad = f"scripts/ct/{app}.sh"
    if eintrag["skript"] == f"/{pfad}":
        return Path(pfad)
    if eintrag["skript"].startswith("/scripts/ct/"):
        raise ValueError(f"{app}: Skriptpfad passt nicht zur ID")
    return None


def katalog_text(katalog):
    text = json.dumps(katalog, indent=2, ensure_ascii=False)
    # Die kompakten Port- und Ressourcengruppen des Katalogs beibehalten.
    return re.sub(
        r'\{\n +("(?:port|cores)": [^{}\[\]\n]+,\n(?: *[^{}\[\]\s][^{}\[\]\n]*\n)+?) +\}',
        lambda match: "{ " + " ".join(line.strip() for line in match[1].splitlines()) + " }",
        text,
    ) + "\n"


def atomar_schreiben(pfad, text):
    """Ersetzt eine Ausgabe erst, wenn ihr neuer Inhalt fertig ist."""
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=pfad.parent, delete=False
    ) as datei:
        temp = Path(datei.name)
        try:
            datei.write(text)
            datei.close()
            os.replace(temp, pfad)
        finally:
            temp.unlink(missing_ok=True)
