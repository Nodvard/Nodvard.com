"""Erzeugt und prüft Installer aus deklarativen Einreichungen."""

import argparse
import json
from pathlib import Path
import re
import shlex
import sys

from compose_daten import einreichung_compose, lade_compose, laufzeit_images
from katalog_daten import WURZEL, atomar_schreiben, installer, sha256, skripte

sys.path.insert(0, str(WURZEL / "tools"))
from scripts_daten import katalogschema


VORLAGE = Path(__file__).with_name("installer.sh.in")
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
HEX = re.compile(r"[0-9a-f]{64}")
LIB = Path("scripts/lib/lxc.sh")
KATALOG = Path("scripts/katalog.json")
COMPOSE = re.compile(r"^app_compose=\$\(cat <<'?([A-Z_]+)'?\n(.*?)^\1\n\)$", re.M | re.S)
PIN_ZEILE = re.compile(r"^(    image: )[^\s]+$", re.M)


def repo_datei(wurzel, pfad):
    datei = wurzel / pfad
    if datei.resolve() != wurzel.resolve() / pfad or datei.is_symlink():
        raise ValueError(f"{pfad}: Symbolische Links sind unzulässig.")
    return datei


def eindeutig(paarliste):
    daten = dict(paarliste)
    if len(daten) != len(paarliste):
        raise ValueError("Doppelte JSON-Felder.")
    return daten


def lesen(pfad):
    return json.loads(pfad.read_text(encoding="utf-8"), object_pairs_hook=eindeutig)


def installer_erzeugen(sid, daten, bibliothek):
    if not ID.fullmatch(sid) or not HEX.fullmatch(bibliothek):
        raise ValueError("Ungültige ID oder Bibliotheks-Prüfsumme.")
    pflicht = {"name", "cores", "memory", "disk", "port", "first_step", "compose"}
    if not isinstance(daten, dict) or set(daten) != pflicht:
        raise ValueError("Deklaration braucht name, cores, memory, disk, port, first_step und compose.")
    optionen = {"app_id": sid}
    for key, maxwert in (("cores", 256), ("memory", 1048576), ("disk", 65536), ("port", 65535)):
        wert = daten[key]
        if type(wert) is not int or not (0 if key == "port" else 1) <= wert <= maxwert:
            raise ValueError(f"Ungültige Zahl: {key}")
        optionen["app_" + key] = str(wert)
    for key, maxlaenge in (("name", 80), ("first_step", 350)):
        wert = daten[key]
        if not isinstance(wert, str) or not wert.strip() or len(wert) > maxlaenge or not wert.isprintable():
            raise ValueError(f"Ungültiger Text: {key}")
        optionen["app_" + key] = wert
    compose, env = einreichung_compose(daten["compose"], sid)
    if env:
        optionen["app_env"] = "\n".join(f"{name}=" for name in env)
    werte = {
        "SETTINGS": "\n".join(f"{k}={shlex.quote(v)}" for k, v in optionen.items()),
        "COMPOSE": compose.rstrip("\n"), "LIB_SHA256": bibliothek,
    }
    return re.sub(r"@([A-Z_0-9]+)@", lambda m: werte[m[1]], VORLAGE.read_text(encoding="utf-8"))


def installer_compose(inhalt):
    bloecke = COMPOSE.findall(inhalt)
    if len(bloecke) != 1:
        raise ValueError("Installer braucht genau einen Compose-Block.")
    return laufzeit_images(lade_compose(bloecke[0][1]))


def katalog_installer(wurzel):
    daten = lesen(repo_datei(wurzel, KATALOG))
    eintraege = {}
    katalog = skripte(daten)
    katalogschema(katalog)
    for entry in katalog:
        sid = entry["id"]
        if (pfad := installer(entry)) is not None:
            if pfad != Path(f"scripts/ct/{sid}.sh"):
                raise ValueError(f"{sid}: Falscher Installer-Pfad.")
            eintraege[sid] = entry
    return eintraege


def kandidaten_pruefen(wurzel, basis=None):
    lib = repo_datei(wurzel, LIB).read_bytes()
    lib_hash = sha256(lib)
    if basis is not None and lib != repo_datei(basis, LIB).read_bytes():
        raise ValueError("Änderungen der LXC-Bibliothek brauchen eine separate Werkzeugfreigabe.")
    katalog = katalog_installer(wurzel)
    dateien = repo_datei(wurzel, Path("scripts/ct"))
    deklarationen = repo_datei(wurzel, Path("scripts/einreichungen"))
    if set(katalog) != {p.stem for p in dateien.glob("*.sh")}:
        raise ValueError("Installer-Verzeichnis und Katalog stimmen nicht überein.")
    if {p.stem for p in deklarationen.glob("*.json")} - set(katalog):
        raise ValueError("Einreichung fehlt im Katalog.")
    image_inventar = {}
    for sid, eintrag in katalog.items():
        pfad = Path(f"scripts/ct/{sid}.sh")
        script = repo_datei(wurzel, pfad).read_bytes()
        if sha256(script) != eintrag["sha256"] or lib_hash != eintrag["lib_sha256"]:
            raise ValueError(f"{sid}: Katalog-Prüfsumme stimmt nicht.")
        inhalt = script.decode("utf-8")
        images = installer_compose(inhalt)
        deklaration = repo_datei(wurzel, Path(f"scripts/einreichungen/{sid}.json"))
        if deklaration.exists():
            if deklaration.stat().st_size > 64000:
                raise ValueError(f"{sid}: Deklaration zu groß.")
            soll = installer_erzeugen(sid, lesen(deklaration), lib_hash).encode("utf-8")
            if script != soll:
                raise ValueError(f"{sid}: Installer weicht von der geschützten Vorlage ab.")
        elif basis is not None:
            if repo_datei(basis, Path(f"scripts/einreichungen/{sid}.json")).exists():
                raise ValueError(f"{sid}: Die Installer-Deklaration fehlt.")
            vorher = repo_datei(basis, pfad)
            if not vorher.is_file():
                raise ValueError(f"{sid}: Neue Installer brauchen eine deklarative Einreichung.")
            alt = vorher.read_text(encoding="utf-8")
            if PIN_ZEILE.sub(r"\1", inhalt) != PIN_ZEILE.sub(r"\1", alt):
                raise ValueError(f"{sid}: Installer-Code braucht eine separate Werkzeugfreigabe.")
            if alt != inhalt and image_repositories(installer_compose(alt)) != image_repositories(images):
                raise ValueError(f"{sid}: Image-Repository geändert.")
        pins = {f'{info["image"]}:{info["version"]}@{info["digest"]}'
                for info in (eintrag, *eintrag.get("nebenimages", []))}
        if pins != set(images.values()):
            raise ValueError(f"{sid}: Compose-Images und Katalog stimmen nicht überein.")
        image_inventar[sid] = images
    return katalog, lib_hash, image_inventar


def image_repositories(images):
    return {name: pin.split("@")[0].rpartition(":")[0] for name, pin in images.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kandidat", type=Path, default=WURZEL)
    parser.add_argument("--basis", type=Path)
    parser.add_argument("--erzeugen", metavar="ID")
    args = parser.parse_args()
    try:
        wurzel = args.kandidat.resolve()
        if args.erzeugen:
            sid = args.erzeugen
            if not ID.fullmatch(sid):
                raise ValueError("Ungültige ID.")
            lib_hash = sha256(repo_datei(wurzel, LIB).read_bytes())
            pfad = repo_datei(wurzel, Path(f"scripts/einreichungen/{sid}.json"))
            ziel = repo_datei(wurzel, Path(f"scripts/ct/{sid}.sh"))
            atomar_schreiben(ziel, installer_erzeugen(sid, lesen(pfad), lib_hash))
        else:
            eintraege, _, _ = kandidaten_pruefen(wurzel, args.basis)
            print(f"{len(eintraege)} Installer geprüft.")
    except (KeyError, OSError, TypeError, ValueError) as fehler:
        parser.exit(1, f"Fehler: {fehler}\n")


if __name__ == "__main__":
    main()
