"""Prüft feste Image-Tags im Katalog und erstellt bei Bedarf einen Git-Patch."""

import argparse
import copy
import difflib
import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from katalog_daten import WURZEL, atomar_schreiben, installer, katalog_text, sha256, skripte

REGISTRY = {
    "docker.io": ("registry-1.docker.io", "auth.docker.io"),
    "ghcr.io": ("ghcr.io", "ghcr.io"),
    "codeberg.org": ("codeberg.org", "codeberg.org"),
    # LinuxServer.io leitet lscr.io auf GHCR weiter. Registry-Abrufe erlauben keine Redirects.
    "lscr.io": ("ghcr.io", "ghcr.io"),
    "quay.io": ("quay.io", "quay.io"),
}
VERSION = re.compile(
    r"(v?)(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:\.(0|[1-9][0-9]*)(?:\.(0|[1-9][0-9]*))?)?(-[a-z0-9.]+)?"
)
REPOSITORY = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
MANIFEST_TYPEN = (
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
)


class OhneRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(OhneRedirect())


def url_ziel(url):
    teile = urlsplit(url)
    return (teile.scheme, teile.netloc, teile.path)


def json_get(url, token=None):
    headers = {"Accept": "application/json", "User-Agent": "Nodvard-Scripts/1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with OPENER.open(Request(url, headers=headers), timeout=20) as antwort:
        return json.load(antwort), antwort.headers


def referenz(image):
    teile = image.split("/")
    erstes = teile[0]
    hat_registry = len(teile) > 1 and ("." in erstes or ":" in erstes or erstes == "localhost")
    registry = teile.pop(0) if hat_registry else "docker.io"
    if len(teile) == 1 and registry == "docker.io":
        teile.insert(0, "library")
    repo = "/".join(teile)
    if registry not in REGISTRY or not REPOSITORY.fullmatch(repo):
        raise ValueError(f"Unbekannte Image-Referenz {image!r}")
    return registry, repo


def pull_token(antwort, token_host, registry_host, repo):
    challenge = antwort.headers.get("WWW-Authenticate", "")
    if not challenge.lower().startswith("bearer "):
        raise ValueError("Registry bietet keinen anonymen Bearer-Zugriff an")
    felder = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
    realm = felder.get("realm", "")
    teile = urlsplit(realm)
    if teile.scheme != "https" or teile.netloc != token_host or teile.query or teile.fragment:
        raise ValueError("Ungültiger Token-Endpunkt der Registry")
    parameter = {"scope": f"repository:{repo}:pull"}
    service = felder.get("service", registry_host)
    if service:
        parameter["service"] = service
    daten, _ = json_get(realm + "?" + urlencode(parameter))
    token = daten.get("token") or daten.get("access_token")
    if not isinstance(token, str) or not token:
        raise ValueError("Registry lieferte kein Pull-Token")
    return token


def registry_tags(registry, repo):
    host, token_host = REGISTRY[registry]
    url = f"https://{host}/v2/{repo}/tags/list?n=1000"
    ziel = url_ziel(url)
    gesehen = set()
    tags = set()
    token = None
    while url:
        if url_ziel(url) != ziel or url in gesehen:
            raise ValueError("Ungültige Registry-Paginierung")
        gesehen.add(url)
        try:
            daten, header = json_get(url, token)
        except HTTPError as fehler:
            if fehler.code != 401 or token:
                raise
            token = pull_token(fehler, token_host, host, repo)
            daten, header = json_get(url, token)
        seite = daten.get("tags") or []
        if not isinstance(seite, list) or any(not isinstance(tag, str) for tag in seite):
            raise ValueError("Ungültige Tag-Liste der Registry")
        tags.update(seite)
        weiter = re.search(r'<([^>]+)>\s*;\s*rel="?next"?', header.get("Link", ""))
        url = urljoin(url, weiter[1]) if weiter else None
    return tags


def manifest_get(url, token=None):
    headers = {"Accept": ", ".join(MANIFEST_TYPEN), "User-Agent": "Nodvard-Scripts/1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with OPENER.open(Request(url, headers=headers), timeout=20) as antwort:
        daten = antwort.read(16 * 1024 * 1024 + 1)
        if (len(daten) > 16 * 1024 * 1024
                or antwort.headers.get_content_type() not in MANIFEST_TYPEN):
            raise ValueError("Registry lieferte kein unterstütztes Image-Manifest")
        digest = "sha256:" + sha256(daten)
        angegeben = antwort.headers.get("Docker-Content-Digest")
        if angegeben is not None and angegeben != digest:
            raise ValueError("Digest im Registry-Header stimmt nicht mit dem Manifest überein")
        return digest


def registry_digest(registry, repo, tag):
    if not VERSION.fullmatch(tag):
        raise ValueError("Installer hat keinen festen Versions-Tag")
    host, token_host = REGISTRY[registry]
    url = f"https://{host}/v2/{repo}/manifests/{tag}"
    try:
        return manifest_get(url)
    except HTTPError as fehler:
        if fehler.code != 401:
            raise
        token = pull_token(fehler, token_host, host, repo)
    return manifest_get(url, token)


def stabile_version(tag, variante):
    match = VERSION.fullmatch(tag) if tag else None
    if match and (match[6] or "") == variante:
        return tuple(int(wert or 0) for wert in match.group(2, 3, 4, 5))
    return None


def neuester_tag(tags, aktuell, serie=None):
    match = VERSION.fullmatch(aktuell or "")
    variante = (match[6] or "") if match else ""
    prefix = match[1] if match else ""
    serie = tuple(map(int, serie.split("."))) if serie else ()
    kandidaten = []
    for tag in tags:
        version = stabile_version(tag, variante)
        if version is not None and version[:len(serie)] == serie:
            kandidaten.append((version, tag.count("."), tag.startswith("v") == bool(prefix), tag))
    return max(kandidaten)[-1] if kandidaten else None


def setze_pin(original, image, alt, digest_alt, neu, digest_neu):
    if not isinstance(digest_neu, str) or not DIGEST.fullmatch(digest_neu):
        raise ValueError(f"{image}:{neu}: ungültiger Digest")
    alter_pin = f"{image}:{alt}" + (f"@{digest_alt}" if digest_alt else "")
    zeile = re.compile(
        rf"^([ \t]*image:[ \t]+){re.escape(alter_pin)}(?=[ \t]*$)",
        re.MULTILINE,
    )
    inhalt, anzahl = zeile.subn(lambda m: f"{m[1]}{image}:{neu}@{digest_neu}", original)
    if not anzahl:
        raise ValueError(f"{image}:{alt} fehlt im Installer")
    return inhalt


def diff(pfad, alt, neu):
    return "".join(difflib.unified_diff(
        alt.splitlines(keepends=True), neu.splitlines(keepends=True), f"a/{pfad}", f"b/{pfad}"
    ))


def aktualisiere_deklaration(wurzel, app, original, bibliothek, pins):
    from compose_daten import lade_compose, yaml_werkzeug
    from einreichung_pruefen import installer_erzeugen, lesen, repo_datei

    pfad = Path(f"scripts/einreichungen/{app}.json")
    datei = repo_datei(wurzel, pfad)
    if not datei.is_file():
        return None
    daten = lesen(datei)
    if installer_erzeugen(app, daten, bibliothek) != original:
        raise ValueError("Deklaration und vorhandener Installer stimmen nicht überein.")
    compose = lade_compose(daten["compose"])
    ersatz = {f'{info["image"]}:{info["version"]}@{info["digest"]}': f'{info["image"]}:{tag}@{digest}'
              for info, tag, digest in pins}
    for dienst in compose["services"].values():
        dienst["image"] = ersatz.get(dienst["image"], dienst["image"])
    daten["compose"] = yaml_werkzeug("schreiben", json.dumps(compose))
    neu = json.dumps(daten, ensure_ascii=False, indent=2) + "\n"
    return installer_erzeugen(app, daten, bibliothek), diff(pfad.as_posix(), datei.read_text(encoding="utf-8"), neu)


def pruefen(wurzel, tags_abfragen=registry_tags, digest_abfragen=registry_digest):
    katalog_pfad = Path("scripts/katalog.json")
    alttext = (wurzel / katalog_pfad).read_text(encoding="utf-8")
    katalog = json.loads(alttext)
    neu = copy.deepcopy(katalog)
    bericht, patch, cache, digests = [], [], {}, {}
    fehler = False
    for eintrag in skripte(neu):
        app = eintrag["id"]
        pfad = installer(eintrag)
        aenderungen = []
        for image_info in [eintrag, *eintrag.get("nebenimages", [])]:
            image = image_info["image"]
            alt = image_info["version"]
            vergleich = f"{app} · {image} ({alt or 'zur Laufzeit'})"
            try:
                key = referenz(image)
                if key not in cache:
                    try:
                        cache[key] = tags_abfragen(*key)
                    except (OSError, ValueError) as exc:
                        cache[key] = exc
                tags = cache[key]
                if isinstance(tags, Exception):
                    raise tags
                if pfad and (not VERSION.fullmatch(alt or "")
                             or not DIGEST.fullmatch(image_info.get("digest") or "")):
                    raise ValueError("Installer braucht Versions-Tag und SHA-256-Digest")
                match = VERSION.fullmatch(alt or "")
                variante = (match[6] or "") if match else ""
                neuester = neuester_tag(tags, alt)
                serie = image_info.get("versionsserie")
                ziel = neuester_tag(tags, alt, serie) if serie else neuester
                if not ziel:
                    bericht.append(f"{vergleich}: kein passender stabiler Tag gefunden")
                    continue
                if not pfad:
                    bericht.append(f"{vergleich}: {neuester} · externer Installer")
                elif stabile_version(ziel, variante) > stabile_version(alt, variante):
                    digest_key = (*key, ziel)
                    if digest_key not in digests:
                        digests[digest_key] = digest_abfragen(*digest_key)
                    digest = digests[digest_key]
                    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
                        raise ValueError("Registry lieferte keinen gültigen Digest")
                    bericht.append(f"{vergleich}: Update auf {ziel}@{digest} · Herkunft prüfen")
                    aenderungen.append((image_info, ziel, digest))
                else:
                    bericht.append(f"{vergleich}: aktuell (Registry: {ziel})")
                if serie and ziel != neuester:
                    bericht.append(f"  Außerhalb der Serie {serie}: {neuester}")
            except (OSError, ValueError) as exc:
                fehler = True
                bericht.append(f"{vergleich}: Fehler beim Versionsvergleich: {exc}")
        if aenderungen:
            try:
                datei = (wurzel / pfad).read_bytes()
                if sha256(datei) != eintrag["sha256"]:
                    raise ValueError("SHA-256 passt nicht zum Katalog")
                original = datei.decode("utf-8")
                deklaration = aktualisiere_deklaration(wurzel, app, original, eintrag["lib_sha256"], aenderungen)
                if deklaration:
                    inhalt, deklaration_patch = deklaration
                    patch.append(deklaration_patch)
                else:
                    inhalt = original
                    for info, ziel, digest in aenderungen:
                        inhalt = setze_pin(inhalt, info["image"], info["version"], info["digest"], ziel, digest)
                for info, ziel, digest in aenderungen:
                    info.update(version=ziel, digest=digest)
                eintrag["sha256"] = sha256(inhalt.encode("utf-8"))
                eintrag["getestet"] = None
                patch.append(diff(pfad.as_posix(), original, inhalt))
            except (OSError, ValueError) as exc:
                fehler = True
                bericht.append(f"{app}: Patch fehlgeschlagen: {exc}")
    if patch:
        patch.append(diff(katalog_pfad.as_posix(), alttext, katalog_text(neu)))
    return "\n".join(bericht) + "\n", "".join(patch), fehler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bericht", type=Path, help="Bericht als Textdatei (Standard: stdout)")
    parser.add_argument("--patch", type=Path, help="Git-Patch für verfügbare Updates")
    args = parser.parse_args()

    try:
        bericht, patch, fehler = pruefen(WURZEL)
        if args.bericht:
            atomar_schreiben(args.bericht, bericht)
        else:
            print(bericht, end="")
        if args.patch:
            atomar_schreiben(args.patch, patch)
        return int(fehler)
    except (KeyError, OSError, ValueError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
