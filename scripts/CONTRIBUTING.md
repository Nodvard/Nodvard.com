# Mitmachen bei Nodvard Scripts

*English version below.*

Nodvard Scripts sind Installer für Apps auf Proxmox. Über das [Formular](https://nodvard.com/scripts/einreichen.html) kannst du ein Skript wünschen oder einen selbst geschriebenen und getesteten Compose-Vorschlag über Discord oder GitHub einreichen.

## So schlägst du Änderungen am Katalog per Pull Request vor

1. Öffne einen Pull Request im Repository dieser Webseite (`Nodvard/Nodvard.com`). Ein Skript je Pull Request.
2. Lege das Skript unter `scripts/ct/<id>.sh` an und nimm einen Eintrag in `scripts/katalog.json` auf. `scripts/README.md` beschreibt den Aufbau und die Prüfsummen.
3. Lass `bash -n`, ShellCheck und `scripts/tests/test-lxc.sh` laufen, wie in `scripts/README.md` beschrieben.

## Regeln

- **Echttest vor der Aufnahme:** Nodvard probiert jedes Skript auf einem echten Proxmox-Knoten aus, bevor es in der Liste steht. Das Datum des Tests steht im Katalog. Ohne Echttest erscheint kein Skript auf der Webseite.
- **Offizielle Images in fester Version:** Das Skript nutzt das offizielle Image der App mit einem festen Versions-Tag, nie `latest`.
- **Kein fremder Code per Pipe:** Kein `curl | bash` aus fremden Quellen. Was das Skript lädt, ist am Skript selbst prüfbar, zum Beispiel über eine Prüfsumme.
- **Eigener Code:** Reiche nur Code ein, den du selbst geschrieben hast oder der unter einer Lizenz steht, die zur MIT-Lizenz passt, mit Quellenangabe.
- **Lizenz:** Beiträge stehen unter der MIT-Lizenz (siehe `scripts/LICENSE`). Nodvard Deck selbst bleibt unter PolyForm Noncommercial 1.0.0.

---

# Contributing to Nodvard Scripts

Nodvard Scripts are installers for apps on Proxmox. Use the [form](https://nodvard.com/en/scripts/einreichen.html) to request a script or submit a Compose setup you wrote and tested through Discord or GitHub.

## How to propose catalog changes in a pull request

1. Open a pull request in the repository of this website (`Nodvard/Nodvard.com`). One script per pull request.
2. Put the script at `scripts/ct/<id>.sh` and add an entry to `scripts/katalog.json`. `scripts/README.md` describes the structure and the checksums.
3. Run `bash -n`, ShellCheck and `scripts/tests/test-lxc.sh` as described in `scripts/README.md`.

## Rules

- **Real test before inclusion:** Nodvard tries every script on a real Proxmox node before it is listed. The date of the test is in the catalog. Without a real test, no script appears on the website.
- **Official images in a fixed version:** The script uses the official image of the app with a fixed version tag, never `latest`.
- **No foreign code through a pipe:** No `curl | bash` from foreign sources. What the script downloads can be checked from the script itself, for example with a checksum.
- **Your own code:** Only submit code you wrote yourself or code under a license that fits the MIT license, with its source named.
- **License:** Contributions are under the MIT license (see `scripts/LICENSE`). Nodvard Deck itself stays under PolyForm Noncommercial 1.0.0.
