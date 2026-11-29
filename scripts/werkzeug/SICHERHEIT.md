# Freigaben für Nodvard Scripts

## Freigabeschlüssel und Starter

Chat 1 beziehungsweise Nico ersetzt den Platzhalter `NODVARD_SCRIPTS_PUB` in `scripts/start.sh` durch den öffentlichen Ed25519-Schlüssel im PEM-Format. Veröffentliche den geprüften Starter und seinen SHA-256-Wert über einen unabhängig kontrollierten Kanal. Betreiber beziehen den Starter von dort und vergleichen seine Prüfsumme vor der ersten Verwendung. Der Starter und der Web-Befehl werden in einer vertrauenswürdigen Root-Shell ausgeführt.

Setze `minimum_release` im separat verteilten Starter bei Bedarf auf den ältesten noch zulässigen Stand. Vergib Release-Nummern zentral und aufsteigend. Pro Release-Nummer wird genau ein Manifest signiert. Der Host speichert die höchste verifizierte Nummer und den Manifest-Hash unter `/var/lib/nodvard-scripts/accepted`. Ein neuer Host verwendet den Mindeststand des Starters und seine UTC-Uhr. Prüfe beide beim Provisionieren. Bei Schlüsselwechsel verteile einen neuen Starter über denselben unabhängigen Kanal.

## Prüfung und Offline-Signatur

1. Kopiere den freigegebenen Werkzeugstand aus einem separat geprüften Commit in ein eigenes Verzeichnis. Installiere dort mit `npm ci --ignore-scripts --prefix scripts/werkzeug` den festgelegten YAML-Parser. Lege den Kandidaten in ein anderes Verzeichnis. Wähle die nächste Release-Nummer und eine kurze UTC-Ablaufzeit.
2. Prüfe aus dem Werkzeugverzeichnis den Kandidaten. Vergleiche die Image-Digests und Quellen. Prüfe verfügbare Upstream-Signaturen oder Attestierungen und halte im Release-Review fest, welche Nachweise fehlen. Freigaben für Änderungen an Bibliothek, Starter, Vorlage oder Prüfern erfolgen mit separater Codeprüfung. Der PR-Workflow verwendet ausschließlich Werkzeuge aus dem Base-Commit von `main`.

   ~~~sh
   python3 -B scripts/werkzeug/einreichung_pruefen.py --basis "$PWD" --kandidat "$KANDIDAT"
   python3 -B scripts/werkzeug/manifest_daten.py --basis "$PWD" --kandidat "$KANDIDAT" \
     --release "$RELEASE_NUMMER" --ablauf "$ABLAUF_UTC" --ausgabe "$TRANSFER/manifest.json"
   ~~~

3. Übertrage genau diese Manifestdatei als Daten in die Signierumgebung. Verwende dort eine vorab freigegebene Kopie von `signieren.py`, einen vertrauenswürdigen OpenSSL-Befehl und den außerhalb der Checkouts verwahrten Schlüssel. Das Programm benötigt Manifestdatei und Schlüsselpfad. Der Kandidatenbaum bleibt außerhalb der Signierumgebung.

   ~~~sh
   cd /opt/nodvard-freigabewerkzeug
   python3 -I signieren.py /transfer/manifest.json /geschuetzt/ed25519.pem
   ~~~

4. Lege `manifest.json` und die binäre Datei `manifest.json.sig` zusammen mit den geprüften Artefakten unter `scripts/` in einen Release-Commit. Kontrolliere die Dateihashes im Commit. Veröffentliche diesen Commit. Trage seine vollständige ID in einem nachfolgenden Website-Commit in `scripts/freigabe.json` ein und führe `python3 tools/katalog_erzeugen.py` aus. Die Website erzeugt Starter-Befehle mit diesem Commit. Prüfe die erzeugten Seiten vor Veröffentlichung.
5. Starte den Wächter aus einem freigegebenen Checkout mit der vollständigen Website-Commit-ID und dem unabhängig bezogenen öffentlichen Schlüssel.

   ~~~sh
   python3 -B scripts/werkzeug/live_waechter.py --web-stand "$WEB_COMMIT" \
     --schluessel /opt/nodvard-freigabewerkzeug/ed25519.pub
   ~~~

## Externe Deck- und Dock-Einträge

Für die Compose-Einträge legst du die geprüfte und normalisierte Datei unter `scripts/release/<id>.yml` ab. Prüfe die Herkunft gegen den gepinnten Upstream-Commit und erfasse die effektiven Images als feste Referenzen mit Digest. Die Datei muss innerhalb der Compose-Positivliste allein lauffähig sein. Der Starter übergibt die geprüfte Datei und `/opt/<id>` als Projektverzeichnis an Compose. Zur Aufnahme von Deck-LXC überführe den Installationsablauf in eine geprüfte lokale Deklaration und übertrage den Katalogeintrag auf den erzeugten lokalen Installer. Bis die jeweiligen Laufzeit-Images belegt und die Artefakte geprüft sind, bleibt auf diesen Seiten der fortgeschrittene Weg.
