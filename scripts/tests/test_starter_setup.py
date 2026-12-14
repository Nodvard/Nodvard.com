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
COMMIT = json.loads((ROOT / "scripts/freigabe.json").read_text(encoding="utf-8"))["commit"]


def release_datei(pfad):
    return subprocess.check_output(["git", "show", f"{COMMIT}:{pfad}"], cwd=ROOT)


SCRIPT = release_datei("scripts/start.sh")
FINGERABDRUCK = sha256(SCRIPT).hexdigest()
MANIFEST = json.loads(release_datei("scripts/manifest.json"))
MINIMUM = MANIFEST["release"]
URL = f"https://raw.githubusercontent.com/Nodvard/Nodvard.com/{COMMIT}/scripts/start.sh"
KATALOG = json.loads((ROOT / "scripts/katalog.json").read_text(encoding="utf-8"))
IDS = [e["id"] for e in KATALOG["skripte"] if e.get("getestet") or e.get("veroeffentlicht") is True]
STARTER = "/usr/local/lib/nodvard-scripts/start.sh"
CONFIG = "/etc/nodvard-scripts"
STATE = "/var/lib/nodvard-scripts"
POLICY = f"{CONFIG}/minimum-release"
LOCK = f"{STATE}/lock"
SPRACHEN = (
    ("", "Erster Einsatz auf diesem Knoten? Starter einmal einrichten", "Starter eingerichtet"),
    ("en/", "First use on this node? Set up the starter", "Starter configured"),
)


def install_section(prefix, sid):
    page = (ROOT / prefix / f"scripts/{sid}.html").read_text(encoding="utf-8")
    return re.search(r'<section[^>]+id="install".*?</section>', page, re.S)[0]


def setup_block(section, sid):
    return unescape(re.search(rf'<code id="cmd-{sid}-setup">(.*?)</code>', section, re.S)[1])


class StarterSetupTests(unittest.TestCase):
    def test_detailseiten_bieten_den_schnellstart_und_einen_aufklappbaren_setup_block(self):
        for prefix, titel, fertig in SPRACHEN:
            referenz = setup_block(install_section(prefix, "pihole"), "pihole")
            self.assertIn('quelle=https://raw.githubusercontent.com/Nodvard/Nodvard.com\n', referenz)
            self.assertIn(f""""$quelle"/'{COMMIT}/scripts/start.sh'""", referenz)
            self.assertIn(FINGERABDRUCK, referenz)
            self.assertIn(f"minimum={MINIMUM}\n", referenz)
            self.assertIn(fertig, referenz)
            for sid in IDS:
                with self.subTest(prefix=prefix, sid=sid):
                    section = install_section(prefix, sid)
                    if sid in {"deck-lxc", "deck-compose", "dock-compose"} and sid not in MANIFEST["entries"]:
                        self.assertNotIn(titel, section)
                        self.assertNotIn(f'data-copy="cmd-{sid}-setup"', section)
                        continue
                    self.assertIn(titel, section)
                    self.assertRegex(section, r'<details [^>]+id="starter-einrichten"><summary>')
                    self.assertEqual(section.count(f'data-copy="cmd-{sid}-setup"'), 1)
                    self.assertEqual(setup_block(section, sid), referenz)
                    if re.search(rf'id="cmd-{sid}-signed"', section):
                        self.assertLess(section.index(f'id="cmd-{sid}-signed"'), section.index(f'id="cmd-{sid}-setup"'))
                        self.assertNotIn('href="#starter-einrichten"', section)
                        start = unescape(section.split(f'id="cmd-{sid}-signed"', 1)[1].split("</code>", 1)[0])
                        self.assertIn(f"bash {STARTER} {sid}", start)

    @unittest.skipUnless(shutil.which("bash"), "Bash erforderlich")
    def test_setup_prueft_download_und_erhaelt_hoeheren_mindeststand(self):
        for prefix, _, fertig in SPRACHEN:
            with self.subTest(prefix=prefix), tempfile.TemporaryDirectory() as tmp:
                self.pruefe_setup(prefix, fertig, Path(tmp))

    def vorbereiten(self, root, prefix=""):
        block = setup_block(install_section(prefix, "pihole"), "pihole")
        for pfad in (STARTER.rsplit("/", 1)[0], CONFIG, STATE):
            (root / pfad.lstrip("/")).parent.mkdir(parents=True, exist_ok=True)
        for pfad in (STARTER, CONFIG, STATE):
            block = block.replace(pfad, "." + pfad)
        # Die relativen Testpfade beginnen im temporären Wurzelverzeichnis.
        block = block.replace("dir=/ teil", "dir=./ teil").replace("${ziel#/}", "${ziel#./}")
        flock = '  command flock "$@" || return\n' if os.name != "nt" else ""
        attrappe = f"""curl() {{
  [[ ${{*: -1}} == '{URL}' && ${{@: -3:1}} == --output ]] || return 2
  cp -- start-download.sh "${{@: -2:1}}"
}}
flock() {{
  [[ $* == '-x 9' && '.{LOCK}' -ef /dev/fd/9 ]] || return 2
{flock}  if [[ -n ${{SETUP_MINIMUM_UNTER_SPERRE:-}} ]]; then
    printf '%s\\n' "$SETUP_MINIMUM_UNTER_SPERRE" > '.{POLICY}'
  fi
}}
stat() {{
  local pfad=${{@: -1}}
  if [[ $pfad == "${{SETUP_UNSICHERER_PFAD:-}}" ]]; then
    printf '%s\\n' "$SETUP_UNSICHERE_RECHTE"
  elif [[ $EUID != 0 ]]; then
    printf '0 %s\\n' "$(command stat -c '%a' -- "$pfad")"
  else
    command stat "$@"
  fi
}}
"""
        if getattr(os, "geteuid", lambda: -1)() != 0:
            block = block.replace("[[ $EUID == 0 ]]", "[[ -n $EUID ]]")
            attrappe += "chown() { :; }\n"
        (root / "attrappe.sh").write_text(attrappe, encoding="utf-8", newline="\n")
        (root / "start-download.sh").write_bytes(SCRIPT)

        def ausfuehren(befehl, **umgebung):
            return subprocess.run([shutil.which("bash")], input=(befehl + "\n").encode("utf-8"), cwd=root,
                                  env={**os.environ, **umgebung, "BASH_ENV": "./attrappe.sh", "LC_ALL": "C"},
                                  capture_output=True, timeout=15)

        return block, ausfuehren

    def pruefe_setup(self, prefix, fertig, root):
        block, ausfuehren = self.vorbereiten(root, prefix)
        starter = root / STARTER.lstrip("/")
        policy = root / POLICY.lstrip("/")
        lock = root / LOCK.lstrip("/")

        falscher_hash = block.replace(FINGERABDRUCK, "0" * 64)
        abbruch = ausfuehren(falscher_hash)
        self.assertNotEqual(abbruch.returncode, 0)
        self.assertIn(b"did NOT match", abbruch.stderr)
        self.assertEqual(abbruch.stdout, b"")
        self.assertFalse(policy.exists())
        self.assertFalse(lock.exists())
        self.assertEqual(list(starter.parent.iterdir()), [])

        erfolg = ausfuehren(block)
        self.assertEqual(erfolg.returncode, 0, erfolg.stderr)
        self.assertEqual(erfolg.stdout.decode("utf-8").strip(), fertig)
        self.assertEqual(starter.read_bytes(), SCRIPT)
        self.assertEqual(policy.read_bytes(), f"{MINIMUM}\n".encode())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(policy.stat().st_mode), 0o644)
            self.assertEqual(stat.S_IMODE(policy.parent.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(lock.parent.stat().st_mode), 0o700)
            if os.geteuid() == 0:
                self.assertEqual((policy.stat().st_uid, policy.stat().st_gid), (0, 0))
                self.assertEqual((policy.parent.stat().st_uid, policy.parent.stat().st_gid), (0, 0))
                self.assertEqual((lock.parent.stat().st_uid, lock.parent.stat().st_gid), (0, 0))

        lock.write_bytes(b"beibehalten\n")
        lock_stat = lock.stat()
        policy.write_bytes(f"{MINIMUM - 1}\n".encode())
        policy_stat = policy.stat()
        erfolg = ausfuehren(block)
        self.assertEqual(erfolg.returncode, 0, erfolg.stderr)
        self.assertEqual(policy.read_bytes(), f"{MINIMUM}\n".encode())
        self.assertFalse(os.path.samestat(policy_stat, policy.stat()))

        hoeher = f"{MINIMUM + 1}\n".encode()
        policy.write_bytes(f"{MINIMUM - 1}\n".encode())
        policy_stat = policy.stat()
        erfolg = ausfuehren(block, SETUP_MINIMUM_UNTER_SPERRE=str(MINIMUM + 1))
        self.assertEqual(erfolg.returncode, 0, erfolg.stderr)
        self.assertEqual(policy.read_bytes(), hoeher)
        self.assertTrue(os.path.samestat(policy_stat, policy.stat()))
        self.assertTrue(os.path.samestat(lock_stat, lock.stat()))
        self.assertEqual(lock.read_bytes(), b"beibehalten\n")

        abbruch = ausfuehren(falscher_hash)
        self.assertNotEqual(abbruch.returncode, 0)
        self.assertEqual(list(starter.parent.iterdir()), [starter])
        self.assertEqual(starter.read_bytes(), SCRIPT)
        self.assertEqual(policy.read_bytes(), hoeher)

    @unittest.skipUnless(shutil.which("bash"), "Bash erforderlich")
    def test_setup_lehnt_unsichere_vorfahren_ab(self):
        for pfad, rechte in (("./", "1 755"), ("./usr", "1 755"), ("./usr/local", "0 775"),
                            ("./usr/local/lib", "0 757"), ("./etc", "0 775"),
                            ("./var", "1 755"), ("./var/lib", "0 757")):
            with self.subTest(pfad=pfad, rechte=rechte), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                block, ausfuehren = self.vorbereiten(root)
                abbruch = ausfuehren(block, SETUP_UNSICHERER_PFAD=pfad, SETUP_UNSICHERE_RECHTE=rechte)
                self.assertNotEqual(abbruch.returncode, 0)
                self.assertIn(b"Unsicheres Verzeichnis", abbruch.stderr)
                for ziel in (STARTER, POLICY, LOCK):
                    self.assertFalse((root / ziel.lstrip("/")).exists())

    @unittest.skipUnless(shutil.which("bash"), "Bash erforderlich")
    def test_setup_folgt_keinem_symlink_in_einem_vorfahren(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            block, ausfuehren = self.vorbereiten(root)
            vorfahr = root / "usr/local"
            umleitung = root / "umleitung"
            vorfahr.rename(umleitung)
            if os.name == "nt":
                # Git Bash kann ohne Windows-Symlink-Recht einen POSIX-Link anlegen.
                subprocess.run([shutil.which("bash"), "-c", "ln -s -- ../umleitung usr/local && [[ -L usr/local ]]"],
                               cwd=root, env={**os.environ, "MSYS": "winsymlinks:lnk"}, check=True, timeout=15)
            else:
                vorfahr.symlink_to(umleitung, target_is_directory=True)
            abbruch = ausfuehren(block)
            self.assertNotEqual(abbruch.returncode, 0)
            self.assertIn(b"Unsicheres Verzeichnis", abbruch.stderr)
            self.assertEqual(list((umleitung / "lib").iterdir()), [])
