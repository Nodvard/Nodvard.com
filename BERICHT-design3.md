# Nodvard Scripts · Designrunde 3

Worktree `Nodvard-design3`, Zweig `web/scripts-design3`, Ausgangsstand `e7fc990`. Argons Bewertung von 6/10 bezieht sich auf die Aufnahmen vor der zweiten Designrunde.

## Umgesetzt

- Detailseiten und Generator öffnen mit einem Schnellstart-Befehl. Er lädt die Datei, prüft sie mit `sha256sum --check --strict` und startet sie nur bei Erfolg. Der zweite Reiter enthält vier Schritte mit Dateiansicht und Probelauf beziehungsweise Compose-Vorschau.
- Die Terminalblöcke zeigen den Shell-Prompt, heben Variablennamen dezent hervor und integrieren den Kopierknopf. Der kopierte Text enthält die ausführbaren Zeilenumbrüche und beginnt mit dem Befehl. In der Doku stehen Wartungsbeispiele einzeln zum Kopieren.
- Über, Installation, Hinweise und erste Schritte stehen frei im Hauptbereich. Die rechte Datenspalte enthält Image, Download-Commit und gegebenenfalls die getestete Produktversion. Der Prüfstreifen zeigt den grünen Statuspunkt und ein gleichmäßiges Raster. Der Skriptverlauf enthält die vorhandenen Verlaufseinträge.
- Alle 31 Karten haben neue deutsche und englische Kurztexte ohne Abschneiden und eine technische Fußzeile mit Ports, Kernen und RAM. Die drei Nodvard-Einträge tragen eine blaue Kante. Die Liste zeigt auf dem Handy ebenfalls die technischen Eckdaten.
- Die Kategorienübersicht zeigt die vorhandenen Logos und App-Namen. Bei Gruppierung erscheint die Vorschau samt weiterführendem Link nur für Gruppen mit mehr als acht Treffern. Filter mit null Treffern sind deaktiviert, solange sie nicht bereits gewählt sind. Leere Zähler verschwinden.
- Der Generator bietet sechs Schnellwahlen mit Logo an. Die Feldhilfe steht als Fragezeichen am Feldnamen. Am Desktop bleibt die Befehlsspalte beim Scrollen sichtbar. Auf dem Handy wechseln die Schaltflächen im Seitenfluss zwischen Einstellungen und Befehlen.
- GitHub steht beim Einreichen an erster Stelle. Die zweite Aktion kopiert den Text für Discord und bietet bei blockiertem Clipboard die Textauswahl an. Der aktive Reiter hat keine Textunterstreichung.
- In der Doku stehen Variablenname und Vorgabe kompakt in einer Zeile. Variablennamen bleiben zusammen. Die Fehlerfälle haben mehr Abstand.
- Auf dem Handy stehen App, Skript und Vorgaben direkt unter „Über“. Kategorie und Filter sowie Sortierung und Ansicht teilen sich je eine Zeile. Die Navigation hat Randabstand. Der aktive Navigationspunkt, die Primäraktion und die Fußzeile greifen Nodvards Gestaltung auf. Der Generator-Knopf heißt auf allen Detailseiten „Im Generator anpassen“.

## Schon erledigt

- Das durchgehende Raster war bereits die Startansicht. `?ansicht=liste` wurde schon ausgewertet. Der Browserlauf prüft beides auf Deutsch und Englisch.
- Alle 31 Logos lagen bereits lokal vor und wurden direkt geladen. Die Kürzel für ausgefallene Bilder waren vorhanden.
- Die Testnachweis-Leiste, die fest verankerten Downloads und die Probeläufe gab es bereits. Die einzelnen Kategorien hatten bereits einen eigenen Suchumfang, einen einzelnen Zähler und keine Auswahl zur Gruppierung.
- Sortierung und Ansicht waren bereits Auswahlfelder. Der mobile Generator-Umschalter stand schon im Seitenfluss. Die Adressen in den ersten Schritten hatten schon keinen zusätzlichen Abstand im HTML vor dem Satzpunkt.

## Bewusst nicht

- Die beiden Compose-Einträge weisen variable Kerne und variablen RAM aus. Ihre Ressourcenvorgaben hängen vom Docker-Host ab.
- Die Schaltfläche „Favoriten“ bietet auch bei leerer Liste Zugriff auf den Import. Ihr Zähler erscheint ab dem ersten gespeicherten Eintrag.
- Der Generator führt ohne JavaScript über Kategorien und Schnellwahl zu den Standardbefehlen auf den Detailseiten. Die individuellen Eingaben werden im Browser verarbeitet.

## Prüfung

- 207 Testfälle bestanden, darunter 24 Python-Tests, 21 Node-Tests, 147 Installer-Fälle und 15 Echttest-Attrappenfälle. Der Schnellstart-Test führt Detailseiten- und Generatorbefehle für LXC und Compose in Bash aus. Bei richtiger Prüfsumme wird der Start protokolliert, bei falscher Prüfsumme endet der Befehl vorher mit Fehler.
- `tools/pruefe.py` meldet 169 geprüfte HTML-Seiten und 166 Sitemap-URLs ohne Fehler. `git diff --check` meldet keine Leerraumfehler.
- Chromium prüfte 106 Seiten und 14 zusätzliche Ansichten bei 375, 390 und 1440 Pixeln ohne horizontalen Überlauf. Die Bedienungschecks liefen auf Deutsch und Englisch. Katalog, Kategorien, Detailseite, Generator-Einstieg, Doku und Einreichen wurden auch ohne JavaScript geprüft.
- Für den 500er-Lasttest liefen pro Sprache 50 Suchvorgänge mit 500 synthetischen Einträgen. Das 95. Perzentil einschließlich Layout lag bei 45,8 ms auf Deutsch und 36,4 ms auf Englisch. Die Gruppierung zeigte bei großen Kategorien höchstens acht Karten und den Link zur vollständigen Kategorie.
- 240 ganzseitige PNGs liegen in [design-bilder](./design-bilder), je 120 bei 390 und 1440 Pixeln.

## Git

Git konnte `index.lock` im schreibgeschützten Worktree-Index nicht anlegen. Die Änderungen liegen ungestaged im lokalen Worktree bei `e7fc990`. Die PNGs sind ungetrackt.
