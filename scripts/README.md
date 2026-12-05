# Nodvard Scripts

Die Installer unter `ct/` laufen als root in der Shell eines Proxmox-VE-Knotens. Der Knoten braucht Internetzugang, aktiven Speicher für Debian-13-Vorlagen und Container sowie eine Netzwerkbrücke mit IPv4-DHCP oder statischer IPv4-Konfiguration. Die Apps, ihre Ports, Ressourcen und Prüfsummen stehen im [Katalog](katalog.json).

## Start auf dem Proxmox-Knoten

Führe beim ersten Mal auf jedem Proxmox-Knoten den Block „Einmal einrichten (nur beim ersten Mal)“ im Reiter „Installieren“ der Detailseite als root aus. Der Block lädt `start.sh` vom festen GitHub-Release-Commit, prüft SHA-256 und legt die Datei unter `/usr/local/lib/nodvard-scripts/start.sh` ab. Er legt `/etc/nodvard-scripts/minimum-release` an oder hebt einen niedrigeren Wert auf die Nummer des signierten Releases an. Sobald „Starter eingerichtet“ erscheint, kannst du den Startbefehl kopieren.

Der [Befehlsgenerator](https://nodvard.com/scripts/generator.html) zeigt die Befehle und die vollständige Commit-ID eines signierten Releases an. Auf den Detailseiten steht der Quelltext unter „Details“. Der [Freigabeablauf](werkzeug/SICHERHEIT.md) beschreibt die Schlüssel- und Release-Verteilung.

Bei interaktiver Eingabe übernimmt Enter den angezeigten Wert. Für einen unbeaufsichtigten Trockenlauf gib alle abgefragten Werte mit. Passe die CT-ID, Speicher und Netzwerkbrücke an deinen Knoten an.

```bash
NS_CTID=123 NS_HOSTNAME=pihole NS_TEMPLATE_STORAGE=local NS_STORAGE=local-lvm \
NS_CORES=1 NS_MEMORY=1024 NS_DISK=8 NS_BRIDGE=vmbr0 NS_DRY_RUN=1 \
NS_REMOVE_ON_ERROR=0 NS_RELEASE_COMMIT="$RELEASE_COMMIT" bash /usr/local/lib/nodvard-scripts/start.sh pihole
```

Der Trockenlauf nutzt den vorhandenen Proxmox-Vorlagenkatalog und zeigt die geplanten Änderungen an. Mit `NS_DRY_RUN=0` führst du die Installation aus. Nach einem Fehler löscht `NS_REMOVE_ON_ERROR=1` den in diesem Lauf angelegten Container. Ohne Einstellung fragt der Installer im Terminal nach. Ohne Terminal oder mit `NS_REMOVE_ON_ERROR=0` bleibt der Container für die Fehlersuche erhalten.

Ohne Netzwerkinformationen nutzt der Installer DHCP. Für eine feste Adresse setze `NS_IP` als IPv4-CIDR und `NS_GATEWAY` als andere Hostadresse im selben Subnetz. Übergib optional `NS_DNS` als einzelnen IPv4-Nameserver. Ohne diese Angabe übernimmt Proxmox die Nameserver-Vorgabe des Knotens. Das Adresspaar muss zu der gewählten Bridge passen.

```bash
NS_IP=192.0.2.10/24 NS_GATEWAY=192.0.2.1 NS_DNS=192.0.2.53 \
NS_RELEASE_COMMIT="$RELEASE_COMMIT" bash /usr/local/lib/nodvard-scripts/start.sh pihole
```

## Was wir nicht verhindern können

Wer die Webseite übernimmt, könnte auch den Block „Einmal einrichten“ ändern. Prüfe den Starter vor dem Ausführen wie auf der Detailseite unter „Starter selbst prüfen“ beschrieben und vergleiche die Datei mit dem Release-Fingerabdruck auf X (@Nodvard).

Wer die Webseite übernimmt, könnte den angezeigten Kopierbefehl ändern. Der Starter prüft die Signatur erst, wenn er läuft. Ein veränderter Befehl könnte deshalb schon beim Einfügen beliebigen Code als root ausführen, und Download-Link und Vergleichswert ließen sich auf ein anderes Repository umlenken. Unter „Starter selbst prüfen“ auf jeder Detailseite steht, wie du den heruntergeladenen Starter mit dem Fingerabdruck im [GitHub-README](../README.md#starter-fingerabdruck) oder in den [Release-Notizen](https://github.com/Nodvard/Nodvard.com/releases) vergleichst. README, Webseite und Release-Notizen liegen im selben Repository; gegen dessen Übernahme schützt der Vergleich nicht. Hebe einen geprüften `start.sh` auf und vergleiche neue Versionen auch mit dem Fingerabdruck, den wir zu jedem Release auf X (@Nodvard) veröffentlichen.

Der nächtliche Echttest vertraut unserem eigenen Repository. Einreichungen laufen erst nach Prüfung und Merge auf dem Testhost. Wer den angenommenen Stand des Repositorys kontrolliert, kann Installer und Prüfsummen gemeinsam ändern; der Test führt den Installer als root auf dem Proxmox-Host aus. Neue Skripte kommen über [Community-Einreichungen](CONTRIBUTING.md) in die Sammlung. Der Nachttest prüft auch Versionsupdates vorhandener Skripte. [Ablauf der Fabrik](fabrik/LIESMICH.md)

## Einstellungen für einzelne Apps

- **Ollama und Open WebUI** laufen im selben Compose-Projekt. Die Weboberfläche ist auf Port 8080 erreichbar und spricht Ollama intern an. Wähle ein Modell passend zum verfügbaren RAM. Für GPU-Betrieb müssen Proxmox und Docker Zugriff auf die GPU erhalten.
- **qBittorrent** nutzt standardmäßig Port 8080 für die Weboberfläche. Mit `NS_QBITTORRENT_WEBUI_PORT=9080 NS_RELEASE_COMMIT="$RELEASE_COMMIT" bash start.sh qbittorrent` setzt du den Webport auf 9080. BitTorrent nutzt Port 6881 für TCP und UDP.
- **Kopia** startet mit HTTPS und einem selbstsignierten Zertifikat. Das Repository unter `/opt/kopia/repository` liegt zunächst auf der Containerplatte. Für Backups bei Ausfall dieser Platte brauchst du einen separaten Datenträger oder ein externes Repository.
- **Minecraft** erfordert eine ausdrückliche Zustimmung. Lies die [Minecraft-EULA](https://www.minecraft.net/eula) und starte bei Zustimmung mit `NS_MINECRAFT_EULA=true bash minecraft.sh`. Die Abfrage gilt auch für den Trockenlauf.
- **Traefik** bindet das Dashboard im LXC an `127.0.0.1:8080`. Prüfe es im Container mit `curl http://127.0.0.1:8080/dashboard/`. Weitere Router legst du als Dateien unter `/opt/traefik/dynamic/` ab.

## Prüfen und veröffentlichen

```bash
for script in scripts/lib/*.sh scripts/ct/*.sh scripts/tests/*.sh scripts/werkzeug/*.sh; do
  bash -n "$script" || exit 1
done
shellcheck -x -P SCRIPTDIR scripts/lib/*.sh scripts/ct/*.sh scripts/tests/*.sh scripts/werkzeug/*.sh
bash scripts/tests/test-lxc.sh
bash scripts/tests/test-echttest.sh
python3 -B -m unittest discover -s scripts/tests -p 'test_*.py'
```

Nach Änderungen an der Bibliothek berechne ihre SHA-256-Prüfsumme mit `sha256sum scripts/lib/lxc.sh` neu und übernimm sie in alle App-Skripte. Trage anschließend die SHA-256-Prüfsummen der Bibliothek und der App-Skripte neu im Katalog ein und veröffentliche sie zusammen mit der Bibliothek. Die Prüfsummen beziehen sich auf die Dateien mit LF-Zeilenenden.

Der Generator verwendet einen festen Download-Commit, wenn die Datei im Commit zur aktuellen SHA-256-Prüfsumme passt. Bei lokalen Änderungen verweist er auf die veröffentlichte Skriptdatei mit der Prüfsumme im Download-Befehl des Generators. Der Deck-LXC-Installer ermittelt seine Image-Version zur Laufzeit. Bei den beiden Compose-Dateien beschreibt `version` den Image-Tag aus der Datei. Mit `test_version` kann die im Echttest verwendete Produktversion separat angegeben werden. Bis zum Echttest bleibt `getestet` auf `null`. Die Website zeigt Einträge mit gesetztem Testdatum. Einen Eintrag ohne Echttest kannst du mit `veroeffentlicht: true` und gesetztem `geaendert` ausdrücklich veröffentlichen.

Im Katalog gibt `typ` die Installationsart an (`lxc`, `vm`, `docker` oder `proxmox-werkzeug`). `herkunft` steuert das Abzeichen des Eintrags (`nodvard` oder `community`). Aktualisiere `geaendert` bei inhaltlichen Änderungen und `getestet` nach einem Echttest, jeweils im Format `JJJJ-MM-TT`. Optionale `hinweise_de` und `hinweise_en` enthalten kurze Hinweise als Text oder Liste. Erzeuge die Seiten, Sitemap und RSS-Feeds mit `python -B tools/katalog_erzeugen.py` im Repository-Ordner. Dieser Aufruf verwendet die lokalen Logos und den gespeicherten App-Datenstand. Mit `python -B tools/katalog_erzeugen.py --aktualisieren` fragt der Generator zusätzlich die Veröffentlichungen und Sterne ab und holt die Logos. Bei vielen Abfragen lässt sich das GitHub-API-Limit mit `GITHUB_TOKEN` erhöhen.

Die [Wartungswerkzeuge](werkzeug/LIESMICH.md) prüfen Image-Versionen, testen die Installer auf Proxmox und übernehmen Testdaten.

`skripte` enthält die Katalogeinträge. `hinzugefuegt` bestimmt die Reihenfolge im RSS-Feed und bei „Neueste“. Pro Eintrag gehören App-Lizenz, Webseiten-, Doku- und Repository-Link sowie drei bis fünf Sätze je Sprache in `beschreibung_lang_de` und `beschreibung_lang_en`. Die IDs in `beliebte_einstiege` steuern die Vorschläge beim Öffnen der Schnellsuche. `erster_schritt_de` und `erster_schritt_en` beschreiben die Einrichtung nach dem ersten Start.

Optionale `generator_felder` sind öffentlich teilbare Einstellungen des jeweiligen Installers. Gib je Feld den Variablennamen `name`, `label_de/en` und `help_de/en` an. `kind: "integer"` unterstützt `default`, `min`, `max` und `exclude`. `kind: "consent"` übergibt `value` erst nach aktiver Zustimmung und speichert die Zustimmung nicht im Link. Erzeuge nach Änderungen die Seiten und prüfe die Generatorregeln mit `node --test scripts/tests/test_generator.cjs`.

