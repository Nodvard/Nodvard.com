"""Validiert den Echttest-Plan und schreibt das Ergebnis für die Shell."""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from katalog_daten import WURZEL, atomar_schreiben, installer, lesen, sha256


def plan_erstellen(wurzel, lauf, ids):
    katalog = lesen(wurzel / "scripts/katalog.json")
    lokal = {}
    for eintrag in katalog:
        if installer(eintrag):
            app = eintrag["id"]
            if app in lokal:
                raise ValueError(f"Doppelte App-ID {app}")
            lokal[app] = eintrag
    if len(ids) != len(set(ids)):
        raise ValueError("Doppelte App-ID in der Auswahl")
    unbekannt = set(ids) - lokal.keys()
    if unbekannt:
        raise ValueError("Keine lokalen Installer für " + ", ".join(sorted(unbekannt)))
    auswahl = ids or list(lokal)
    if not auswahl:
        raise ValueError("Keine lokalen Installer vorhanden")

    kopien = lauf / "installer"
    kopien.mkdir()
    lib = (wurzel / "scripts/lib/lxc.sh").read_bytes()
    lib_hash = sha256(lib)
    (kopien / "lxc.sh").write_bytes(lib)
    zeilen = []
    for app in auswahl:
        eintrag = lokal[app]
        daten = (wurzel / installer(eintrag)).read_bytes()
        skript_hash = sha256(daten)
        if skript_hash != eintrag["sha256"] or lib_hash != eintrag["lib_sha256"]:
            raise ValueError(f"{app}: Prüfsumme passt nicht zum Katalog")
        test = eintrag["echttest"]
        port, pfad = test["port"], test["pfad"]
        ziel = test.get("ziel", "eth0")
        if (type(port) is not int or not 0 < port < 65536
                or not any(p["port"] == port and p["protokoll"] == "tcp" for p in eintrag["ports"])
                or not re.fullmatch(r"/[A-Za-z0-9._~/-]*", pfad)
                or ziel not in {"eth0", "loopback"}):
            raise ValueError(f"{app}: Ungültiger HTTP-Test im Katalog")
        vorgaben = [eintrag["vorgaben"][k] for k in ("cores", "memory", "disk")]
        if any(type(wert) is not int or wert < 1 for wert in vorgaben):
            raise ValueError(f"{app}: Ungültige Ressourcenvorgaben")
        (kopien / f"{app}.sh").write_bytes(daten)
        werte = (app, *vorgaben, port, pfad, ziel, skript_hash, lib_hash)
        zeilen.append("\t".join(map(str, werte)))
    (lauf / "plan.tsv").write_text("\n".join(zeilen) + "\n", encoding="utf-8")


def http_ok(code):
    return type(code) is int and (200 <= code < 400 or code == 401)


def ergebnis_speichern(lauf, ct, zeile):
    pfad = lauf / "ergebnis.json"
    ergebnis = lesen(pfad) if pfad.exists() else {"schema": 1, "ctid": ct, "apps": []}
    app, script, lib, rc, vorher, nachher, reboot, cleanup, dauer, status = zeile
    eintrag = {
        "id": app,
        "datum": datetime.now(timezone.utc).date().isoformat(),
        "sha256": script,
        "lib_sha256": lib,
        "install_rc": int(rc),
        "http": int(vorher),
        "http_nach_neustart": int(nachher),
        "neustart": reboot == "1",
        "aufgeraeumt": cleanup == "1",
        "dauer_sekunden": int(dauer),
        "status": status,
        "bestanden": status == "ok",
    }
    ergebnis["apps"].append(eintrag)
    atomar_schreiben(pfad, json.dumps(ergebnis, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="befehl", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("lauf", type=Path)
    plan.add_argument("ids", nargs="*")
    ergebnis = sub.add_parser("ergebnis")
    ergebnis.add_argument("lauf", type=Path)
    ergebnis.add_argument("ct", type=int)
    ergebnis.add_argument("werte", nargs=10)
    args = parser.parse_args()
    try:
        if args.befehl == "plan":
            plan_erstellen(WURZEL, args.lauf, args.ids)
        else:
            ergebnis_speichern(args.lauf, args.ct, args.werte)
    except (KeyError, OSError, TypeError, ValueError) as fehler:
        parser.exit(1, f"Fehler: {fehler}\n")


if __name__ == "__main__":
    main()
