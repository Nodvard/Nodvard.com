"""Prüfungen für App-Daten, zweisprachigen Katalog und die veröffentlichten Feeds."""
from copy import deepcopy
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from app_daten_holen import aktualisieren, project
from katalog_erzeugen import BASE, detail, display_name, vervollstaendigen
from scripts_daten import rss, validiere

ENTRIES = json.loads((ROOT / "scripts/katalog.json").read_text(encoding="utf-8"))["skripte"]
VISIBLE = [entry for entry in ENTRIES if entry.get("getestet") or entry.get("veroeffentlicht") is True]


class CatalogDataTests(unittest.TestCase):
    def test_all_entries_have_bilingual_data(self):
        validiere(ENTRIES)
        with self.assertRaisesRegex(ValueError, "beschreibung_lang_en"):
            broken = {**ENTRIES[0], "beschreibung_lang_en": "Single sentence."}
            validiere([broken])
        with self.assertRaisesRegex(ValueError, "quellcode"):
            validiere([{**ENTRIES[0], "quellcode": "https://github.com/user/repo/releases"}])
        with self.assertRaisesRegex(ValueError, "doppelte ID"):
            validiere([ENTRIES[0], ENTRIES[0]])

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
            page = detail(vervollstaendigen(deepcopy(entry)), False, [], data)
            self.assertIn("v7.1", page)
            self.assertIn("1.234 GitHub Sterne", page)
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
