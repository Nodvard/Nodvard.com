import io
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS / "werkzeug"))

import echttest_daten
import katalog_testdatum
import versionen_pruefen as versionen
from katalog_daten import atomar_schreiben, installer, katalog_text, lesen, sha256, skripte


class KatalogTests(unittest.TestCase):
    def test_katalog_und_alle_installer(self):
        katalog = skripte(lesen(SCRIPTS / "katalog.json"))
        ids = [e["id"] for e in katalog]
        self.assertEqual(len(ids), len(set(ids)))
        lokal = {e["id"] for e in katalog if installer(e)}
        self.assertEqual(lokal, {s.stem for s in (SCRIPTS / "ct").glob("*.sh")})
        lib_hash = sha256((SCRIPTS / "lib/lxc.sh").read_bytes())
        for eintrag in katalog:
            pfad = installer(eintrag)
            if pfad is None:
                continue
            with self.subTest(app=eintrag["id"]):
                body = (SCRIPTS.parent / pfad).read_bytes()
                self.assertEqual(sha256(body), eintrag["sha256"])
                self.assertEqual(lib_hash, eintrag["lib_sha256"])
                text = body.decode()
                self.assertIn(lib_hash, text)
                self.assertRegex(text, r"(?m)^app_first_step='[^']+'$")
                for key, wert in eintrag["vorgaben"].items():
                    self.assertIn(f"\napp_{key}={wert}\n", text)
                self.assertIn("    restart: unless-stopped\n", text)
                self.assertEqual(
                    set(re.findall(r"(?m)^    image: (\S+)$", text)),
                    {f'{e["image"]}:{e["version"]}' for e in [eintrag, *eintrag.get("nebenimages", [])]},
                )
                self.assertTrue(all(
                    versionen.VERSION.fullmatch(e["version"])
                    for e in [eintrag, *eintrag.get("nebenimages", [])]
                ))
                self.assertEqual(eintrag["typ"], "lxc")
                self.assertIn(eintrag["herkunft"], {"nodvard", "community"})
                self.assertRegex(eintrag["commit"], r"^[0-9a-f]{40}$")


class RegistryTests(unittest.TestCase):
    def test_referenzen(self):
        self.assertEqual(versionen.referenz("nextcloud"), ("docker.io", "library/nextcloud"))
        self.assertEqual(versionen.referenz("prom/prometheus"), ("docker.io", "prom/prometheus"))
        self.assertEqual(versionen.referenz("ghcr.io/a/b"), ("ghcr.io", "a/b"))
        self.assertEqual(versionen.referenz("codeberg.org/forgejo/forgejo"), ("codeberg.org", "forgejo/forgejo"))
        with self.assertRaises(ValueError):
            versionen.referenz("evil.example/a/b")

    def test_drei_registries_auth_und_paginierung(self):
        for registry, (host, auth) in versionen.REGISTRY.items():
            with self.subTest(registry=registry):
                erste = f"https://{host}/v2/a/b/tags/list?n=1000"
                zweite = f"https://{host}/v2/a/b/tags/list?n=1000&last=1.2.2"
                error = HTTPError(erste, 401, "Unauthorized", {
                    "WWW-Authenticate": f'Bearer realm="https://{auth}/token",service="{host}"',
                }, io.BytesIO())
                with patch.object(versionen, "json_get", side_effect=[
                    error, ({"token": "pull"}, {}),
                    ({"tags": ["1.2.2"]}, {"Link": '</v2/a/b/tags/list?n=1000&last=1.2.2>; rel="next"'}),
                    ({"tags": ["1.3.0", "1.4.0-beta"]}, {}),
                ]) as get:
                    self.assertEqual(versionen.registry_tags(registry, "a/b"), {"1.2.2", "1.3.0", "1.4.0-beta"})
                    self.assertEqual(get.call_args_list[0].args, (erste, None))
                    self.assertIn(f"https://{auth}/token?", get.call_args_list[1].args[0])
                    self.assertIn("scope=repository%3Aa%2Fb%3Apull", get.call_args_list[1].args[0])
                    self.assertEqual(get.call_args_list[-1].args, (zweite, "pull"))

    def test_fremdes_paginierungsziel(self):
        with patch.object(versionen, "json_get", return_value=(
            {"tags": ["1.2.3"]}, {"Link": '<https://elsewhere.example/>; rel="next"'},
        )) as get:
            with self.assertRaises(ValueError):
                versionen.registry_tags("ghcr.io", "a/b")
            self.assertEqual(get.call_count, 1)

    def test_fremdes_token_ziel(self):
        error = HTTPError("https://ghcr.io/v2/a/b/tags/list", 401, "Unauthorized", {
            "WWW-Authenticate": 'Bearer realm="https://elsewhere.example/token"',
        }, io.BytesIO())
        with patch.object(versionen, "json_get", side_effect=error) as get:
            with self.assertRaises(ValueError):
                versionen.registry_tags("ghcr.io", "a/b")
            self.assertEqual(get.call_count, 1)

    def test_stabile_numerische_tags_und_variante(self):
        tags = {"latest", "v1", "v1.9.2", "v1.10.3", "1.10.3", "v1.10", "v1.10.3-rc2",
                "v2.0.0-dev", "v2.0.0-alpine", "v2.0.0-alpine3.23", "v1.10.3-alpine"}
        self.assertEqual(versionen.neuester_tag(tags, "v1.9.2"), "v1.10.3")
        self.assertEqual(versionen.neuester_tag(tags, "1.9.2"), "1.10.3")
        self.assertEqual(versionen.neuester_tag(tags, "v1.9.2-alpine"), "v2.0.0-alpine")
        self.assertEqual(versionen.neuester_tag(tags, "v1.9.2-alpine", "1"), "v1.10.3-alpine")
        self.assertIsNone(versionen.neuester_tag({"latest", "v2.0.0-rc1", "2"}, None))


class WerkzeugeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wurzel = Path(tmp.name)
        self.scripts = self.wurzel / "scripts"
        shutil.copytree(SCRIPTS / "ct", self.scripts / "ct")
        shutil.copytree(SCRIPTS / "lib", self.scripts / "lib")
        self.katalog_pfad = self.scripts / "katalog.json"
        # Echte Testdaten zurücksetzen, damit die Tests nicht vom Katalogstand abhängen.
        eintraege = [e | {"getestet": None} for e in skripte(lesen(SCRIPTS / "katalog.json"))]
        atomar_schreiben(self.katalog_pfad, katalog_text(eintraege))
        self.katalog = {e["id"]: e for e in lesen(self.katalog_pfad)}

    def fake_tags(self, registry, repo):
        if repo == "paperless-ngx/paperless-ngx":
            return {"3.5.1", "3.6.0", "3.7.0-dev"}
        if repo == "library/postgres":
            return {"18.7", "18.8", "19.0"}
        if repo == "nodvard/deck":
            return {"1.2.3"}
        akt = [e["version"] for e in self.katalog.values()
               for e in [e, *e.get("nebenimages", [])] if versionen.referenz(e["image"]) == (registry, repo)]
        return {tag for tag in akt if tag}

    def test_patch_ist_anwendbar_und_aktualisiert_beide_images(self):
        self.katalog["paperless-ngx"]["getestet"] = "2026-11-29"
        catalog = {"beliebte_einstiege": ["pihole"], "skripte": list(self.katalog.values())}
        self.katalog_pfad.write_text(katalog_text(catalog), encoding="utf-8", newline="\n")
        before = self.katalog_pfad.read_bytes()
        bericht, diff, fehler = versionen.pruefen(self.wurzel, self.fake_tags)
        self.assertFalse(fehler, bericht)
        self.assertIn("Außerhalb der Serie 18: 19.0", bericht)
        self.assertIn("1.2.3 · externer Installer", bericht)
        self.assertEqual(self.katalog_pfad.read_bytes(), before)
        subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--check", "-"], input=diff.encode(), cwd=self.wurzel, check=True)
        subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "-"], input=diff.encode(), cwd=self.wurzel, check=True)
        patched_catalog = lesen(self.katalog_pfad)
        self.assertEqual(patched_catalog["beliebte_einstiege"], ["pihole"])
        neu = {e["id"]: e for e in skripte(patched_catalog)}
        eintrag = neu["paperless-ngx"]
        self.assertEqual(eintrag["version"], "3.6.0")
        self.assertEqual(eintrag["nebenimages"][0]["version"], "18.8")
        body = (self.wurzel / installer(eintrag)).read_bytes()
        self.assertIn(b"paperless-ngx:3.6.0", body)
        self.assertIn(b"postgres:18.8", body)
        self.assertEqual(eintrag["sha256"], sha256(body))
        self.assertIsNone(eintrag["getestet"])
        self.assertEqual(neu["deck-lxc"], self.katalog["deck-lxc"])

    def test_fehler_meldet_teilresultate_und_holt_geteiltes_image_einmal(self):
        aufrufe = []

        def abruf(registry, repo):
            aufrufe.append((registry, repo))
            if repo == "nodvard/deck":
                raise OSError("Fixture: kein Zugriff")
            return self.fake_tags(registry, repo)

        bericht, diff, fehler = versionen.pruefen(self.wurzel, abruf)
        self.assertTrue(fehler)
        self.assertEqual(aufrufe.count(("ghcr.io", "nodvard/deck")), 1)
        self.assertEqual(bericht.count("Fixture: kein Zugriff"), 2)
        self.assertIn("paperless-ngx.sh", diff)

    def test_patch_weist_veraenderten_installer_ab(self):
        (self.scripts / "ct/paperless-ngx.sh").write_text("anderer Inhalt", encoding="utf-8")
        bericht, diff, fehler = versionen.pruefen(self.wurzel, self.fake_tags)
        self.assertTrue(fehler)
        self.assertIn("SHA-256 passt nicht", bericht)
        self.assertEqual(diff, "")

    def test_echttest_plan(self):
        lauf = self.wurzel / "lauf"
        lauf.mkdir()
        echttest_daten.plan_erstellen(self.wurzel, lauf, ["pihole", "mosquitto", "postgres", "kopia"])
        plan = (lauf / "plan.tsv").read_bytes()
        self.assertNotIn(b"\r", plan)
        zeilen = [zeile.split("\t") for zeile in plan.decode().splitlines()]
        self.assertEqual([z[4:7] for z in zeilen], [
            ["80", "/admin/", "eth0"], ["9883", "/", "loopback"],
            ["5432", "/", "eth0"], ["51515", "/", "eth0"],
        ])
        self.assertEqual([z[-1] for z in zeilen], ["http", "http", "tcp", "https"])
        self.assertEqual((lauf / "installer/pihole.sh").read_bytes(), (self.scripts / "ct/pihole.sh").read_bytes())

    def test_echttest_plan_verweigert_falsche_pruefsumme(self):
        lauf = self.wurzel / "lauf"
        lauf.mkdir()
        (self.scripts / "lib/lxc.sh").write_text("anderer Inhalt", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Prüfsumme"):
            echttest_daten.plan_erstellen(self.wurzel, lauf, ["pihole"])

    def test_testdatum_nur_fuer_bestandene_aktuelle_skripte(self):
        e = self.katalog["homepage"]
        test = {"id": "homepage", "bestanden": True, "status": "ok", "install_rc": 0,
                "http": 401, "http_nach_neustart": 302, "neustart": True, "aufgeraeumt": True,
                "sha256": e["sha256"], "lib_sha256": e["lib_sha256"], "datum": "2026-11-29"}
        ungueltig = [
            {"bestanden": False}, {"install_rc": 1}, {"status": "aufraeumen"},
            {"http": 403}, {"http_nach_neustart": 500}, {"neustart": False}, {"aufgeraeumt": False},
        ]
        result = {"schema": 1, "apps": [test | variante for variante in ungueltig]
                  + [test | {"lib_sha256": "alt"}, test | {"sha256": "alt"}]}
        self.assertEqual(katalog_testdatum.aktualisieren(self.wurzel, result), ([], ["homepage"] * 2))
        self.assertEqual(lesen(self.katalog_pfad), list(self.katalog.values()))
        result["apps"] = [test]
        self.assertEqual(katalog_testdatum.aktualisieren(self.wurzel, result), (["homepage"], []))
        self.assertEqual(katalog_testdatum.aktualisieren(self.wurzel, result), ([], []))
        self.assertEqual(katalog_testdatum.aktualisieren(
            self.wurzel, {"schema": 1, "apps": [test | {"datum": "2026-11-28"}]}
        ), ([], []))
        self.assertEqual(next(e for e in lesen(self.katalog_pfad) if e["id"] == "homepage")["getestet"], "2026-11-29")

    def test_testdatum_fuer_tcp(self):
        e = self.katalog["postgres"]
        test = {"id": "postgres", "bestanden": True, "status": "ok", "install_rc": 0,
                "protokoll": "tcp", "tcp": True, "tcp_nach_neustart": True,
                "neustart": True, "aufgeraeumt": True,
                "sha256": e["sha256"], "lib_sha256": e["lib_sha256"], "datum": "2026-11-29"}

        def einlesen(eintrag):
            return katalog_testdatum.aktualisieren(self.wurzel, {"schema": 1, "apps": [eintrag]})

        self.assertEqual(einlesen(test | {"tcp_nach_neustart": False}), ([], []))
        self.assertEqual(einlesen(test | {"protokoll": "http", "http": 200, "http_nach_neustart": 200}),
                         ([], ["postgres"]))
        self.assertEqual(einlesen(test), (["postgres"], []))
        self.assertEqual(next(e for e in lesen(self.katalog_pfad) if e["id"] == "postgres")["getestet"], "2026-11-29")


if __name__ == "__main__":
    unittest.main()
