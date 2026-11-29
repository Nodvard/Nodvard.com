"""Prüft lokale Seiten, Sprungziele, Bildtexte und Kopierziele."""

from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://nodvard.com"


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = Counter()
        self.links = []
        self.copy_targets = []
        self.images_without_alt = 0
        self.feed(path.read_text(encoding="utf-8"))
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

    sitemap = ElementTree.parse(ROOT / "sitemap.xml")
    urls = [node.text for node in sitemap.iterfind(".//{*}loc")]
    for url, count in Counter(urls).items():
        path, _ = local_target(ORIGIN, url)
        if path is None or path not in pages:
            issues.add(f"sitemap.xml: Seite fehlt ({url})")
        if count > 1:
            issues.add(f"sitemap.xml: URL mehrfach vorhanden ({url})")

    for issue in sorted(issues):
        print(issue)
    print(f"{len(pages)} HTML-Seiten und {len(urls)} Sitemap-URLs geprüft. "
          f"{len(issues)} Fehler." if issues else
          f"OK: {len(pages)} HTML-Seiten und {len(urls)} Sitemap-URLs geprüft.")
    return bool(issues)


if __name__ == "__main__":
    raise SystemExit(main())
