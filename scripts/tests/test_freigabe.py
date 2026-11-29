from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/werkzeug"))

from compose_daten import einreichung_compose, lade_compose, laufzeit_images
from einreichung_pruefen import installer_erzeugen
import live_waechter
from manifest_daten import manifest


PIN = "redis:7.4.1@sha256:" + "a" * 64
COMPOSE = "services:\n  redis:\n    image: " + PIN + "\n"


class ComposeTests(unittest.TestCase):
    def test_zugelassene_felder_werden_normalisiert(self):
        yaml = COMPOSE + ("    ports: ['6379:6379']\n"
                          "    volumes: ['/opt/redis/daten:/data:ro']\n"
                          "    env_file: [.nodvard.env]\n"
                          "x-nodvard-env: [REDIS_PASSWORD]\n")
        text, env = einreichung_compose(yaml, "redis")
        daten = lade_compose(text)
        self.assertEqual(laufzeit_images(daten), {"redis": PIN})
        self.assertEqual(daten["services"]["redis"]["volumes"], ["./daten:/data:ro"])
        self.assertEqual(env, ["REDIS_PASSWORD"])
        daten = dict(name="Redis", cores=1, memory=512, disk=4, port=6379,
                     first_step="Lies die Anleitung.", compose=yaml)
        code = installer_erzeugen("redis", daten, "d" * 64)
        self.assertIn("app_env=REDIS_PASSWORD=", code)
        self.assertIn("<<'NODVARD_COMPOSE'", code)

    def test_ungueltige_einreichungen(self):
        for yaml in (
            COMPOSE + "    image: " + PIN + "\n",
            COMPOSE + "    privileged: true\n",
            COMPOSE + "    volumes: ['/var/run/docker.sock:/run/docker.sock']\n",
            COMPOSE + "    volumes: ['./daten:/run/docker.sock']\n",
            COMPOSE + "    volumes: ['/opt/redis/../daten:/data']\n",
            COMPOSE + "    volumes: [{type: bind, source: /etc, target: /data}]\n",
            COMPOSE + "    env_file: [/etc/environment]\n",
            COMPOSE + "    env_file: [.nodvard.env]\n",
            COMPOSE + "    env_file: [.nodvard.env]\nx-nodvard-env: ['SECRET=123']\n",
            COMPOSE + "    extensions: &verweis [test]\n",
            COMPOSE + "include: ../anderes.yml\n",
            COMPOSE + "---\nservices: {}\n",
            COMPOSE.replace("redis:7", "example.org/library/redis:7"),
            COMPOSE.replace(PIN, "redis:7.4.1"),
        ):
            with self.subTest(yaml=yaml), self.assertRaises(ValueError):
                einreichung_compose(yaml, "redis")


class ReleaseTests(unittest.TestCase):
    def test_manifest_bindet_lokale_installer_und_alle_images(self):
        daten = manifest(ROOT, 12, int(time.time()) + 3600)
        self.assertEqual(daten["release"], 12)
        self.assertGreater(len(daten["entries"]), 20)
        self.assertEqual(set(daten["entries"]["paperless-ngx"]["images"]), {"paperless", "db", "redis"})

    def test_waechter_erkennt_veraenderte_startseite(self):
        pfade = ["scripts/generator.html", "en/scripts/generator.html", "assets/scripts.js"]

        def git(_wurzel, *args):
            if args[0] == "ls-tree":
                return "\n".join(pfade).encode()
            if args[1].endswith("freigabe.json"):
                return b'{"commit": null}'
            if args[1].endswith(":scripts/generator.html"):
                return b'<script src="/assets/scripts.js?v=starter1" defer></script>'
            return b"erwartet"

        def laden(url):
            pfad = url.removeprefix(live_waechter.WEB)
            if pfad in {"en/scripts/generator.html", "assets/scripts.js?v=starter1"}:
                return b"veraendert"
            return git(ROOT, "show", f"stand:{pfad}")

        with patch.object(live_waechter, "git", git):
            self.assertEqual(live_waechter.pruefen(ROOT, "a" * 40, abruf=laden),
                             ["Website weicht ab: assets/scripts.js?v=starter1",
                              "Website weicht ab: en/scripts/generator.html"])
