# Mitmachen bei Nodvard Scripts

*English version below.*

Nodvard Scripts sind Installer für Apps auf Proxmox. Über das [Formular](https://nodvard.com/scripts/einreichen.html) kannst du ein Skript wünschen oder einen selbst geschriebenen und getesteten Compose-Vorschlag über Discord oder GitHub einreichen.

## So schlägst du Änderungen am Katalog per Pull Request vor

1. Öffne einen Pull Request im Repository dieser Webseite (`Nodvard/Nodvard.com`). Ein Skript je Pull Request.
2. Lege `scripts/einreichungen/<id>.json` mit `name`, `cores`, `memory` (MiB), `disk` (GiB), `port` (Host-Port oder 0), `first_step` und `compose` (YAML-Text) an.
3. Installiere die Prüferabhängigkeit mit `npm ci --ignore-scripts --prefix scripts/werkzeug` und erzeuge den Installer mit `python3 scripts/werkzeug/einreichung_pruefen.py --erzeugen <id>`. Ergänze den Katalogeintrag mit den SHA-256-Werten von Installer und Bibliothek und prüfe mit `python3 scripts/werkzeug/einreichung_pruefen.py`.

4. Erzeuge für sichtbare Änderungen die Web-Dateien mit dem [geschützten Basisstand](werkzeug/SICHERHEIT.md#einreichungsprüfung-und-schutz-von-main). Füge die erzeugten Änderungen zum selben Pull Request hinzu.

## Regeln

- **Echttest vor der Aufnahme:** Nach Prüfung und Merge läuft die Einreichung im Nachttest auf einem echten Proxmox-Knoten. Das Datum des bestandenen Tests steht nach der Aufnahme im Katalog.
- **Offizielle Images:** Gib jeden Dienst mit festem Versions-Tag und SHA-256-Digest an. Compose erlaubt Portzuordnungen und Volumes unter `/opt/<id>`. Optionale Variablennamen stehen als Liste in `x-nodvard-env`. Dienste können die daraus erzeugte Datei mit `env_file: [.nodvard.env]` einbinden.
- **Eigener Code:** Reiche nur Code ein, den du selbst geschrieben hast oder der unter einer Lizenz steht, die zur MIT-Lizenz passt, mit Quellenangabe.
- **Lizenz:** Beiträge stehen unter der MIT-Lizenz (siehe `scripts/LICENSE`). Nodvard Deck selbst bleibt unter PolyForm Noncommercial 1.0.0.

---

# Contributing to Nodvard Scripts

Nodvard Scripts are installers for apps on Proxmox. Use the [form](https://nodvard.com/en/scripts/einreichen.html) to request a script or submit a Compose setup you wrote and tested through Discord or GitHub.

## How to propose catalog changes in a pull request

1. Open a pull request in the repository of this website (`Nodvard/Nodvard.com`). One script per pull request.
2. Add `scripts/einreichungen/<id>.json` with `name`, `cores`, `memory` (MiB), `disk` (GiB), `port` (host port or 0), `first_step` and `compose` (YAML text).
3. Install the validation dependency with `npm ci --ignore-scripts --prefix scripts/werkzeug` and generate the installer with `python3 scripts/werkzeug/einreichung_pruefen.py --erzeugen <id>`. Add the catalog entry with the SHA-256 hashes of the installer and library, then run `python3 scripts/werkzeug/einreichung_pruefen.py`.

4. For visible changes, regenerate the web files with the [protected base revision](werkzeug/SICHERHEIT.md#einreichungsprüfung-und-schutz-von-main). Include the generated changes in the same pull request.

## Rules

- **Real test before inclusion:** After review and merge, the submission runs in the nightly test on a real Proxmox node. Once the submission is listed, the catalog shows the date when it passed.
- **Official images:** Use a fixed version tag and SHA-256 digest for each service. Compose supports port mappings and volumes under `/opt/<id>`. List optional variable names in `x-nodvard-env`. Services can use the file generated from these names with `env_file: [.nodvard.env]`.
- **Your own code:** Only submit code you wrote yourself or code under a license that fits the MIT license, with its source named.
- **License:** Contributions are under the MIT license (see `scripts/LICENSE`). Nodvard Deck itself stays under PolyForm Noncommercial 1.0.0.
