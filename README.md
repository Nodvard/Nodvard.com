# nodvard.com

Das ist der Quelltext der Webseite [nodvard.com](https://nodvard.com).

Dort stellen wir **Nodvard Deck** (ein Cockpit für dein Homelab) und **Nodvard Dock** (Docker auf allen deinen Servern in einer Oberfläche) vor.

- Nodvard Deck: https://github.com/Nodvard/deck
- Nodvard Dock: https://github.com/Nodvard/Dock
- Nodvard Scripts: Installer für Proxmox VE und Docker Compose, siehe [scripts/README.md](scripts/README.md) und [nodvard.com/scripts](https://nodvard.com/scripts/)
- Fragen und Ideen: im Discord, der Link steht auf der Webseite

Fehler auf der Webseite gefunden? Schreib uns an kontakt@nodvard.com.

Mit `python tools/pruefe.py` prüfst du lokale Links, Sprungziele, Bildtexte, Kopierziele und die Sitemap.

Die Bilder der Sitemaps (`<image:image>`) werden aus den Seiten erzeugt: `python -B tools/sitemap_bilder.py` trägt jedes Inhaltsbild unter `assets/img/` ein, das auf einer Seite mit Bildtext eingebunden ist. `tools/pruefe.py` meldet, wenn die Einträge nicht mehr zu den Seiten passen.

Die Datei [`llms.txt`](llms.txt) (Format nach llmstxt.org) fasst die Webseite in kurzer Textform zusammen. Sie wird von Hand gepflegt; bei einem neuen Release die Versionsnummer darin mit anpassen.

## Starter-Fingerabdruck

Die [Sicherheitsseite](scripts/docs/sicherheit.html) beschreibt die Einmal-Einrichtung auf dem Proxmox-Knoten. Den kopierbaren Block findest du im Reiter „Installieren“ der jeweiligen Skript-Detailseite.

Wer die Webseite übernimmt, könnte auch den Block „Einmal einrichten“ ändern. Prüfe den Starter vor dem Ausführen wie auf der Detailseite unter „Starter selbst prüfen“ beschrieben und vergleiche die Datei mit dem Release-Fingerabdruck auf X (@Nodvard).

Der Fingerabdruck gehört zur Datei [`scripts/start.sh`](scripts/start.sh) in diesem Stand. Berechne den Wert deiner heruntergeladenen Datei mit `sha256sum start.sh`. Für einen früheren Stand nutze die zugehörigen [Release-Notizen](https://github.com/Nodvard/Nodvard.com/releases). README, Webseite und Release-Notizen liegen im selben Repository; gegen eine Übernahme des Repositorys selbst schützt dieser Vergleich nicht. Hebe einen geprüften `start.sh` auf und vergleiche neue Versionen zusätzlich mit dem Fingerabdruck, den wir zu jedem Release auf X (@Nodvard) veröffentlichen.

<!-- starter-sha256 -->
SHA-256 (`scripts/start.sh`): `70607e1918d7cacee15e96178dc3924da3e749bea6cb3b26421c8f0141ccd774`
<!-- /starter-sha256 -->
