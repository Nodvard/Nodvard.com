"""Datenformat für den Release-Review und den Offline-Signierer."""

import json
import re
import time


ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SHA256 = re.compile(r"[0-9a-f]{64}")
IMAGE = re.compile(r"[a-z0-9][a-z0-9._/-]*:[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}@sha256:[0-9a-f]{64}")


def eindeutig(paare):
    daten = dict(paare)
    if len(daten) != len(paare):
        raise ValueError("Doppelte JSON-Felder.")
    return daten


def zeitraum(issued, expires, *, toleranz=0):
    jetzt = time.time()
    if (type(issued) is not int or type(expires) is not int or not 0 < issued <= jetzt + toleranz
            or not 0 < expires - issued <= 30 * 86400 or expires <= jetzt):
        raise ValueError("Ungültiger Freigabezeitraum. Die maximale Laufzeit beträgt 30 Tage.")


def textwert(wert):
    return isinstance(wert, str) and 0 < len(wert.strip()) <= 500 and wert.isprintable()


def nachweise_pruefen(nachweise, images):
    if not isinstance(nachweise, dict) or set(nachweise) != images:
        raise ValueError("Für jedes Laufzeit-Image muss genau ein Herkunftsnachweis vorliegen.")
    for info in nachweise.values():
        if not isinstance(info, dict):
            raise ValueError("Ungültiger Image-Nachweis.")
        if set(info) == {"identity", "issuer"} and all(map(textwert, info.values())):
            continue
        if set(info) == {"ausnahme"} and textwert(info["ausnahme"]):
            continue
        raise ValueError("Jeder Image-Nachweis braucht Herausgeber und Issuer oder eine dokumentierte Ausnahme.")


def manifest_lesen(roh):
    daten = json.loads(roh, object_pairs_hook=eindeutig)
    if not isinstance(daten, dict) or set(daten) != {
        "schema", "release", "issued", "expires", "lxc_sha256", "entries", "image_nachweise",
    }:
        raise ValueError("Unvollständiges Release-Manifest.")
    if daten["schema"] != 2 or type(daten["release"]) is not int or not 1 <= daten["release"] <= 999999999:
        raise ValueError("Ungültige Release-Nummer oder ungültiges Schema.")
    zeitraum(daten["issued"], daten["expires"])
    if not SHA256.fullmatch(daten["lxc_sha256"]) or not isinstance(daten["entries"], dict) or not daten["entries"]:
        raise ValueError("Fehlende Bibliotheks-Prüfsumme oder fehlende Einträge.")
    images = set()
    for sid, entry in daten["entries"].items():
        if (not ID.fullmatch(sid) or not isinstance(entry, dict) or set(entry) != {"kind", "sha256", "images"}
                or entry["kind"] not in ("lxc", "compose") or not SHA256.fullmatch(entry["sha256"])
                or not isinstance(entry["images"], dict) or not entry["images"]):
            raise ValueError(f"Ungültiger Release-Eintrag: {sid}")
        for pin in entry["images"].values():
            if not IMAGE.fullmatch(pin):
                raise ValueError(f"Ungültiges Laufzeit-Image: {sid}")
            images.add(pin)
    nachweise_pruefen(daten["image_nachweise"], images)
    return daten
