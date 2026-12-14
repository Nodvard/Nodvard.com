"""Aktualisiert den lokalen App-Datenstand. Optional: GITHUB_TOKEN für das API-Limit."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def api(url):
    headers = {"Accept": "application/json", "User-Agent": "Nodvard-Scripts"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and urlsplit(url).netloc == "api.github.com":
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urlopen(Request(url, headers=headers), timeout=12) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise


def github_project(repo, series=None, with_stars=True):
    base = f"https://api.github.com/repos/{repo}"
    info = {}
    if with_stars:
        stars = (api(base) or {}).get("stargazers_count")
        if isinstance(stars, int):
            info.update(sterne=stars, sterne_gerundet=False)
    release = None if series else api(base + "/releases/latest")
    tag = (release or {}).get("tag_name")
    if not tag:
        tags = api(base + "/tags?per_page=100") or []
        pattern = series or r"(?:v|REL_|release-|mariadb-)?\d+(?:[._]\d+)+"
        stable = [item["name"] for item in tags if re.fullmatch(pattern, item["name"])]
        tag = max(stable, key=lambda item: tuple(map(int, re.findall(r"\d+", item))), default=None)
    if tag:
        version = re.sub(r"^(?:REL_|release-|mariadb-)", "", tag).replace("_", ".")
        source = (release or {}).get("html_url") or f"https://github.com/{repo}/tree/{tag}"
        info.update(version=version, versionsquelle=source)
    return info


def project(entry):
    sid = entry["id"]
    url = urlsplit(entry["quellcode"])
    repo = url.path.strip("/")
    if url.netloc == "codeberg.org":
        source = url.geturl() + "/releases"
        release = api(f"https://codeberg.org/api/v1/repos/{repo}/releases/latest") or {}
        return {"version": release.get("tag_name"), "versionsquelle": release.get("html_url") or source} if release else {}
    if url.netloc != "github.com":
        return {}
    if sid == "minecraft":
        # Der Wrapper ist ein separates Projekt. Diese Versionsliste kommt vom Spiel.
        manifest = api("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json") or {}
        stars = (api(f"https://api.github.com/repos/{repo}") or {}).get("stargazers_count")
        return {"version": manifest.get("latest", {}).get("release"),
                "versionsquelle": "https://www.minecraft.net/en-us/download/server",
                "sterne": stars, "sterne_gerundet": False if stars is not None else None}
    # Das Container-Image mit dem 2er-Tag bezieht sich auf InfluxDB 2.
    series = r"v?2(?:\.\d+){1,2}" if sid == "influxdb" else None
    info = github_project(repo, series)
    if entry.get("quellcode_oberflaeche"):
        frontend = urlsplit(entry["quellcode_oberflaeche"]).path.strip("/")
        extra = github_project(frontend, with_stars=False)
        info["version_oberflaeche"] = extra.get("version")
        info["versionsquelle_oberflaeche"] = extra.get("versionsquelle")
    return info


def aktualisieren(root):
    target = root / "scripts/app-daten.json"
    previous = read_json(target, {"apps": {}}).get("apps", {})
    catalog = read_json(root / "scripts/katalog.json", {})
    entries = catalog["skripte"] if isinstance(catalog, dict) else catalog
    updated = {}
    errors = []

    def fetch(entry):
        try:
            return project(entry), None
        except (URLError, TimeoutError, OSError, ValueError) as error:
            return {}, str(error)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for entry, (info, error) in zip(entries, pool.map(fetch, entries)):
            sid = entry["id"]
            values = previous.get(sid, {}).copy()
            if error:
                errors.append(f"{sid}: {error}")
            else:
                values.update({key: value for key, value in info.items() if value is not None})
                if any(value is not None for value in info.values()):
                    values["abgerufen"] = datetime.now(timezone.utc).date().isoformat()
            updated[sid] = values
    if errors:
        for error in errors:
            print(error)
    if updated != previous or not target.exists():
        with TemporaryDirectory(prefix="app-daten-", dir=target.parent) as folder:
            temp = Path(folder) / target.name
            temp.write_text(json.dumps({"apps": updated}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temp.replace(target)
    print(f"App-Daten: {sum(bool(info) for info in updated.values())}/{len(updated)} Einträge im lokalen Datenstand.")
    return not errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    raise SystemExit(0 if aktualisieren(parser.parse_args().root) else 1)
