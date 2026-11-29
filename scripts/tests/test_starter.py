import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shlex
import shutil
import ssl
import subprocess
import sys
import tempfile
from threading import Thread
import time
import unittest


STARTER = Path(__file__).resolve().parents[1] / "start.sh"
ORIGIN = "https://raw.githubusercontent.com/Nodvard/Nodvard.com"
COMMIT = "a" * 40
BASH = shutil.which("bash")
GIT_WERKZEUGE = ()
if os.name == "nt":
    git_bash = Path(os.environ["ProgramFiles"]) / "Git/usr/bin/bash.exe"
    if git_bash.is_file():
        BASH = str(git_bash)
        GIT_WERKZEUGE = (git_bash.parents[2] / "mingw64/bin", git_bash.parent)


def bash_path(pfad):
    posix = pfad.as_posix()
    return "/" + posix[0].lower() + posix[2:] if pfad.drive else posix


@unittest.skipUnless(BASH and shutil.which("openssl"), "Bash und OpenSSL erforderlich")
class StarterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = self.tmp / COMMIT / "scripts"
        (self.repo / "lib").mkdir(parents=True)
        (self.repo / "ct").mkdir()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.marker = self.tmp / "gestartet"
        self.key = self.tmp / "key.pem"
        self.ssl("genpkey", "-algorithm", "ED25519", "-out", self.key)
        self.pub = self.ssl("pkey", "-in", self.key, "-pubout").decode().strip()
        self.installer = self.repo / "ct/test.sh"
        self.installer.write_bytes(b'printf "%s\\n" "$NS_AKTION" >> "$MARKER"\n')
        self.lib = self.repo / "lib/lxc.sh"
        self.lib.write_bytes(b"# Bibliothek\n")
        self.tool("python3", f"exec {shlex.quote(Path(sys.executable).as_posix())} \"$@\"\n")
        if os.name == "nt":
            self.tool("flock", "exit 0\n")
        self.tool("curl", f"""set -euo pipefail
[[ $1 == -q ]]
case " $* " in
  *" --proto =https --proto-redir =https --tlsv1.2 "*) ;;
  *) exit 5 ;;
esac
if [[ ${{REPLY_HTTP_REDIRECT:-0}} == 1 ]]; then
  printf 'HTTP-Umleitung verweigert\\n' >&2
  exit 1
fi
while [[ $1 != --output ]]; do shift; done
[[ $3 == -- ]]
path=${{4#"{ORIGIN}/"}}
cp -- {shlex.quote(self.tmp.as_posix())}/"$path" "$2"
""")

    def ssl(self, *args):
        return subprocess.run(["openssl", *map(str, args)], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

    def tool(self, name, body):
        path = self.bin / name
        path.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8", newline="\n")
        path.chmod(0o700)

    def publish(self, release=2, expires=None):
        manifest = {
            "schema": 1,
            "release": release,
            "expires": int(time.time()) + 3600 if expires is None else expires,
            "lxc_sha256": hashlib.sha256(self.lib.read_bytes()).hexdigest(),
            "entries": {"test": {"kind": "lxc", "sha256": hashlib.sha256(self.installer.read_bytes()).hexdigest()}},
        }
        path = self.repo / "manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.ssl("pkeyutl", "-sign", "-inkey", self.key, "-rawin", "-in", path,
                 "-out", self.repo / "manifest.json.sig")

    def run_starter(self, action="install", origin=ORIGIN, **extra):
        script = STARTER.read_text(encoding="utf-8")
        script = script.replace("NODVARD_SCRIPTS_PUB", self.pub)
        werkzeuge = ":".join(bash_path(pfad) for pfad in (self.bin, *GIT_WERKZEUGE))
        script = script.replace("export PATH=/usr/sbin:/usr/bin:/sbin:/bin",
                                f"export PATH={shlex.quote(werkzeuge)}:$PATH")
        script = script.replace("state=/var/lib/nodvard-scripts",
                                "state=" + shlex.quote((self.tmp / "state").as_posix()))
        script = script.replace("[[ $EUID == 0 ]]", "[[ $EUID -ge 0 ]]")
        script = script.replace("== 0:700", '== "$EUID:700"')
        if os.name == "nt":
            script = script.replace(' && $(stat -c \'%u:%a\' -- "$state") == "$EUID:700"', "")
            script = script.replace("mktemp -d /tmp/nodvard-start.XXXXXXXX",
                                    "mktemp -d " + shlex.quote((self.tmp / "start.XXXXXXXX").as_posix()))
        script = script.replace(ORIGIN, origin)
        target = self.tmp / "start.sh"
        target.write_text(script, encoding="utf-8", newline="\n")
        env = dict(os.environ, NS_RELEASE_COMMIT=COMMIT, MARKER=self.marker.as_posix(), **extra)
        return subprocess.run([BASH, "--noprofile", "--norc", target.as_posix(), "test", action],
                              env=env, capture_output=True, timeout=30, encoding="utf-8", errors="replace")

    def abbruch(self, meldung):
        ergebnis = self.run_starter()
        self.assertNotEqual(ergebnis.returncode, 0, ergebnis)
        self.assertIn(meldung, ergebnis.stderr, ergebnis)
        self.assertFalse(self.marker.exists())

    def test_start_und_replay(self):
        self.publish()
        result = self.run_starter("update")
        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.marker.read_text(encoding="utf-8"), "update\n")
        self.marker.unlink()
        self.publish(release=1)
        self.abbruch("Älterer Release-Stand")

    def test_falsche_signatur(self):
        self.publish()
        (self.repo / "manifest.json.sig").write_bytes(bytes(64))
        self.abbruch("Signatur fehlt oder ist ungültig")

    def test_fehlende_signatur(self):
        self.publish()
        (self.repo / "manifest.json.sig").unlink()
        self.abbruch("Download fehlgeschlagen: manifest.sig")

    def test_abgelaufen(self):
        self.publish(expires=int(time.time()) - 60)
        self.abbruch("Freigabe ist abgelaufen")

    def test_falscher_hash(self):
        self.publish()
        self.lib.write_bytes(b"# Changed\n")
        self.abbruch("SHA-256-Prüfung fehlgeschlagen")

    def test_http_umleitung_attrappe(self):
        self.publish()
        result = self.run_starter(REPLY_HTTP_REDIRECT="1")
        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("HTTP-Umleitung verweigert", result.stderr)
        self.assertFalse(self.marker.exists())

    def test_http_umleitung(self):
        self.publish()
        (self.bin / "curl").unlink()
        if GIT_WERKZEUGE:
            mitgeliefert = GIT_WERKZEUGE[0]
            openssl_curl = mitgeliefert / "libcurl-openssl-4.dll"
            if openssl_curl.is_file():
                # Test-CA und Git-for-Windows' OpenSSL-Transport lokal zusammen verwenden.
                shutil.copyfile(mitgeliefert / "curl.exe", self.bin / "curl.exe")
                shutil.copyfile(openssl_curl, self.bin / "libcurl-4.dll")
        cert, key = self.tmp / "tls.pem", self.tmp / "tls-key.pem"
        self.ssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                 "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
                 "-keyout", key, "-out", cert)
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                seen.append(self.path)
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/unzulassig")
                self.end_headers()

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            server.socket = context.wrap_socket(server.socket, server_side=True)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                result = self.run_starter(origin=f"https://127.0.0.1:{server.server_port}",
                                          CURL_CA_BUNDLE=cert.as_posix(), NO_PROXY="127.0.0.1")
            finally:
                server.shutdown()
                thread.join()
        if os.name == "nt" and "SEC_E_NO_CREDENTIALS" in result.stderr:
            self.skipTest("Das lokale Windows-curl kann keine Schannel-Anmeldedaten laden.")
        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("Protocol", result.stderr)
        self.assertIn("disabled", result.stderr)
        self.assertEqual(seen, [f"/{COMMIT}/scripts/manifest.json"])
        self.assertFalse(self.marker.exists())
