"""Prüft Einreichungspfade und vergleicht die Veröffentlichung mit dem geschützten Generator."""

import argparse
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

from einreichung_pruefen import kandidaten_pruefen, repo_datei


COMMIT = re.compile(r"[a-f0-9]{40}")
EINREICHUNG = re.compile(r"scripts/(?:einreichungen/[a-z0-9]+(?:-[a-z0-9]+)*\.json|"
                         r"ct/[a-z0-9]+(?:-[a-z0-9]+)*\.sh|katalog\.json)")
WEB_AUSGABE = re.compile(r"sitemap-scripts\.xml|(?:en/)?scripts/(?:"
                         r"(?:kategorie/)?[a-z0-9]+(?:-[a-z0-9]+)*\.html|"
                         r"docs/(?:index|sicherheit)\.html|index-data\.js|neu\.xml)")


def git(wurzel, *args):
    return subprocess.run(["git", *args], cwd=wurzel, check=True, stdout=subprocess.PIPE, timeout=60).stdout


def einreichungspfade(diff):
    pfade = diff.decode("utf-8").split("\0")[:-1]
    unerlaubt = [pfad for pfad in pfade
                 if not EINREICHUNG.fullmatch(pfad) and not WEB_AUSGABE.fullmatch(pfad)]
    if unerlaubt:
        raise ValueError(f"Geschützte Veröffentlichungspfade geändert: {unerlaubt!r}")
    return list(map(Path, pfade))


def web_dateien(wurzel):
    dateien = {Path("sitemap-scripts.xml")}
    for pre in ("scripts", "en/scripts"):
        ordner = repo_datei(wurzel, Path(pre))
        dateien.update(p.relative_to(wurzel) for p in ordner.rglob("*.html"))
        dateien.update(Path(pre, name) for name in ("index-data.js", "neu.xml"))
    dateien.update(p.relative_to(wurzel) for p in (wurzel / "assets").rglob("*.js"))
    return dateien


def web_vergleichen(erzeugt, kandidat):
    dateien = web_dateien(erzeugt) | web_dateien(kandidat)
    abweichungen = []
    for pfad in sorted(dateien):
        soll = repo_datei(erzeugt, pfad)
        ist = repo_datei(kandidat, pfad)
        if not soll.is_file() or not ist.is_file() or soll.read_bytes() != ist.read_bytes():
            abweichungen.append(pfad.as_posix())
    if abweichungen:
        raise ValueError("Web-Ausgabe weicht vom geschützten Generator ab: " + ", ".join(abweichungen))


def pruefen(basis, kandidat, base, head):
    if not COMMIT.fullmatch(base) or not COMMIT.fullmatch(head):
        raise ValueError("Vollständige Commit-IDs erforderlich.")
    if git(basis, "rev-parse", "HEAD").strip().decode() != base:
        raise ValueError("Geschützter Checkout entspricht nicht dem angeforderten Basis-Commit.")
    if git(kandidat, "rev-parse", "HEAD").strip().decode() != head:
        raise ValueError("Kandidaten-Checkout entspricht nicht dem angeforderten Head-Commit.")
    if git(kandidat, "merge-base", base, head).strip().decode() != base:
        raise ValueError("Die Einreichung muss auf dem aktuellen main-Commit basieren.")
    pfade = einreichungspfade(git(kandidat, "diff", "--no-renames", "--name-only", "-z", f"{base}...{head}"))
    datenpfade = [pfad for pfad in pfade if EINREICHUNG.fullmatch(pfad.as_posix())]
    webpfade = [pfad.as_posix() for pfad in pfade if WEB_AUSGABE.fullmatch(pfad.as_posix())]
    if webpfade:
        baum = git(kandidat, "ls-tree", "-z", head, "--", *webpfade)
        if any(not zeile.startswith(b"100644 blob ") for zeile in baum.split(b"\0") if zeile):
            raise ValueError("Erzeugte Web-Dateien müssen reguläre Dateien ohne Ausführungsrecht sein.")
    kandidaten_pruefen(kandidat, basis)
    with tempfile.TemporaryDirectory() as tmp:
        wurzel = Path(tmp) / "web"
        archiv = Path(tmp) / "basis.tar"
        subprocess.run(["git", "archive", "--format=tar", "-o", str(archiv), base],
                       cwd=basis, check=True, timeout=60)
        with tarfile.open(archiv) as paket:
            paket.extractall(wurzel, filter="data")
        for pfad in datenpfade:
            datei = repo_datei(kandidat, pfad)
            ziel = repo_datei(wurzel, pfad)
            if not datei.exists():
                ziel.unlink()
                continue
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_bytes(datei.read_bytes())
        subprocess.run([sys.executable, "-B", str(basis / "tools/katalog_erzeugen.py"),
                        str(wurzel), "--git-basis", str(basis)], cwd=basis, check=True, timeout=120)
        web_vergleichen(wurzel, kandidat)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--basis", type=Path, required=True)
    parser.add_argument("--kandidat", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    try:
        pruefen(args.basis.resolve(), args.kandidat.resolve(), args.base, args.head)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as fehler:
        parser.exit(1, f"Fehler: {fehler}\n")


if __name__ == "__main__":
    main()
