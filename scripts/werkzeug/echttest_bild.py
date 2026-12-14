"""Validiert das CT-Bild und verwendet cwebp, falls auf dem Host vorhanden."""

import shutil
import subprocess
import sys
from pathlib import Path


def png_groesse(daten):
    if (len(daten) < 45 or daten[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            or daten[-12:] != b"\x00\x00\x00\x00IEND\xaeB`\x82"):
        return None
    return int.from_bytes(daten[16:20], "big"), int.from_bytes(daten[20:24], "big")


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


def speichern(png, basis):
    if png.stat().st_size > 8_000_000 or png_groesse(png.read_bytes()) != (1280, 800):
        raise ValueError("Ungültiges Chromium-PNG.")
    cwebp = shutil.which("cwebp")
    if cwebp:
        webp = png.with_suffix(".webp")
        try:
            subprocess.run([cwebp, "-quiet", "-metadata", "none", "-q", "85", str(png), "-o", str(webp)],
                           check=True, timeout=5)
            if webp.stat().st_size <= 8_000_000 and webp_groesse(webp.read_bytes()) == (1280, 800):
                ziel = basis.with_suffix(".webp")
                webp.replace(ziel)
                return ziel.name
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            webp.unlink(missing_ok=True)
    ziel = basis.with_suffix(".png")
    png.replace(ziel)
    return ziel.name


if __name__ == "__main__":
    try:
        print(speichern(*(Path(pfad) for pfad in sys.argv[1:])))
    except (OSError, ValueError) as fehler:
        sys.exit(f"Echttest-Bild fehlt. {fehler}")
