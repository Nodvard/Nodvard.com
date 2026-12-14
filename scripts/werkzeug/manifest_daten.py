"""Erzeugt ein Release-Manifest aus geprüften Dateien und deren Laufzeit-Images."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time

from compose_daten import einreichung_compose, lade_compose, laufzeit_images
from einreichung_pruefen import KATALOG, kandidaten_pruefen, lesen, repo_datei
from freigabe_format import zeitraum
from image_herkunft import image_nachweise
from katalog_daten import WURZEL, atomar_schreiben, sha256, skripte


MANIFEST = Path("scripts/manifest.json")
SIGNATUR = Path("scripts/manifest.json.sig")
EXTERNE_COMPOSE = {"deck-compose", "dock-compose"}


def manifest(wurzel, release, expires, basis=None, *, issued=None, herkunft=None):
    if type(release) is not int or not 1 <= release <= 999999999:
        raise ValueError("Release muss eine positive Nummer mit höchstens neun Stellen sein.")
    issued = int(time.time()) if issued is None else issued
    zeitraum(issued, expires)
    katalog, lib_hash, images = kandidaten_pruefen(wurzel, basis)
    entries = {}
    for sid, eintrag in katalog.items():
        if eintrag.get("getestet") or eintrag.get("veroeffentlicht") is True:
            entries[sid] = dict(kind="lxc", sha256=eintrag["sha256"],
                                images=images[sid])
    extern = {e["id"]: e for e in skripte(lesen(repo_datei(wurzel, KATALOG)))}
    for sid in sorted(EXTERNE_COMPOSE & extern.keys()):
        path = repo_datei(wurzel, Path(f"scripts/release/{sid}.yml"))
        if not path.is_file():
            continue
        roh = path.read_bytes()
        normalisiert, env = einreichung_compose(roh.decode("utf-8"), sid)
        if env or normalisiert.encode("utf-8") != roh:
            raise ValueError(f"{sid}: Die Release-Datei muss normalisiert sein und allein lauffähig sein.")
        entries[sid] = dict(kind="compose", sha256=sha256(roh),
                            images=laufzeit_images(lade_compose(normalisiert)))
    if not entries:
        raise ValueError("Das Manifest enthält keine freigabefähigen Einträge.")
    pins = {pin for entry in entries.values() for pin in entry["images"].values()}
    return dict(schema=2, release=release, issued=issued, expires=expires, lxc_sha256=lib_hash,
                entries=entries, image_nachweise=image_nachweise(pins, herkunft or {}))


def manifest_text(daten):
    return json.dumps(daten, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kandidat", type=Path, default=WURZEL)
    parser.add_argument("--basis", type=Path, default=WURZEL)
    parser.add_argument("--release", type=int, required=True)
    parser.add_argument("--ablauf", required=True, metavar="JJJJ-MM-TTTHH:MM:SSZ")
    parser.add_argument("--herkunft", required=True, type=Path, help="Unabhängig freigegebene Image-Richtlinie")
    parser.add_argument("--ausgabe", type=Path, required=True)
    args = parser.parse_args()
    try:
        expires = datetime.strptime(args.ablauf, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        daten = manifest(args.kandidat.resolve(), args.release, int(expires.timestamp()), args.basis.resolve(),
                         herkunft=lesen(args.herkunft))
        atomar_schreiben(args.ausgabe, manifest_text(daten))
        print(f"{len(daten['entries'])} Einträge im Manifest.")
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as fehler:
        parser.exit(1, f"Fehler: {fehler}\n")


if __name__ == "__main__":
    main()
