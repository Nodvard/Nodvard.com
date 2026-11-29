# Bericht zur Skriptoberfläche

## Umsetzung

- Der zweisprachige Katalog bietet eine Suche nach Namen, Kategorien, Ports und Images. Sie berücksichtigt Teilwörter, Groß- und Kleinschreibung, Umlaute und Bindestriche. Kategorie, Typ, Echttest und Sortierung werden in der URL gespeichert. Die Zurück-Taste stellt den vorherigen Filterzustand wieder her.
- Karten und kompakte Liste verwenden dieselben Angaben. Die Ansicht wird im Browser gemerkt. Zunächst erscheinen bis zu 24 Treffer. Weitere Treffer lassen sich abschnittsweise laden. Die Kategorieseiten und die beiden Einstiegsbereiche werden beim Bauen aus dem Katalog erzeugt. Alle 17 Kategorien sind pro Sprache in der Sitemap.
- Der Generator bietet höchstens acht gruppierte Vorschläge, die per Pfeiltasten, Enter und Escape bedienbar sind, und eine zweistufige Kategorieauswahl. Ohne JavaScript führen aufklappbare Kategorien zu den Anleitungen mit Standardbefehlen. Für die Installer unter `scripts/ct/` lassen sich Ressourcen, Netzwerk, Speicher und app-eigene Felder bearbeiten. Leere Angaben für CT-ID und Speicher werden auf dem Knoten interaktiv abgefragt.
- Alle 31 Detailseiten je Sprache verlinken den Generator mit ausgewähltem Skript. Die drei eigenständigen Deck- und Dock-Installationswege öffnen dort ihre Standardbefehle. Bei den übrigen 28 Installern ist die Konfiguration bearbeitbar. Die Minecraft-EULA wird bei jedem Aufruf ausdrücklich bestätigt. Änderungen am qBittorrent-Webport erscheinen in der Skriptkarte und den Befehlen.
- Die Detailseiten zeigen Rücklink, Brotkrumen, den Ausführungsort vor dem ersten Befehl, den getesteten Download-Commit, die kopierbare Prüfsumme, die Dienstadresse und den ersten Einrichtungsschritt. Je nach Bestand folgen bis zu vier ähnliche Skripte derselben Kategorie. Die verwendete Proxmox-VE-Version und Architektur des Deck-LXC-Echttests waren aus den vorliegenden Belegen nicht ermittelbar.

Die Bedienung der Combobox orientiert sich am W3C-Muster. Die Referenzsammlung wurde zum Vergleich angesehen. [WAI-ARIA Authoring Practices](https://www.w3.org/WAI/ARIA/apg/patterns/combobox/) · [Community Scripts](https://community-scripts.org/scripts)

## Prüfungen

| Prüfung | Ergebnis |
| --- | --- |
| `python tools/pruefe.py` | 165 HTML-Seiten und 162 Sitemap-URLs geprüft |
| Python-Tests der Katalogwerkzeuge | 13 bestanden |
| Node-Tests für Suche, Generator, App-Felder und IPv4-Regeln | 5 bestanden |
| LXC-Tests und Echttest-Attrappen | 127 und 13 bestanden |
| Chromium 156 | 102 Skriptseiten bei 375, 390 und 1440 px ohne horizontalen Seitenüberlauf |

Im Browser geprüft wurden Suche, Filter, Trefferlimit, Nachladen, Sortierung, Ansichtswechsel mit Reload und Zurücknavigation. Für den Generator wurden Tastaturauswahl, Touch-Auswahl, Kategorieauswahl, Direktlink, Wiederherstellung von Werten, Live-Fehler, Zurücksetzen, Zwischenablage und die Auswahl ohne JavaScript geprüft. Die Layoutprüfung lief mit aktivierter Einstellung für reduzierte Bewegung. Die Browserläufe erfolgten lokal. Firefox, Safari, Screenreader, eine vollständige WCAG-Prüfung und neue Installationen auf einem echten Proxmox-Knoten waren nicht Teil der Prüfung.

## Lasttest mit 500 Einträgen

Die 469 zusätzlichen Einträge lagen ausschließlich im lokalen Testordner. In Chromium wurden bei 1440 px je Sprache 50 Suchläufe mit zehn Suchbegriffen gemessen. Die Zeit bis zum Layout umfasst Filterung, Aufbau der Treffer und die Layoutberechnung.

| Sprache | Katalog-HTML | Suchindex separat | Suche Median / P95 | Bis zum Layout Median / P95 |
| --- | ---: | ---: | ---: | ---: |
| Deutsch | 47.289 B | 618.146 B | 4,6 / 6,8 ms | 13,8 / 18,9 ms |
| Englisch | 46.586 B | 614.212 B | 4,2 / 6,8 ms | 12,4 / 17,4 ms |

Als gzip-Datei misst der Suchindex 78.020 B auf Deutsch und 71.234 B auf Englisch. Die HTML-Größe liegt je Sprache unter 300 KB.

## Bilder und Übergabe

Die 204 PNGs liegen im Worktree unter `.ux2-work/ux2-bilder/` und sind in [ux2-bilder.zip](ux2-bilder.zip) zusammengefasst. Der im Auftrag genannte Ordner `C:\Users\melon\Nodvard\codex\ux2-bilder\` war für diese Sitzung schreibgeschützt. Katalog, Generator, Pi-hole und die Netzwerkkategorie sind in voller Seitenhöhe aufgenommen. Die übrigen Seiten zeigen den ersten Bildschirm.

| Seite | Deutsch | Englisch |
| --- | --- | --- |
| Katalog | [1440](.ux2-work/ux2-bilder/de/katalog-1440.png) · [390](.ux2-work/ux2-bilder/de/katalog-390.png) | [1440](.ux2-work/ux2-bilder/en/katalog-1440.png) · [390](.ux2-work/ux2-bilder/en/katalog-390.png) |
| Generator | [1440](.ux2-work/ux2-bilder/de/generator-1440.png) · [390](.ux2-work/ux2-bilder/de/generator-390.png) | [1440](.ux2-work/ux2-bilder/en/generator-1440.png) · [390](.ux2-work/ux2-bilder/en/generator-390.png) |
| Pi-hole | [1440](.ux2-work/ux2-bilder/de/pihole-1440.png) · [390](.ux2-work/ux2-bilder/de/pihole-390.png) | [1440](.ux2-work/ux2-bilder/en/pihole-1440.png) · [390](.ux2-work/ux2-bilder/en/pihole-390.png) |
| Netzwerk | [1440](.ux2-work/ux2-bilder/de/kategorie-netzwerk-1440.png) · [390](.ux2-work/ux2-bilder/de/kategorie-netzwerk-390.png) | [1440](.ux2-work/ux2-bilder/en/kategorie-netzwerk-1440.png) · [390](.ux2-work/ux2-bilder/en/kategorie-netzwerk-390.png) |

Die Änderungen liegen im Worktree auf `web/scripts-ux2`. Git konnte dort keine Index-Sperrdatei anlegen. Der Commit von Nico Benks ist im [Git-Bundle](nodvard-scripts-ux2.bundle) auf Basis von `d807190` enthalten. Es wurde nichts gepusht.
