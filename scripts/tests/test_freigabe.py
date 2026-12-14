from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
import time
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/werkzeug"))

from compose_daten import einreichung_compose, lade_compose, laufzeit_images
from einreichung_pruefen import installer_erzeugen, kandidaten_pruefen
import live_waechter
from manifest_daten import manifest, manifest_text
from image_herkunft import image_nachweise
from signieren import signieren
from veroeffentlichung_pruefen import einreichungspfade, web_vergleichen


PIN = "redis:7.4.1@sha256:" + "a" * 64
COMPOSE = "services:\n  redis:\n    image: " + PIN + "\n"


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL fehlt")
class SignierenPasswortTests(unittest.TestCase):
    """Das Schlüsselpasswort wird einmal abgefragt und nur über die Standardeingabe an OpenSSL gegeben."""

    def umgebung(self, ordner, verschluesselt):
        jetzt = int(time.time())
        manifest_pfad = ordner / "manifest.json"
        manifest_pfad.write_text(manifest_text(dict(
            schema=2, release=1, issued=jetzt - 60, expires=jetzt + 3600, lxc_sha256="a" * 64,
            entries={"redis": {"kind": "compose", "sha256": "a" * 64, "images": {"redis": PIN}}},
            image_nachweise={PIN: {"ausnahme": "Testprüfung REF-1"}},
        )), encoding="utf-8")
        schluessel = ordner / "wegwerf.pem"
        befehl = ["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(schluessel)]
        if verschluesselt:
            befehl += ["-aes256", "-pass", "pass:test"]
        subprocess.run(befehl, check=True, capture_output=True)
        return manifest_pfad, schluessel

    def pruefen(self, ordner, manifest_pfad, schluessel, signatur, verschluesselt):
        passin = ["-passin", "pass:test"] if verschluesselt else []
        pub = ordner / "pub.pem"
        pub.write_bytes(subprocess.run(["openssl", "pkey", "-in", str(schluessel), *passin, "-pubout"],
                                       check=True, capture_output=True).stdout)
        subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(pub), "-rawin",
                        "-in", str(manifest_pfad), "-sigfile", str(signatur)], check=True, capture_output=True)

    def test_verschluesselter_schluessel_fragt_einmal_und_nutzt_stdin(self):
        with tempfile.TemporaryDirectory() as tmp:
            ordner = Path(tmp)
            manifest_pfad, schluessel = self.umgebung(ordner, True)
            signatur = ordner / "manifest.sig"
            aufrufe = []

            def aufnehmen(*args, **kwargs):
                aufrufe.append((args, kwargs))
                return subprocess.run(["openssl", *map(str, args)], check=True, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, input=kwargs.get("eingabe")).stdout

            with patch("signieren.getpass.getpass", return_value="test") as frage, \
                    patch("signieren.openssl", side_effect=aufnehmen):
                signieren(manifest_pfad, schluessel, signatur)
            self.assertEqual(frage.call_count, 1)
            mit_passwort = [a for a, k in aufrufe if "-passin" in a]
            self.assertEqual(len(mit_passwort), 2)
            for args, kwargs in aufrufe:
                self.assertNotIn("test", map(str, args))
                if "-passin" in args:
                    self.assertEqual(args[args.index("-passin") + 1], "stdin")
                    self.assertEqual(kwargs["eingabe"], b"test\n")
            self.pruefen(ordner, manifest_pfad, schluessel, signatur, True)

    def test_unverschluesselter_schluessel_fragt_nicht(self):
        with tempfile.TemporaryDirectory() as tmp:
            ordner = Path(tmp)
            manifest_pfad, schluessel = self.umgebung(ordner, False)
            signatur = ordner / "manifest.sig"
            with patch("signieren.getpass.getpass") as frage:
                signieren(manifest_pfad, schluessel, signatur)
            frage.assert_not_called()
            self.pruefen(ordner, manifest_pfad, schluessel, signatur, False)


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
        _, _, inventar = kandidaten_pruefen(ROOT)
        pins = {pin for images in inventar.values() for pin in images.values()}
        herkunft = {"ausnahmen": {pin: "Prüfattrappe REF-1" for pin in pins}}
        daten = manifest(ROOT, 12, int(time.time()) + 3600, herkunft=herkunft)
        self.assertLessEqual(daten["issued"], time.time())
        self.assertEqual(set(daten["image_nachweise"]), pins)
        self.assertEqual(daten["release"], 12)
        self.assertGreater(len(daten["entries"]), 20)
        self.assertEqual(set(daten["entries"]["paperless-ngx"]["images"]), {"paperless", "db", "redis"})

    def test_externes_compose_nur_mit_normalisierter_datei_und_image_nachweis(self):
        with tempfile.TemporaryDirectory() as tmp, patch("manifest_daten.kandidaten_pruefen",
                                                         return_value=({}, "a" * 64, {})):
            wurzel = Path(tmp)
            compose = wurzel / "scripts/release/deck-compose.yml"
            compose.parent.mkdir(parents=True)
            (wurzel / "scripts/katalog.json").write_text('[{"id":"deck-compose"}]', encoding="utf-8")
            text, _ = einreichung_compose(COMPOSE, "deck-compose")
            compose.write_bytes(text.encode("utf-8"))
            expires = int(time.time()) + 3600
            with self.assertRaisesRegex(ValueError, "Herausgeber"):
                manifest(wurzel, 1, expires)
            daten = manifest(wurzel, 1, expires, herkunft={"ausnahmen": {PIN: "Testprüfung REF-1"}})
            self.assertEqual(daten["entries"]["deck-compose"]["images"], {"redis": PIN})
            compose.write_bytes(COMPOSE.encode("utf-8"))
            with self.assertRaisesRegex(ValueError, "normalisiert"):
                manifest(wurzel, 1, expires)

    def test_herkunft_bindet_digest_herausgeber_und_issuer(self):
        info = {"identity": "build@example.org", "issuer": "https://issuer.example.org"}
        richtlinie = {"signaturen": {"redis": info}}
        with patch("image_herkunft.subprocess.run") as run:
            run.return_value.returncode = 0
            self.assertEqual(image_nachweise({PIN}, richtlinie), {PIN: info})
            self.assertEqual(run.call_args.args[0],
                             ["cosign", "verify", "--certificate-identity=build@example.org",
                              "--certificate-oidc-issuer=https://issuer.example.org",
                              "redis@sha256:" + "a" * 64])
            run.return_value.returncode = 1
            with self.assertRaisesRegex(ValueError, "Upstream-Signatur"):
                image_nachweise({PIN}, richtlinie)
        with self.assertRaisesRegex(ValueError, "Herausgeber"):
            image_nachweise({PIN}, {})

    def test_signierer_und_erzeuger_verweigern_falsche_laufzeiten(self):
        jetzt = int(time.time())
        for issued, expires in ((jetzt, jetzt + 30 * 86400 + 5), (jetzt + 120, jetzt + 1000),
                                (jetzt - 6000, jetzt - 5000)):
            with self.subTest(issued=issued), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                manifest_pfad = folder / "manifest.json"
                ausgabe = folder / "manifest.sig"
                manifest_pfad.write_text(manifest_text(dict(
                    schema=2, release=1, issued=issued, expires=expires, lxc_sha256="a" * 64,
                    entries={"redis": {"kind": "compose", "sha256": "a" * 64, "images": {"redis": PIN}}},
                    image_nachweise={PIN: {"ausnahme": "Testprüfung REF-1"}},
                )), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Freigabezeitraum"):
                    manifest(ROOT, 1, expires, issued=issued)
                with self.assertRaisesRegex(ValueError, "Freigabezeitraum"):
                    signieren(manifest_pfad, folder / "kein-schluessel.pem", ausgabe)
                self.assertFalse(ausgabe.exists())

    def test_pr_erlaubt_einreichungsdaten_und_erzeugte_veroeffentlichungspfade(self):
        erlaubte = ("scripts/einreichungen/app.json", "scripts/ct/app.sh", "scripts/katalog.json",
                    "scripts/app.html", "en/scripts/app.html", "scripts/kategorie/medien.html",
                    "en/scripts/index-data.js", "scripts/neu.xml", "sitemap-scripts.xml")
        self.assertEqual(einreichungspfade(("\0".join(erlaubte) + "\0").encode()), list(map(Path, erlaubte)))
        for pfad in ("scripts/docs/app.html", "en/scripts/anders/app.html", "assets/copy.js", "scripts/start.sh",
                     ".github/workflows/scripts-pruefen.yml", "tools/katalog_erzeugen.py", "scripts/lib/lxc.sh",
                     "scripts/freigabe.json", "scripts/ct/unterordner/app.sh", "scripts/ct/app.sh.backup"):
            with self.subTest(pfad=pfad), self.assertRaisesRegex(ValueError, "Veröffentlichungspfade"):
                einreichungspfade((pfad + "\0").encode())

    def test_pr_vergleicht_bytes_und_fehlende_dateien(self):
        pfade = ("scripts/index-data.js", "en/scripts/index-data.js", "scripts/neu.xml", "en/scripts/neu.xml",
                 "scripts/app.html", "en/scripts/app.html", "assets/scripts.js", "sitemap-scripts.xml")
        with tempfile.TemporaryDirectory() as tmp:
            freigabe, kandidat = (Path(tmp) / name for name in ("freigabe", "kandidat"))
            for wurzel in (freigabe, kandidat):
                for pfad in pfade:
                    datei = wurzel / pfad
                    datei.parent.mkdir(parents=True, exist_ok=True)
                    datei.write_bytes(b"Web-Ausgabe\n")
            web_vergleichen(freigabe, kandidat)
            (kandidat / "scripts/app.html").write_bytes(b"Web-Ausgabe")
            (kandidat / "assets/scripts.js").unlink()
            with self.assertRaisesRegex(ValueError, r"assets/scripts.js.*scripts/app.html"):
                web_vergleichen(freigabe, kandidat)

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
