"""Prüfungen für App-Daten, zweisprachigen Katalog und die veröffentlichten Feeds."""
from copy import deepcopy
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from app_daten_holen import aktualisieren, project
from katalog_erzeugen import (BASE, STARTER_PATH, app_logo, detail, display_name, doku, git, seite_rahmen, sicherheitsseite,
                              starter_befehl, testnachweis, uebersicht, vervollstaendigen,
                              detail_title, detail_description, detail_intro, installation_steps)
from scripts_daten import katalogschema, rss, validiere

ENTRIES = json.loads((ROOT / "scripts/katalog.json").read_text(encoding="utf-8"))["skripte"]
VISIBLE = [entry for entry in ENTRIES if entry.get("getestet") or entry.get("veroeffentlicht") is True]
STARTER_SHA256 = sha256((ROOT / "scripts/start.sh").read_bytes()).hexdigest()


class CatalogDataTests(unittest.TestCase):
    def test_installation_copy_matches_target_and_metadata_in_both_languages(self):
        for raw in VISIBLE:
            entry = {**raw, "ct": raw["skript"].startswith("/scripts/ct/")}
            for en in (False, True):
                with self.subTest(id=entry["id"], en=en):
                    title = detail_title(entry, en)
                    self.assertIn("Docker Compose" if entry["typ"] == "docker" else "Proxmox", title)
                    if entry["typ"] == "docker":
                        self.assertNotIn("Proxmox", title)
                    self.assertIn("Install " if en else " installieren", title)
                    self.assertLessEqual(len(title), 60)
                    description = detail_description(entry, en)
                    self.assertTrue(120 <= len(description) <= 155, (len(description), description))
                    intro = detail_intro(entry, en)
                    self.assertEqual(len(re.split(r"(?<=[.!?])\s+", intro)), 2)
                    self.assertTrue(3 <= len(installation_steps(entry, en)) <= 5)
                    if entry["typ"] == "docker":
                        self.assertIn("existing" if en else "vorhandenen", intro)

    def test_first_setup_steps_are_bilingual_and_validated(self):
        ids = {"paperless-ngx", "pihole", "nginx-proxy-manager", "home-assistant"}
        for entry in ENTRIES:
            if entry["id"] not in ids:
                continue
            for suffix in ("de", "en"):
                self.assertTrue(5 <= len(entry["nach_installation_" + suffix]) <= 8)
            broken = deepcopy(entry)
            broken.pop("nach_installation_en")
            with self.assertRaisesRegex(ValueError, "zweisprachig"):
                validiere([broken])
            broken = {**entry, "nach_installation_de": ["Nur ein Schritt."]}
            with self.assertRaisesRegex(ValueError, "fünf bis acht"):
                validiere([broken])

    def test_test_proof_links_exact_revision_and_reports_missing_metadata(self):
        entry = deepcopy(next(e for e in ENTRIES if e["id"] == "jellyfin"))
        entry.pop("test_proxmox", None)
        entry.pop("test_arch", None)
        entry = vervollstaendigen(entry)
        proof = testnachweis(entry, False)
        self.assertIn("Version nicht erfasst", proof["environment"])
        self.assertEqual(proof["architecture"], "Nicht erfasst")
        documented = {**entry, "test_proxmox": "9.1.1", "test_arch": "amd64"}
        proof = testnachweis(documented, True)
        self.assertEqual(proof["environment"], "Proxmox VE 9.1.1")
        self.assertEqual(proof["architecture"], "amd64")
        self.assertEqual(proof["image"], f'{entry["image"]}:{entry["version"]}')
        self.assertEqual(proof["stand"], entry.get("test_stand", entry["stand"]))
        commit = proof["stand"].rsplit("/", 1)[-1]
        self.assertEqual(proof["commit"], commit[:12])
        test_hash = entry.get("echttest_stand", entry)["sha256"]
        self.assertEqual(sha256(git("show", f'{commit}:{entry["skript"].lstrip("/")}')).hexdigest(), test_hash)
        untested = testnachweis({**documented, "getestet": None}, True)
        self.assertEqual((untested["date"], untested["image"]), ("Untested", ""))

    def test_installation_revisions_only_show_change_heading_with_change_notes(self):
        entry = vervollstaendigen(deepcopy(ENTRIES[0]))
        self.assertIn("<h2>Skriptstand</h2>", detail(entry, False, [], {}, STARTER_SHA256))
        changed = {**entry, "aenderungen": [{"datum": "2026-11-29", "de": "Der Webport ist einstellbar.",
                                          "en": "The web port can be configured."}]}
        self.assertIn("<h2>Änderungen</h2>", detail(changed, False, [], {}, STARTER_SHA256))
        self.assertIn("The web port can be configured.", detail(changed, True, [], {}, STARTER_SHA256))

    def test_fallback_initials_and_category_specific_static_catalog(self):
        self.assertIn('class="script-logo-initials">PN</span>', app_logo("paperless-ngx"))
        self.assertNotIn("<img", app_logo("unlisted-app"))
        entries = [vervollstaendigen(deepcopy(e)) for e in VISIBLE]
        for en, label in ((False, "In Medien und Spiele nach App oder Port filtern"),
                          (True, "Filter Media and games by app or port")):
            page = uebersicht(entries, en, "unterhaltung")
            self.assertIn(f'placeholder="{label}"', page)
            self.assertIn('<ul class="script-grid" data-skripte><li', page)
            self.assertIn('data-entry="minecraft"', page)
            self.assertIn('aria-current="page"><span>' + ("Media and games" if en else "Medien und Spiele"), page)
            self.assertNotIn('name="typ" value="docker"', page)
            self.assertNotIn('data-entry="pihole"', page)

    def test_all_entries_have_bilingual_data(self):
        validiere(ENTRIES)
        with self.assertRaisesRegex(ValueError, "beschreibung_lang_en"):
            broken = {**ENTRIES[0], "beschreibung_lang_en": "Single sentence."}
            validiere([broken])
        with self.assertRaisesRegex(ValueError, "quellcode"):
            validiere([{**ENTRIES[0], "quellcode": "https://github.com/user/repo/releases"}])
        with self.assertRaisesRegex(ValueError, "doppelte ID"):
            validiere([ENTRIES[0], ENTRIES[0]])
        with self.assertRaisesRegex(ValueError, "reserviert"):
            validiere([{**ENTRIES[0], "id": "generator"}])

    def test_katalog_akzeptiert_keine_abgeleiteten_befehlswerte(self):
        for feld in ("release_commit", "trockenlauf", "befehl", "download_sha256"):
            with self.subTest(feld=feld), self.assertRaisesRegex(ValueError, "Ausgabefelder"):
                validiere([{**ENTRIES[0], feld: "überschrieben"}])
        self.assertEqual(starter_befehl({"id": "test"}), "")
        for entry in ({"id": "test", "release_commit": "keine-commit-id"},
                      {"id": "../test", "release_commit": "a" * 40}):
            with self.assertRaisesRegex(ValueError, "Release-ID"):
                starter_befehl(entry)
        self.assertEqual(starter_befehl({"id": "test", "release_commit": "a" * 40}, "update", True),
                         "NS_DRY_RUN=1 NS_RELEASE_COMMIT=" + "a" * 40 + f" bash {STARTER_PATH} test update")

    def test_generator_hilfelinks_werden_in_allen_sprachen_geprueft(self):
        entry = deepcopy(next(e for e in ENTRIES if e["id"] == "minecraft"))
        for feld in ("url", "url_de", "url_en"):
            kaputt = deepcopy(entry)
            kaputt["generator_felder"][0][feld] = "https://example.org/eula"
            with self.subTest(feld=feld), self.assertRaisesRegex(ValueError, "Hilfelink"):
                validiere([kaputt])
        validiere([entry])

    def test_echttest_port_ist_eine_ganzzahl_im_portbereich(self):
        entry = next(e for e in ENTRIES if e["id"] == "jellyfin")
        for port in ("8096", True, 8096.0, 0, 65536):
            with self.subTest(port=port), self.assertRaisesRegex(ValueError, r"echttest\.port"):
                validiere([{**entry, "echttest": {**entry["echttest"], "port": port}}])
        for port in (1, 65535):
            validiere([{**entry, "echttest": {**entry["echttest"], "port": port}}])
        katalogschema([{"id": "entwurf", "echttest": {"port": 8096}}])

    def test_json_ld_bewahrt_text_und_haelt_html_blockgrenze_ein(self):
        name = "App </script> & \\ Zubehör"
        url = BASE + "scripts/test.html"
        with patch("katalog_erzeugen.wr") as schreiben:
            seite_rahmen("scripts/test.html", url, url, "App", "Beschreibung",
                         [("App", url)], "<main></main>", False, abschnitt="")
            referenz = schreiben.call_args.args[1]
            seite_rahmen("scripts/test.html", url, url, name, "Beschreibung",
                         [(name, url)], "<main></main>", False, abschnitt="")
        page = schreiben.call_args.args[1]
        block = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)[1]
        self.assertEqual(json.loads(block)["itemListElement"][0]["name"], name)
        self.assertNotRegex(block, r"[<>&]")
        self.assertEqual(page.count("</script>"), referenz.count("</script>"))

    def test_ohne_freigabe_nur_gepinnte_rohdatei_als_quelltext(self):
        for sid in ("jellyfin", "deck-lxc", "deck-compose", "dock-compose"):
            entry = vervollstaendigen(deepcopy(next(e for e in ENTRIES if e["id"] == sid)))
            for en in (False, True):
                with self.subTest(sid=sid, en=en):
                    page = detail(entry, en, [], {}, STARTER_SHA256)
                    if sid == "jellyfin":
                        self.assertIn("not yet approved" if en else "noch nicht freigegeben", page)
                    else:
                        base = BASE + ("en/" if en else "")
                        target = {
                            "deck-lxc": ("https://github.com/Nodvard/deck/blob/v0.15.2/docs/13-INSTALLATION.md"
                                         "#proxmox-installation-mit-einem-befehl"),
                            "deck-compose": base + ("get-started.html" if en else "loslegen.html") + "#compose-start",
                            "dock-compose": base + ("dock.html#install" if en else "dock.html#installieren"),
                        }[sid]
                        section = re.search(r'<section[^>]+id="install".*?</section>', page, re.S)[0]
                        self.assertIn(f'href="{target}"', section)
                        self.assertNotIn('id="starter-pruefen"', section)
                        self.assertNotIn('href="generator.html?', section)
                    self.assertIn("View source" if en else "Quelltext ansehen", page)
                    self.assertRegex(page, r"raw\.githubusercontent\.com/[^/]+/[^/]+/[a-f0-9]{40}/")
                    self.assertNotIn(f"bash {STARTER_PATH}", page)
                    if sid == "deck-lxc":
                        self.assertIn('data-copy="cmd-deck-lxc-proxmox"', section)
                        base_url, directory, script = entry["skript"].rsplit("/", 2)
                        self.assertIn(f"quelle={base_url}", section)
                        self.assertIn(f"&quot;$quelle&quot;/{directory}/{script}", section)
                        self.assertIn(entry["sha256"], section)
                        self.assertRegex(section, r"sha256sum --check &amp;&amp;\s+bash")
                    else:
                        self.assertNotIn("sha256sum --check", page)
                    self.assertNotIn(" up -d", page)
                    self.assertNotIn("mktemp -d", page)
                    self.assertNotIn("sha256sum --check --strict", page)
                    self.assertNotIn("docker compose --env-file", page)

    def test_starter_fingerabdruck_und_restrisiken(self):
        self.assertIn(f"`{STARTER_SHA256}`", (ROOT / "README.md").read_text(encoding="utf-8"))
        release = json.loads((ROOT / "scripts/freigabe.json").read_text(encoding="utf-8"))["commit"]
        release_sha256 = sha256(git("show", f"{release}:scripts/start.sh")).hexdigest() if release else STARTER_SHA256
        self.assertIn(f"`{release_sha256}`", (ROOT / "scripts/RELEASE-NOTES.md").read_text(encoding="utf-8"))
        entry = vervollstaendigen(deepcopy(next(e for e in ENTRIES if e["id"] == "pihole")))
        for en, prefix, label, risks in (
            (False, "", "Starter selbst prüfen", "Was wir nicht verhindern können"),
            (True, "en/", "Verify the starter yourself", "What we cannot prevent"),
        ):
            with self.subTest(en=en):
                for page in (doku(en), sicherheitsseite(en)):
                    self.assertIn(risks, page)
                    self.assertIn("Merge" if not en else "merge", page)
                for sid in (item["id"] for item in VISIBLE):
                    rendered = (ROOT / prefix / f"scripts/{sid}.html").read_text(encoding="utf-8")
                    section = re.search(r'<section[^>]+id="install".*?</section>', rendered, re.S)[0]
                    with self.subTest(sid=sid):
                        starter_check = '<details class="scripts-requirements scripts-starter-check" id="starter-pruefen">'
                        uses_external_guide = sid in {"deck-lxc", "deck-compose", "dock-compose"} and (
                            f'data-copy="cmd-{sid}-signed"' not in section)
                        if uses_external_guide:
                            self.assertNotIn(starter_check, section)
                            self.assertNotIn(f'data-copy="cmd-{sid}-setup"', section)
                        else:
                            self.assertIn(starter_check, section)
                            self.assertIn(f"<summary>{label}</summary>", section)
                            self.assertIn("<code>sha256sum start.sh</code>", section)
                            self.assertIn(f'<code class="scripts-checksum">{release_sha256}</code>', section)
                unsigned = detail(entry, en, [], {}, STARTER_SHA256)
                self.assertNotIn(f"<code>bash {STARTER_PATH} pihole</code>", unsigned)
                signed = detail({**entry, "release_commit": "a" * 40}, en, [], {}, STARTER_SHA256)
                self.assertIn(f"<code>bash {STARTER_PATH} pihole</code>", signed)
                self.assertIn("NS_RELEASE_COMMIT", signed)

    def test_feeds_include_one_item_per_public_script_and_localize_links(self):
        for en, prefix in ((False, ""), (True, "en/")):
            with self.subTest(prefix=prefix):
                path = ROOT / prefix / "scripts/neu.xml"
                feed = ET.parse(path).getroot()
                self.assertEqual(feed.attrib["version"], "2.0")
                self.assertEqual(feed.findtext("channel/language"), "en" if en else "de")
                items = feed.findall("channel/item")
                self.assertEqual(len(items), len(VISIBLE))
                self.assertEqual({item.findtext("guid") for item in items},
                                 {f"{BASE}{prefix}scripts/{entry['id']}.html" for entry in VISIBLE})
                test_date = [parsedate_to_datetime(item.findtext("pubDate")) for item in items]
                self.assertEqual(test_date, sorted(test_date, reverse=True))

    def test_feed_sorts_by_added_date_not_test_date(self):
        one, two = deepcopy(ENTRIES[:2])
        one.update(hinzugefuegt="2026-01-01", getestet="2026-03-01")
        two.update(hinzugefuegt="2026-02-01", getestet="2026-02-02")
        feed = ET.fromstring(rss([one, two], False, BASE, display_name))
        self.assertEqual(feed.findtext("channel/item/title"), two["name"])

    def test_app_snapshot_is_generated_from_mock_api(self):
        entry = ENTRIES[0]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "scripts"
            target.mkdir()
            (target / "katalog.json").write_text(json.dumps({"skripte": [entry]}), encoding="utf-8")
            with patch("app_daten_holen.api", side_effect=[
                {"stargazers_count": 1234}, {"tag_name": "v7.1", "html_url": entry["quellcode"] + "/releases/tag/v7.1"},
            ]) as api:
                self.assertTrue(aktualisieren(root))
                self.assertEqual(api.call_count, 2)
            data = json.loads((target / "app-daten.json").read_text(encoding="utf-8"))["apps"]
            self.assertEqual(data[entry["id"]]["version"], "v7.1")
            self.assertEqual(data[entry["id"]]["sterne"], 1234)
            page = detail(vervollstaendigen(deepcopy(entry)), False, [], data, STARTER_SHA256)
            self.assertIn("v7.1", page)
            self.assertIn("Rund 1.200 GitHub Sterne", page)
            with patch("app_daten_holen.api", side_effect=TimeoutError("offline")):
                self.assertFalse(aktualisieren(root))
            self.assertEqual(json.loads((target / "app-daten.json").read_text(encoding="utf-8"))["apps"], data)

    def test_postgresql_and_influxdb_use_stable_tags(self):
        by_id = {entry["id"]: entry for entry in ENTRIES}
        with patch("app_daten_holen.api", side_effect=[
            {"stargazers_count": 6}, None, [{"name": "REL_20_BETA1"}, {"name": "REL_19_0"}],
        ]):
            self.assertEqual(project(by_id["postgres"])["version"], "19.0")
        with patch("app_daten_holen.api", side_effect=[
            {"stargazers_count": 6}, [{"name": "v3.12.3"}, {"name": "v2.9.2-rc1"}, {"name": "v2.9.1"}],
        ]):
            self.assertEqual(project(by_id["influxdb"])["version"], "v2.9.1")


if __name__ == "__main__":
    unittest.main()
