"""Holt die im Katalog verwendeten Dashboard Icons in das lokale Asset-Verzeichnis."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree


UPSTREAM = "https://raw.githubusercontent.com/homarr-labs/dashboard-icons/main/"
ALIASES = {"pihole": "pi-hole", "vaultwarden": "vaultwarden-light", "ollama": "ollama-dark"}
NODVARD = {"deck-lxc", "deck-compose", "dock-compose"}
# Die Marken-Richtlinien des Inhabers lassen keine Logo-Nutzung durch Dritte zu, Anzeige als Kürzel.
OHNE_LOGO = {"minecraft"}


def download(path):
    request = Request(UPSTREAM + path, headers={"User-Agent": "Nodvard-Scripts"})
    with urlopen(request, timeout=12) as response:
        return response.read()


def aktualisieren(root):
    folder = root / "assets/scripts/logos"
    folder.mkdir(parents=True, exist_ok=True)
    catalog = json.loads((root / "scripts/katalog.json").read_text(encoding="utf-8"))
    entries = catalog["skripte"] if isinstance(catalog, dict) else catalog

    def logo(sid):
        name = ALIASES.get(sid, sid)
        for extension in ("svg", "webp"):
            try:
                data = download(f"{extension}/{name}.{extension}")
            except HTTPError as error:
                if error.code == 404:
                    continue
                raise
            if extension == "svg" and ElementTree.fromstring(data).tag != "{http://www.w3.org/2000/svg}svg":
                raise ValueError("Ungültiges SVG")
            if extension == "webp" and (data[:4] != b"RIFF" or data[8:12] != b"WEBP"):
                raise ValueError("Ungültiges WebP")
            (folder / f"{sid}.{extension}").write_bytes(data)
            return
        print(f"{sid}: kein Logo gefunden, Anzeige als Kürzel")

    def fetch(sid):
        if sid in OHNE_LOGO:
            for extension in ("svg", "webp"):
                (folder / f"{sid}.{extension}").unlink(missing_ok=True)
            return True
        try:
            logo(sid)
            return True
        except (URLError, TimeoutError, OSError, ValueError, ElementTree.ParseError) as error:
            print(f"{sid}: {error}")
            return False

    try:
        (folder / "LICENSE").write_bytes(download("LICENSE"))
    except (URLError, TimeoutError, OSError) as error:
        print(f"Dashboard Icons: {error}")
        return False
    with ThreadPoolExecutor(max_workers=6) as pool:
        return all(list(pool.map(fetch, (e["id"] for e in entries if e["id"] not in NODVARD))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    raise SystemExit(0 if aktualisieren(parser.parse_args().root) else 1)
