"""Ermittelt die verifizierbaren Webseite-Befehle aus einem unveränderlichen Release."""

import base64
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/werkzeug"))
from freigabe_format import manifest_lesen


COMMIT = re.compile(r"[a-f0-9]{40}")
PEM = re.compile(rb"^public_key='(-----BEGIN PUBLIC KEY-----\n[A-Za-z0-9+/=\n]+\n-----END PUBLIC KEY-----)'$", re.M)


def signatur_pruefen(manifest, signatur, public_key):
    if len(signatur) != 64:
        raise ValueError("Ed25519-Signatur fehlt oder hat eine ungültige Länge.")
    zeilen = public_key.strip().splitlines()
    if not (len(zeilen) >= 3 and zeilen[0] == b"-----BEGIN PUBLIC KEY-----"
            and zeilen[-1] == b"-----END PUBLIC KEY-----"):
        raise ValueError("Öffentlicher Schlüssel fehlt im PEM-Format.")
    der = base64.b64decode(b"".join(zeilen[1:-1]), validate=True)
    if len(der) != 44 or not der.startswith(bytes.fromhex("302a300506032b6570032100")):
        raise ValueError("Ein öffentlicher Ed25519-Schlüssel ist erforderlich.")
    with tempfile.TemporaryDirectory() as tmp:
        quelle, sig, key = (Path(tmp) / name for name in ("manifest.json", "manifest.sig", "pub.pem"))
        for pfad, roh in ((quelle, manifest), (sig, signatur), (key, public_key)):
            pfad.write_bytes(roh)
        result = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-rawin",
                                 "-inkey", key, "-in", quelle, "-sigfile", sig],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        if result.returncode:
            raise ValueError("Die Freigabesignatur ist ungültig.")


def freigaben(wurzel, git):
    starter = (wurzel / "scripts/start.sh").read_bytes().replace(b"\r\n", b"\n")
    pub = PEM.search(starter)
    commit = json.loads((wurzel / "scripts/freigabe.json").read_text(encoding="utf-8"))["commit"]
    if not pub or not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        return None, {}
    try:
        roh = git("show", f"{commit}:scripts/manifest.json")
        signatur_pruefen(roh, git("show", f"{commit}:scripts/manifest.json.sig"), pub[1] + b"\n")
        return commit, manifest_lesen(roh)
    except (OSError, ValueError, KeyError, TypeError) as fehler:
        # Ein eingetragener Release-Commit muss prüfbar sein. Stilles Weitermachen würde die Seiten ohne Freigabe erzeugen.
        raise ValueError(f"Freigabe {commit} lässt sich nicht prüfen: {fehler}") from fehler
