"""Prüft lokale Seiten, Sprungziele, Bildtexte, Kopierziele und die Sitemaps samt Bild-Einträgen."""

from collections import Counter
from html.parser import HTMLParser
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sitemap_bilder import bilder_eintragen  # noqa: E402

ORIGIN = "https://nodvard.com"

# Cloudflare ersetzt alles, was wie eine Mailadresse aussieht (auch root@192.168.1.20), ohne JavaScript durch
# "[email protected]". Ausgenommen sind nur Skripte und Bereiche zwischen <!--email_off--> und <!--/email_off-->.
MAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
MAIL_GESCHUETZT = re.compile(r"<!--email_off-->.*?<!--/email_off-->|<script\b.*?</script>", re.S)


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = Counter()
        self.links = []
        self.copy_targets = []
        self.images_without_alt = 0
        text = path.read_text(encoding="utf-8")
        self.mail_offen = MAIL.findall(MAIL_GESCHUETZT.sub(" ", text))
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids[attrs["id"]] += 1
        if tag == "img" and "alt" not in attrs:
            self.images_without_alt += 1
        if "data-copy" in attrs:
            self.copy_targets.append(attrs["data-copy"])
        self.links.extend(attrs[key] for key in ("href", "src", "poster") if attrs.get(key))
        if attrs.get("srcset"):
            for entry in attrs["srcset"].split(","):
                if entry.strip():
                    self.links.append(entry.strip().split()[0])


def local_target(base, link):
    url = urlsplit(urljoin(base, link))
    if url.netloc != urlsplit(ORIGIN).netloc:
        return None, ""
    path = ROOT / unquote(url.path).lstrip("/")
    if path.is_dir():
        path /= "index.html"
    return path.resolve(), unquote(url.fragment)


def letztes_datum(path):
    """Datum des letzten Commits der Datei, leer ohne Git oder bei nicht eingecheckten Dateien."""
    try:
        ergebnis = subprocess.run(["git", "log", "-1", "--format=%cs", "--", path.relative_to(ROOT).as_posix()],
                                  cwd=ROOT, capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return ergebnis.stdout.strip()


def main():
    pages = {
        path: Page(path)
        for path in ROOT.rglob("*.html")
        if not any(part.startswith(".") for part in path.relative_to(ROOT).parts)
    }
    issues = set()
    for path, page in pages.items():
        name = path.relative_to(ROOT).as_posix()
        for id_, count in page.ids.items():
            if count > 1:
                issues.add(f"{name}: ID mehrfach vergeben ({id_})")
        if page.images_without_alt:
            issues.add(f"{name}: {page.images_without_alt} Bild(er) ohne alt-Attribut")
        for adresse in page.mail_offen:
            issues.add(f"{name}: {adresse} braucht <!--email_off--> davor und <!--/email_off--> danach")
        for target in page.copy_targets:
            if target not in page.ids:
                issues.add(f"{name}: Kopierziel fehlt ({target})")
        for link in page.links:
            target, fragment = local_target(f"{ORIGIN}/{name}", link)
            if target is None:
                continue
            if not target.is_file():
                issues.add(f"{name}: Datei fehlt ({link})")
            elif fragment and target in pages and fragment not in pages[target].ids:
                issues.add(f"{name}: Sprungziel fehlt ({link})")

    index = ElementTree.parse(ROOT / "sitemap.xml")
    teile = [node.text for node in index.iterfind(".//{*}sitemap/{*}loc")]
    urls = []
    for teil_url in teile:
        name = teil_url.removeprefix(ORIGIN + "/")
        teil_datei = ROOT / name
        if not teil_datei.is_file():
            issues.add(f"sitemap.xml: Teil-Sitemap fehlt ({name})")
            continue
        for block in ElementTree.parse(teil_datei).iterfind(".//{*}url"):
            url = block.findtext("{*}loc")
            urls.append(url)
            lastmod = block.findtext("{*}lastmod")
            path, _ = local_target(ORIGIN, url)
            if path is not None and lastmod:
                letzter = letztes_datum(path)
                if letzter and lastmod < letzter:
                    issues.add(f"{name}: lastmod {lastmod} ist älter als der letzte Commit ({letzter}) von {url}")
    for teil_url in teile:
        name = teil_url.removeprefix(ORIGIN + "/")
        teil_datei = ROOT / name
        if not teil_datei.is_file():
            continue
        text = teil_datei.read_text(encoding="utf-8")
        neu, probleme = bilder_eintragen(text, ROOT)
        issues.update(f"{name}: {problem}" for problem in probleme)
        if neu != text:
            issues.add(f"{name}: Bild-Einträge passen nicht zu den Seiten (python -B tools/sitemap_bilder.py ausführen)")
    for url, count in Counter(urls).items():
        path, _ = local_target(ORIGIN, url)
        if path is None or path not in pages:
            issues.add(f"sitemap: Seite fehlt ({url})")
        if count > 1:
            issues.add(f"sitemap: URL mehrfach vorhanden ({url})")

    for issue in sorted(issues):
        print(issue)
    print(f"{len(pages)} HTML-Seiten und {len(urls)} Sitemap-URLs geprüft. "
          f"{len(issues)} Fehler." if issues else
          f"OK: {len(pages)} HTML-Seiten und {len(urls)} Sitemap-URLs geprüft.")
    return bool(issues)


if __name__ == "__main__":
    raise SystemExit(main())
