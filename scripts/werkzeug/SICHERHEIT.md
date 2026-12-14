# Freigaben für Nodvard Scripts

## Was wir nicht verhindern können

Wer die Webseite übernimmt, könnte den angezeigten Kopierbefehl ändern. Der Starter prüft die Signatur erst, wenn er läuft.

Der nächtliche Echttest vertraut unserem eigenen Repository. Einreichungen laufen erst nach Prüfung und Merge auf dem Testhost.

## Schlüssel und Mindeststand

Der öffentliche Ed25519-Schlüssel steht in `scripts/nodvard-scripts.pub` und in `scripts/start.sh`. Verteile den geprüften Starter, seinen SHA-256-Wert und die aktuelle Mindest-Release-Nummer über einen unabhängig von der Website kontrollierten Kanal. Betreiber vergleichen die Prüfsumme, legen den Starter in einem von root kontrollierten Ordner ab und hinterlegen die erhaltene Nummer als einzelne Dezimalzahl in `/etc/nodvard-scripts/minimum-release`. Das Verzeichnis und die Datei gehören root. Empfohlene Modi sind 0755 und 0644.

Aktualisiere diese Mindestnummer im Provisioning vor der Inbetriebnahme neuer Hosts und bei der Rücknahme älterer Freigaben. Halte beim Ersetzen der Datei auf einem Host mit laufenden Startern exklusiv dieselbe Sperre wie der Starter (`flock` auf `/var/lib/nodvard-scripts/lock`). Ersetze die Mindeststanddatei atomar und behalte die Sperrdatei bei. Sobald die Anhebung unter der Sperre geschrieben ist, gilt sie auch für wartende Aufrufe. Ohne die Mindeststanddatei verweigert der Starter die Ausführung. Der Host speichert zusätzlich die höchste akzeptierte Nummer samt Manifest-Hash in `/var/lib/nodvard-scripts/accepted`. Verwende eine korrekt gesetzte UTC-Uhr. Bei einem Schlüsselwechsel verteile den Starter und die Prüfsumme erneut über den unabhängigen Kanal.

## Prüfung und Offline-Signatur

1. Verwende einen separat freigegebenen Werkzeugstand und einen getrennten Kandidaten-Checkout. Installiere den festgelegten YAML-Parser mit `npm ci --ignore-scripts --prefix scripts/werkzeug`. Vergib aufsteigende Release-Nummern und verwende jede Nummer genau einmal. Der Erzeuger setzt `issued` auf die aktuelle UTC-Zeit. Die Höchstlaufzeit ab `issued` beträgt 30 Tage. Der Starter toleriert eine maximal um einen Tag vorausliegende Ausgabezeit.
2. Führe die Artefaktprüfung aus. Pflege die mit `--herkunft` übergebene JSON-Datei im geprüften Release-Review außerhalb des Kandidaten-Checkouts. Unter `signaturen` steht je Image-Repository ein Objekt mit `identity` und `issuer` des Upstream-Herausgebers. Ein freigegebenes `cosign` prüft die Signatur für den gepinnten Digest und diese exakte Identität. Unter `ausnahmen` steht je vollständiger Image-Referenz inklusive Tag und Digest eine Begründung mit Review-Verweis. Verwende Ausnahmen für explizit geprüfte Fälle ohne geeigneten Upstream-Nachweis. Das Manifest bindet jeden Nachweis an das konkrete Image. Ein fehlender oder fehlgeschlagener Nachweis sperrt die Freigabe. [Sigstore-Dokumentation](https://docs.sigstore.dev/cosign/verifying/verify/)

   ~~~sh
   python3 -B scripts/werkzeug/einreichung_pruefen.py --basis "$PWD" --kandidat "$KANDIDAT"
   python3 -B scripts/werkzeug/manifest_daten.py --basis "$PWD" --kandidat "$KANDIDAT" \
     --release "$RELEASE_NUMMER" --ablauf "$ABLAUF_UTC" --herkunft "$IMAGE_RICHTLINIE" \
     --ausgabe "$TRANSFER/manifest.json"
   ~~~

3. Übertrage die geprüfte Manifestdatei in die Signierumgebung und vergleiche dort ihren SHA-256-Wert mit dem im Review festgehaltenen Wert. Verwende dort die vorab freigegebenen Kopien von `signieren.py` und `freigabe_format.py`, ein vertrauenswürdiges OpenSSL und den außerhalb der Checkouts verwahrten Schlüssel. Der Signierer prüft Manifestformat, Herkunftseinträge und Gültigkeitszeitraum vor der Signatur.

   ~~~sh
   cd /opt/nodvard-freigabewerkzeug
   python3 -I signieren.py /transfer/manifest.json /geschuetzt/ed25519.pem
   ~~~

4. Lege `manifest.json` und `manifest.json.sig` mit den geprüften Artefakten unter `scripts/` in einen Release-Commit. Vergleiche seine Dateihashes mit dem Manifest und veröffentliche ihn. Verteile die neue Mindestnummer über den unabhängigen Kanal. Trage die vollständige ID des Release-Commits anschließend in `scripts/freigabe.json` ein, führe `python3 tools/katalog_erzeugen.py` aus und überprüfe die erzeugten Seiten vor der Veröffentlichung. Der Quellstand je Katalogeintrag zeigt auf den Commit mit dem aktuellen, zu `sha256` passenden Installer. Sofern nur der dokumentierte Echtteststand vorliegt, kennzeichnet die Detailseite den Quelltext als Archiv.
5. Veröffentliche das GitHub-Release zum signierten Release-Commit. Hänge die geprüfte Datei `start.sh` an und übernimm die erzeugte [Release-Notiz](../RELEASE-NOTES.md) in den Text auf GitHub. Vergleiche vor dem Veröffentlichen den SHA-256-Wert der angehängten Datei mit dem erzeugten Wert sowohl in der Release-Notiz als auch im [README](../../README.md#starter-fingerabdruck). Veröffentliche dieses README im Standardzweig. Betreiber können so die Prüfsumme und den Release-Commit direkt auf GitHub nachlesen.
6. Veröffentliche den SHA-256-Fingerabdruck von `scripts/start.sh` zusätzlich auf X (@Nodvard), damit er außerhalb dieses Repositorys nachprüfbar ist.
7. Starte den Wächter aus einem freigegebenen Checkout mit der vollständigen Website-Commit-ID und dem unabhängig bezogenen öffentlichen Schlüssel.

   ~~~sh
   python3 -B scripts/werkzeug/live_waechter.py --web-stand "$WEB_COMMIT" \
     --schluessel /opt/nodvard-freigabewerkzeug/ed25519.pub
   ~~~

## Einreichungsprüfung und Schutz von main

Der Maintainer richtet den Schutz ein, sobald der geprüfte Workflow und `CODEOWNERS` auf `main` stehen. In GitHub unter **Settings → Rules → Rulesets → New ruleset → New branch ruleset** einen aktiven Regelsatz für `main` anlegen. **Require a pull request before merging**, **Require review from Code Owners**, **Dismiss stale pull request approvals when new commits are pushed** und **Require status checks to pass** aktivieren. Nach dem ersten Lauf den Job `scripts-pruefen` aus GitHub Actions als Pflichtprüfung wählen und aktuelle Branches verlangen. Codeowners brauchen Schreibzugriff. Für Änderungen des Maintainers kann ein zweiter berechtigter Codeowner eingetragen werden, der das Review übernimmt. [GitHub-Dokumentation zum Branch-Schutz](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/managing-a-branch-protection-rule)

Der Einreichungscheck erlaubt Änderungen an `scripts/einreichungen/<id>.json`, `scripts/ct/<id>.sh`, `scripts/katalog.json` und den erzeugten Veröffentlichungsdateien. Verwende für die Ausgabe `python3 -B tools/katalog_erzeugen.py` aus dem geschützten Basis-Commit. Zum PR gehören die dadurch geänderten deutschen und englischen Skriptseiten, Katalogdaten, RSS-Feeds und die Sitemap. Der Check übernimmt die Einreichungsdaten in eine Kopie des Basisstands, erzeugt die Web-Ausgabe mit dessen Werkzeugen und vergleicht sie bytegenau mit dem PR. Generator, Vorlagen, allgemeines JavaScript und Workflow bleiben geschützt. Für die Übernahme gelten derselbe Pflichtcheck und das Codeowner-Review.

## LXC-Aktualisierung

Das Update erneuert die Compose-Datei aus dem geprüften Installer. Datenverzeichnisse und vorgesehene Zugangsdaten bleiben bestehen. Für Grafana, Homepage, Nextcloud und Paperless werden nur die für die jeweilige Vorlage vorgesehenen Schlüssel aus `.env` übernommen. qBittorrent übernimmt den vorhandenen numerischen Webport oder den explizit gesetzten Wert aus `NS_QBITTORRENT_WEBUI_PORT`. Individuelle Änderungen an der Compose-Datei gehören vor dem Update in eine Sicherung. Prüfe sie nach dem Update separat.

## Externe Deck- und Dock-Einträge

Prüfe die Dateien gegen den im Katalog gepinnten Upstream-Commit. Lege die geprüfte, normalisierte Compose-Datei unter `scripts/release/<id>.yml` ab. Sie muss allein lauffähig sein und alle Laufzeit-Images als gepinnte Digests enthalten. Der Starter übergibt die geprüfte Datei mit leerer Compose-Env-Datei und festem Projektverzeichnis. Zur Freigabe von Deck-LXC muss der Installationsablauf in eine geprüfte lokale Deklaration überführt werden, damit der Release-Prozess alle Laufzeit-Images erfassen kann. Bis zur Freigabe bieten die Seiten den Quelltext aus dem festen Upstream-Commit an. Der Starter nutzt nur die signierte, normalisierte Datei. Vor dem Start prüft er die effektiven Images und für jede Bind-Mount-Quelle sämtliche Pfadbestandteile unter dem von root kontrollierten Projektverzeichnis.
