"""Fotografiert eine anonyme Weboberfläche eines frischen Echttest-CTs."""

import http.client
import io
import ipaddress
import os
import shutil
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urljoin, urlsplit

DEMO = "demo.nodvard.local"


def aufnehmen(ziel, ct, ip, port, pfad, schema):
    ip = str(ipaddress.IPv4Address(ip))
    if schema not in {"http", "https"} or not 0 < port < 65536:
        raise ValueError("Ungültige Adresse für die Aufnahme.")
    chromium = shutil.which("chromium") or shutil.which("chromium-browser")
    cwebp = shutil.which("cwebp")
    if not chromium or not cwebp:
        raise ValueError("Für Echttest-Bilder werden Chromium und cwebp benötigt.")
    demo_host = DEMO if port == 80 else f"{DEMO}:{port}"
    origin = f"http://{demo_host}"
    gast = ["pct", "exec", ct, "--"] if ip == "127.0.0.1" else []
    basis = [*gast, "curl", "-q", "--noproxy", "*", "-sS", "--max-time", "8", "--max-filesize",
             "16000000", "-i", "-H", "Accept-Encoding: identity"]
    if schema == "https":
        basis.append("--insecure")

    def holen(pfad, host):
        antwort = subprocess.run([*basis, "-H", f"Host: {host}:{port}",
                                   f"{schema}://{ip}:{port}{pfad}"],
                                  check=True, stdout=subprocess.PIPE, timeout=12).stdout
        # HTTPResponse verarbeitet den Status und die Header, auch bei Chunked Encoding.
        class Antwort:
            def makefile(self, *args):
                return io.BytesIO(antwort)

        response = http.client.HTTPResponse(Antwort())
        response.begin()
        # curl hat eine eventuelle Transfer-Kodierung bereits entfernt.
        response.chunked = False
        return response, response.read()

    def weiterleitung(pfad, location):
        if not location:
            return None
        url = urlsplit(urljoin(origin + pfad, location))
        if (url.scheme not in {"http", "https"} or url.hostname not in {DEMO, ip}
                or url.port not in {None, port} or url.username is not None):
            return None
        return url._replace(scheme="http", netloc=demo_host).geturl()

    def webseite(host):
        seite = pfad
        for _ in range(8):
            antwort, _ = holen(seite, host)
            if 200 <= antwort.status < 300:
                return antwort.headers.get_content_type() in {"text/html", "application/xhtml+xml"}
            uri = weiterleitung(seite, antwort.getheader("Location")) if 300 <= antwort.status < 400 else None
            if not uri:
                return False
            seite = urlsplit(uri)._replace(scheme="", netloc="", fragment="").geturl()
        return False

    host = next((host for host in (DEMO, ip) if webseite(host)), None)
    if host is None:
        raise ValueError("Keine anonyme HTML-Einstiegsseite erreichbar.")

    class Proxy(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            if (url.scheme != "http" or url.hostname != DEMO or (url.port or 80) != port or url.username is not None
                    or not url.path.startswith("/") or url.path.startswith("//")):
                self.send_error(403)
                return
            pfad = url._replace(scheme="", netloc="", fragment="").geturl()
            try:
                antwort, daten = holen(pfad, host)
                location = weiterleitung(pfad, antwort.getheader("Location"))
                if 300 <= antwort.status < 400 and not location:
                    self.send_error(403)
                    return
                self.send_response(antwort.status)
                self.send_header("Content-Type", antwort.getheader("Content-Type", "application/octet-stream"))
                self.send_header("Content-Length", str(len(daten)))
                if location:
                    self.send_header("Location", location)
                self.end_headers()
                self.wfile.write(daten)
            except (OSError, ValueError, http.client.HTTPException, subprocess.SubprocessError):
                self.close_connection = True

        def log_message(self, *args):
            pass

    with tempfile.TemporaryDirectory(prefix="nodvard-bild-") as temp, ThreadingHTTPServer(("127.0.0.1", 0), Proxy) as proxy:
        png = Path(temp) / "ansicht.png"
        browser = [chromium]
        if os.geteuid() == 0:
            from pwd import getpwnam

            konto = getpwnam("nobody")
            os.chown(temp, konto.pw_uid, konto.pw_gid)
            browser = ["runuser", "-u", konto.pw_name, "--", "env", f"HOME={temp}", chromium]
        server = Thread(target=proxy.serve_forever, daemon=True)
        server.start()
        try:
            subprocess.run([*browser, "--headless", "--disable-dev-shm-usage",
                            "--disable-background-networking", "--no-first-run", "--hide-scrollbars",
                            "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-bypass-list=<-loopback>",
                            f"--proxy-server=http://127.0.0.1:{proxy.server_port}",
                            f"--user-data-dir={temp}/profil", "--window-size=1280,800",
                            "--force-device-scale-factor=1", "--virtual-time-budget=8000",
                            f"--unsafely-treat-insecure-origin-as-secure={origin}",
                            f"--screenshot={png}", origin + pfad], check=True, timeout=40)
            subprocess.run([cwebp, "-quiet", "-metadata", "none", "-q", "85", str(png), "-o", str(ziel)],
                           check=True, timeout=15)
        finally:
            proxy.shutdown()
            server.join()


if __name__ == "__main__":
    ziel, ct, ip, port, pfad, schema = sys.argv[1:]
    try:
        aufnehmen(Path(ziel), ct, ip, int(port), pfad, schema)
    except (OSError, ValueError, http.client.HTTPException, subprocess.SubprocessError) as fehler:
        Path(ziel).unlink(missing_ok=True)
        sys.exit(f"Echttest-Bild fehlt. {fehler}")
