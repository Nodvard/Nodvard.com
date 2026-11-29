"""Übernimmt erfolgreiche Echttests für dieselben Installer-Prüfsummen."""

import argparse
import sys
from datetime import date
from pathlib import Path

from echttest_daten import http_ok
from katalog_daten import WURZEL, atomar_schreiben, installer, katalog_text, lesen, sha256, skripte


def aktualisieren(wurzel, ergebnis):
    if ergebnis.get("schema") != 1 or not isinstance(ergebnis.get("apps"), list):
        raise ValueError("Unbekanntes Echttest-Format")
    pfad = wurzel / "scripts/katalog.json"
    katalog = lesen(pfad)
    lokal = {e["id"]: e for e in skripte(katalog) if installer(e)}
    lib_hash = sha256((wurzel / "scripts/lib/lxc.sh").read_bytes())
    aktualisiert, uebersprungen = [], []
    for test in ergebnis["apps"]:
        if (test.get("bestanden") is not True or test.get("status") != "ok"
                or type(test.get("install_rc")) is not int or test["install_rc"] != 0
                or test.get("neustart") is not True or test.get("aufgeraeumt") is not True):
            continue
        app = test["id"]
        eintrag = lokal.get(app)
        protokoll = test.get("protokoll", "http")
        if protokoll == "tcp":
            if test.get("tcp") is not True or test.get("tcp_nach_neustart") is not True:
                continue
        elif protokoll not in {"http", "https"} or not (http_ok(test.get("http")) and http_ok(test.get("http_nach_neustart"))):
            continue
        if (not eintrag or test.get("sha256") != eintrag["sha256"]
                or protokoll != eintrag["echttest"].get("protokoll", "http")
                or eintrag["sha256"] != sha256((wurzel / installer(eintrag)).read_bytes())
                or test.get("lib_sha256") != lib_hash or eintrag["lib_sha256"] != lib_hash):
            uebersprungen.append(app)
            continue
        datum = date.fromisoformat(test["datum"]).isoformat()
        if not eintrag["getestet"] or datum > eintrag["getestet"]:
            eintrag["getestet"] = datum
            aktualisiert.append(app)
    if aktualisiert:
        atomar_schreiben(pfad, katalog_text(katalog))
    return aktualisiert, uebersprungen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ergebnis", type=Path)
    args = parser.parse_args()
    try:
        aktualisiert, uebersprungen = aktualisieren(WURZEL, lesen(args.ergebnis))
    except (KeyError, OSError, TypeError, ValueError) as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
        return 1
    print(f"{len(aktualisiert)} Testdaten aktualisiert.")
    for app in uebersprungen:
        print(f"{app}: Echttest passt nicht zum aktuellen Installer.", file=sys.stderr)
    return int(bool(uebersprungen))


if __name__ == "__main__":
    sys.exit(main())
