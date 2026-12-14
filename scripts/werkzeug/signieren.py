"""Signiert eine eigenständig geprüfte Manifestdatei mit OpenSSL und Ed25519."""

import argparse
import base64
import getpass
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from freigabe_format import manifest_lesen

ED25519 = bytes.fromhex("302a300506032b6570032100")


def openssl(*args, eingabe=None):
    return subprocess.run(["openssl", *map(str, args)], check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, input=eingabe).stdout


def verschluesselt(schluessel):
    """Ein verschlüsselter PKCS#8-Schlüssel trägt diese Kopfzeile. Ed25519 kennt kein anderes Format."""
    with open(schluessel, "rb") as datei:
        return b"-----BEGIN ENCRYPTED PRIVATE KEY-----" in datei.read(4096)


def signieren(manifest, schluessel, ausgabe):
    if ausgabe.resolve() in {manifest.resolve(), schluessel.resolve()}:
        raise ValueError("Die Ausgabe muss eine eigene Datei sein.")
    roh = manifest.read_bytes()
    if not 0 < len(roh) <= 1048576:
        raise ValueError("Manifestdatei leer oder zu groß.")
    manifest_lesen(roh)
    with tempfile.TemporaryDirectory() as verzeichnis:
        work = Path(verzeichnis)
        quelle, pub, signatur = (work / name for name in ("manifest.json", "pub.pem", "manifest.sig"))
        quelle.write_bytes(roh)
        # Das Passwort wird einmal abgefragt und beiden openssl-Aufrufen über die Standardeingabe gegeben,
        # nie als Argument, Umgebungsvariable oder Datei.
        if verschluesselt(schluessel):
            passwort = getpass.getpass("Passwort des Signaturschlüssels: ")
            passin = ("-passin", "stdin")
            eingabe = passwort.encode("utf-8") + b"\n"
            del passwort
        else:
            passin, eingabe = (), None
        public = openssl("pkey", "-in", schluessel, *passin, "-pubout", eingabe=eingabe)
        der = base64.b64decode(b"".join(public.splitlines()[1:-1]), validate=True)
        if len(der) != len(ED25519) + 32 or not der.startswith(ED25519):
            raise ValueError("Ein Ed25519-Schlüssel ist erforderlich.")
        pub.write_bytes(public)
        openssl("pkeyutl", "-sign", "-inkey", schluessel, *passin, "-rawin", "-in", quelle, "-out", signatur,
                eingabe=eingabe)
        openssl("pkeyutl", "-verify", "-pubin", "-inkey", pub, "-rawin", "-in", quelle, "-sigfile", signatur)
        with tempfile.NamedTemporaryFile(dir=ausgabe.parent, delete=False) as datei:
            temp = Path(datei.name)
            try:
                datei.write(signatur.read_bytes())
                datei.close()
                os.replace(temp, ausgabe)
            finally:
                temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("schluessel", type=Path)
    parser.add_argument("--ausgabe", type=Path)
    args = parser.parse_args()
    try:
        signieren(args.manifest, args.schluessel, args.ausgabe or args.manifest.with_suffix(".json.sig"))
    except (OSError, subprocess.CalledProcessError, TypeError, ValueError) as fehler:
        parser.exit(1, f"Fehler: Manifest konnte nicht mit Ed25519 signiert werden. {fehler}\n")


if __name__ == "__main__":
    main()
