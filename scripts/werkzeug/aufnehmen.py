"""Übernimmt zur lokalen Installer-Version passende Echttests in den Katalog."""

import argparse
import os
import re
import tempfile
from datetime import date, datetime
from pathlib import Path

from echttest_daten import http_ok
from katalog_daten import WURZEL, atomar_schreiben, installer, katalog_text, lesen, sha256, skripte

MESSWERTE = ("ram_mib_leerlauf", "platte_mib", "container_anzahl", "lxc_anzahl", "sek_bis_bereit", "sek_nach_neustart")


def bestanden(test, protokoll):
    if (test.get("status") != "ok" or type(test.get("install_rc")) is not int or test["install_rc"] != 0
            or test.get("neustart") is not True or test.get("aufgeraeumt") is not True):
        return False
    if protokoll == "tcp":
        return test.get("tcp") is True and test.get("tcp_nach_neustart") is True
    return protokoll in {"http", "https"} and http_ok(test.get("http")) and http_ok(test.get("http_nach_neustart"))


def webp_groesse(daten):
    def zahl(wert):
        return int.from_bytes(wert, "little")

    if (len(daten) < 30 or daten[:4] != b"RIFF" or daten[8:12] != b"WEBP"
            or zahl(daten[4:8]) != len(daten) - 8 or zahl(daten[16:20]) > len(daten) - 20):
        return None
    art, kopf = daten[12:16], daten[20:30]
    if art == b"VP8 " and kopf[3:6] == b"\x9d\x01\x2a":
        return zahl(kopf[6:8]) & 0x3fff, zahl(kopf[8:10]) & 0x3fff
    if art == b"VP8L" and kopf[0] == 0x2f:
        bits = zahl(kopf[1:5])
        return (bits & 0x3fff) + 1, (bits >> 14 & 0x3fff) + 1
    if art == b"VP8X":
        return zahl(kopf[4:7]) + 1, zahl(kopf[7:10]) + 1
    return None


def bild_lesen(test, lauf):
    name = test["id"] + ".webp"
    if lauf is None or test.get("bild") != name:
        raise ValueError(f"{test['id']}: Kein passendes Echttest-Bild vorhanden.")
    pfad = lauf / name
    if pfad.is_symlink() or not pfad.is_file() or pfad.stat().st_size > 8_000_000:
        raise ValueError(f"{name}: Ungültige Bilddatei.")
    daten = pfad.read_bytes()
    if sha256(daten) != test.get("bild_sha256") or webp_groesse(daten) != (1280, 800):
        raise ValueError(f"{name}: WebP-Größe oder SHA-256 stimmt nicht.")
    return daten


def bild_schreiben(pfad, daten):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=pfad.parent, delete=False) as datei:
        temp = Path(datei.name)
        try:
            datei.write(daten)
            datei.close()
            temp.chmod(0o644)
            os.replace(temp, pfad)
        finally:
            temp.unlink(missing_ok=True)


def aktualisieren(wurzel, ergebnis, lauf=None, freigaben=()):
    if ergebnis.get("schema") != 1 or not isinstance(ergebnis.get("apps"), list):
        raise ValueError("Unbekanntes Echttest-Format")
    pfad = wurzel / "scripts/katalog.json"
    katalog = lesen(pfad)
    lokal = {e["id"]: e for e in skripte(katalog) if installer(e)}
    lib_hash = sha256((wurzel / "scripts/lib/lxc.sh").read_bytes())
    aktualisiert, uebersprungen, bilder = [], [], {}
    offen = set(freigaben)
    for test in ergebnis["apps"]:
        ok = test.get("bestanden")
        protokoll = test.get("protokoll", "http")
        zeitpunkt = test.get("zeitpunkt")
        if ok is True:
            if not bestanden(test, protokoll):
                continue
        elif ok is not False or not zeitpunkt or test.get("status") == "ok":
            continue
        app = test["id"]
        eintrag = lokal.get(app)
        if (not eintrag or test.get("sha256") != eintrag["sha256"]
                or protokoll != eintrag["echttest"].get("protokoll", "http")
                or eintrag["sha256"] != sha256((wurzel / installer(eintrag)).read_bytes())
                or test.get("lib_sha256") != lib_hash or eintrag["lib_sha256"] != lib_hash
                or (zeitpunkt and test.get("version") != eintrag["version"])):
            uebersprungen.append(app)
            continue

        vorher = eintrag.copy()
        datum = date.fromisoformat(test["datum"]).isoformat()
        if ok and datum > (eintrag.get("getestet") or ""):
            eintrag["getestet"] = datum
        if zeitpunkt:
            zeit = datetime.fromisoformat(zeitpunkt)
            if zeit.utcoffset() is None or zeit.utcoffset().total_seconds() != 0 or zeit.date().isoformat() != datum:
                raise ValueError(f"{app}: Testzeitpunkt muss zum UTC-Testdatum passen.")
            zeitpunkt = zeit.isoformat(timespec="seconds")
            historie = {e["zeitpunkt"]: e for e in eintrag.get("testverlauf", [])}
            historie[zeitpunkt] = dict(zeitpunkt=zeitpunkt, datum=datum, version=test["version"], bestanden=ok)
            eintrag["testverlauf"] = [historie[k] for k in sorted(historie, reverse=True)[:8]]

            pve = test.get("test_proxmox")
            werte = {k: test.get(k) for k in MESSWERTE}
            alt = eintrag.get("messung", {})
            if (ok and isinstance(pve, str) and re.fullmatch(r"\d+(?:\.\d+)+", pve)
                    and all(type(v) is int and v >= 0 for v in werte.values())
                    and all(werte[k] > 0 for k in ("ram_mib_leerlauf", "platte_mib", "container_anzahl", "lxc_anzahl"))):
                messung = alt.copy()
                if zeitpunkt >= alt.get("zeitpunkt", ""):
                    messung.update(werte, datum=datum, zeitpunkt=zeitpunkt, version=test["version"], test_proxmox=pve)
                if app in offen:
                    if protokoll == "tcp" or eintrag["echttest"].get("bild_pfad") is False:
                        raise ValueError(f"{app}: Für diesen Dienst sind keine Bilder vorgesehen.")
                    if zeitpunkt < messung.get("bild_zeitpunkt", ""):
                        raise ValueError(f"{app}: Es gibt bereits ein neueres freigegebenes Bild.")
                    ziel = f"assets/scripts/bilder/{app}.webp"
                    bilder[wurzel / ziel] = bild_lesen(test, lauf)
                    messung.update(bild="/" + ziel, bild_sha256=test["bild_sha256"], bild_datum=datum, bild_zeitpunkt=zeitpunkt)
                    offen.remove(app)
                eintrag["messung"] = messung
        if eintrag != vorher:
            aktualisiert.append(app)

    if offen:
        raise ValueError("Kein passender bestandener Echttest für die Bildfreigabe: " + ", ".join(sorted(offen)))
    for ziel, daten in bilder.items():
        bild_schreiben(ziel, daten)
    if aktualisiert:
        atomar_schreiben(pfad, katalog_text(katalog))
    return aktualisiert, uebersprungen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ergebnis", type=Path)
    parser.add_argument("--bild-freigeben", action="append", default=[], metavar="APP",
                        help="Geprüftes Bild ohne Daten, Zugangsdaten und Heimnetz-Adressen übernehmen. Wiederholbar.")
    args = parser.parse_args()
    try:
        aktualisiert, uebersprungen = aktualisieren(WURZEL, lesen(args.ergebnis), args.ergebnis.parent,
                                                   args.bild_freigeben)
    except (KeyError, OSError, TypeError, ValueError) as fehler:
        parser.exit(1, f"Fehler: {fehler}\n")
    print(f"{len(aktualisiert)} Testdaten aktualisiert.")
    for app in uebersprungen:
        print(f"{app}: Echttest passt nicht zum aktuellen Installer.")
    return int(bool(uebersprungen))


if __name__ == "__main__":
    raise SystemExit(main())
