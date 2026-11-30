"""Prüft den veröffentlichten Einrichtungsblock mit einer Download-Attrappe."""

from hashlib import sha256
from html import unescape
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (ROOT / "scripts/start.sh").read_bytes()
FINGERABDRUCK = sha256(SCRIPT).hexdigest()
COMMIT = json.loads((ROOT / "scripts/freigabe.json").read_text(encoding="utf-8"))["commit"]
MINIMUM = json.loads((ROOT / "scripts/manifest.json").read_text(encoding="utf-8"))["release"]
URL = f"https://raw.githubusercontent.com/Nodvard/Nodvard.com/{COMMIT}/scripts/start.sh"
KATALOG = json.loads((ROOT / "scripts/katalog.json").read_text(encoding="utf-8"))
IDS = [e["id"] for e in KATALOG["skripte"] if e.get("getestet") or e.get("veroeffentlicht") is True]
STARTER = "/usr/local/lib/nodvard-scripts/start.sh"
CONFIG = "/etc/nodvard-scripts"
SPRACHEN = (
    ("", "Einmal einrichten (nur beim ersten Mal)", "Starter eingerichtet"),
    ("en/", "One-time setup (first use only)", "Starter configured"),
)


def install_section(prefix, sid):
    page = (ROOT / prefix / f"scripts/{sid}.html").read_text(encoding="utf-8")
    return re.search(r'<section[^>]+id="install".*?</section>', page, re.S)[0]


def setup_block(section, sid):
    return unescape(re.search(rf'<code id="cmd-{sid}-setup">(.*?)</code>', section, re.S)[1])


class StarterSetupTests(unittest.TestCase):
    def test_detailseiten_bieten_einen_setup_block_vor_dem_start(self):
        for prefix, titel, fertig in SPRACHEN:
            referenz = setup_block(install_section(prefix, "pihole"), "pihole")
            self.assertIn(URL, referenz)
            self.assertIn(FINGERABDRUCK, referenz)
            self.assertIn(f"minimum={MINIMUM}\n", referenz)
            self.assertIn(fertig, referenz)
            for sid in IDS:
                with self.subTest(prefix=prefix, sid=sid):
                    section = install_section(prefix, sid)
                    self.assertIn(titel, section)
                    self.assertEqual(section.count(f'data-copy="cmd-{sid}-setup"'), 1)
                    self.assertEqual(setup_block(section, sid), referenz)
                    if re.search(rf'id="cmd-{sid}-signed"', section):
                        self.assertLess(section.index(f'id="cmd-{sid}-setup"'), section.index(f'id="cmd-{sid}-signed"'))
                        start = unescape(section.split(f'id="cmd-{sid}-signed"', 1)[1].split("</code>", 1)[0])
                        self.assertIn(f"bash {STARTER} {sid}", start)

    @unittest.skipUnless(shutil.which("bash"), "Bash erforderlich")
    def test_setup_prueft_download_und_erhaelt_hoeheren_mindeststand(self):
        for prefix, _, fertig in SPRACHEN:
            with self.subTest(prefix=prefix), tempfile.TemporaryDirectory() as tmp:
                self.pruefe_setup(prefix, fertig, Path(tmp))

    def pruefe_setup(self, prefix, fertig, root):
        block = setup_block(install_section(prefix, "pihole"), "pihole")
        starter = root / STARTER.lstrip("/")
        policy = root / CONFIG.lstrip("/") / "minimum-release"
        starter.parent.parent.mkdir(parents=True)
        policy.parent.parent.mkdir(parents=True)
        block = block.replace(STARTER, "." + STARTER).replace(CONFIG, "." + CONFIG)
        attrappe = f"""curl() {{
  [[ ${{*: -1}} == '{URL}' && ${{@: -3:1}} == --output ]] || return 2
  cp -- start-download.sh "${{@: -2:1}}"
}}
"""
        if getattr(os, "geteuid", lambda: -1)() != 0:
            block = block.replace("[[ $EUID == 0 ]]", "[[ -n $EUID ]]")
            attrappe += """chown() { :; }
stat() { printf '0 %s\n' "$(command stat -c '%a' -- "${@: -1}")"; }
"""
        if os.name == "nt":
            # Git Bash hat kein util-linux-flock und keine Linux-Dateirechte.
            attrappe += "flock() { :; }\n"
        (root / "attrappe.sh").write_text(attrappe, encoding="utf-8", newline="\n")
        (root / "start-download.sh").write_bytes(SCRIPT)

        def ausfuehren(befehl):
            return subprocess.run([shutil.which("bash")], input=(befehl + "\n").encode("utf-8"), cwd=root,
                                  env={**os.environ, "BASH_ENV": "./attrappe.sh", "LC_ALL": "C"}, capture_output=True, timeout=15)

        falscher_hash = block.replace(FINGERABDRUCK, "0" * 64)
        abbruch = ausfuehren(falscher_hash)
        self.assertNotEqual(abbruch.returncode, 0)
        self.assertIn(b"did NOT match", abbruch.stderr)
        self.assertEqual(abbruch.stdout, b"")
        self.assertFalse(policy.exists())
        self.assertEqual(list(starter.parent.iterdir()), [])

        erfolg = ausfuehren(block)
        self.assertEqual(erfolg.returncode, 0, erfolg.stderr)
        self.assertEqual(erfolg.stdout.decode("utf-8").strip(), fertig)
        self.assertEqual(starter.read_bytes(), SCRIPT)
        self.assertEqual(policy.read_bytes(), f"{MINIMUM}\n".encode())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(policy.stat().st_mode), 0o644)
            self.assertEqual(stat.S_IMODE(policy.parent.stat().st_mode), 0o755)
            if os.geteuid() == 0:
                self.assertEqual((policy.stat().st_uid, policy.stat().st_gid), (0, 0))
                self.assertEqual((policy.parent.stat().st_uid, policy.parent.stat().st_gid), (0, 0))

        policy.write_bytes(f"{MINIMUM - 1}\n".encode())
        erfolg = ausfuehren(block)
        self.assertEqual(erfolg.returncode, 0, erfolg.stderr)
        self.assertEqual(policy.read_bytes(), f"{MINIMUM}\n".encode())

        hoeher = f"{MINIMUM + 1}\n".encode()
        policy.write_bytes(hoeher)
        erfolg = ausfuehren(block)
        self.assertEqual(erfolg.returncode, 0, erfolg.stderr)
        self.assertEqual(policy.read_bytes(), hoeher)

        abbruch = ausfuehren(falscher_hash)
        self.assertNotEqual(abbruch.returncode, 0)
        self.assertEqual(list(starter.parent.iterdir()), [starter])
        self.assertEqual(starter.read_bytes(), SCRIPT)
        self.assertEqual(policy.read_bytes(), hoeher)
