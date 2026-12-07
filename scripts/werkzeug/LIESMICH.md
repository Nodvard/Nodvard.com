# Wartung der Nodvard Scripts

Für die Versionsprüfung und die Übernahme des Testdatums genügen Python 3.9 oder neuer und die Standardbibliothek.

## Images prüfen

Vom Repository-Ordner aus:

```bash
python3 -B scripts/werkzeug/versionen_pruefen.py \
  --bericht /var/tmp/nodvard-versionen.txt --patch /var/tmp/nodvard-versionen.patch
```

Die Prüfung liest öffentliche Tags über die OCI-Registry-APIs von Docker Hub, GHCR und Codeberg. Sie vergleicht numerische Versionen in derselben Image-Variante, beispielsweise Apache oder Alpine. Entwicklungs-Tags und Aliasse wie `latest` zählen dabei nicht als feste Versionen. Bei Datenbanken mit gesetzter `versionsserie` weist der Bericht auch auf neuere Serien hin. Externe Nodvard-Installer stehen im Bericht. Ihr Quellstand wird im jeweiligen Projekt gepflegt.

Der Patch ändert die ausgewählten Image-Tags sowie die Versionen und die Installer-Prüfsummen im Katalog. Er setzt `getestet` für geänderte Installer auf null. Der Checkout wird beim Erstellen des Patches nur gelesen. Ist der Patch leer, gibt es keine vorgeschlagenen Änderungen. Bei Registry- oder Prüfsummenfehlern meldet der Aufruf Exitcode 1 und schreibt auch die verfügbaren Teilergebnisse. Einen Patch vor dem Anwenden prüfen:

```bash
git apply --check /var/tmp/nodvard-versionen.patch
git apply /var/tmp/nodvard-versionen.patch
```

## Auf Proxmox testen

Auf dem Proxmox-Host in einer von root kontrollierten Arbeitskopie mit der offiziellen Nodvard.com-Remote als `origin` ausführen. Aktualisiere vor dem Lauf beide Remote-Tracking-Refs mit `git fetch origin`. `HEAD` muss in der Historie von `origin/main` liegen und der Runner muss bytegenau aus diesem Stand stammen. Die Hilfsprogramme kommen direkt aus demselben Git-Commit.

Ein Maintainer prüft vorab die Kandidaten und hinterlegt `scripts/echttest-inventar.json` mit `"schema": 1`, `"lib_sha256"` und einem Objekt `"installer"`, das jede freigegebene App-ID ihrem SHA-256-Wert zuordnet. Der Commit auf dem freigegebenen Fabrik-Zweig enthält das Inventar, den dazu passenden Katalog, die Installer und die Bibliothek. Übergib die vollständige ID dieses Commits. Der Runner prüft die Branch-Historie und die Dateihashes. Ohne App-IDs testet er alle Installer des Inventars.

Der Proxmox-Host ist ein einzelner Knoten. Der Installer selbst läuft als root auf diesem Host, um den unprivilegierten Wegwerf-Container anzulegen. Ein kompromittierter Werkzeugstand, ein kompromittiertes Maintainer-Konto oder ein übersehener Fehler im freigegebenen Installer kann daher den Proxmox-Host und seine anderen Gäste betreffen. Der CT isoliert die Anwendung. Die Freigabe im Fabrik-Zweig begrenzt, welcher Installer auf dem Host gestartet werden darf.

```bash
bash scripts/werkzeug/echttest.sh "$INVENTAR_COMMIT" /var/tmp/nodvard-echttests pihole mosquitto
```

Die ID des Wegwerf-Containers muss clusterweit frei sein. Der Test legt für jede App einen unprivilegierten LXC neu an. Dafür braucht er Internet, aktive Speicher und eine Netzwerkbrücke mit IPv4-DHCP oder einer statischen IPv4-Adresse. Standardwerte sind `local` für Vorlagen, `local-lvm` für Container und `vmbr0` als Bridge. Die Variablen `NS_TEMPLATE_STORAGE`, `NS_STORAGE` und `NS_BRIDGE` können diese Werte überschreiben. Für den statischen Betrieb übergib eine freie, für den Wegwerf-Container reservierte Adresse über `NS_IP` (mit CIDR), `NS_GATEWAY` und bei Bedarf `NS_DNS`, wie beim manuellen Installer. Jeder Test verwendet dieselbe Testadresse nacheinander.

Der Test installiert die gegen das Inventar geprüften Kopien aus dem übergebenen Commit. Er prüft den Dienst aus dem Katalog vor und nach einem CT-Neustart. Bei HTTP und HTTPS gelten Antworten mit 2xx, 3xx oder 401 als erreichbar. Der HTTPS-Test für Kopia akzeptiert das selbstsignierte Zertifikat und sendet keine Zugangsdaten. Die Probe für PostgreSQL, MariaDB und Minecraft öffnet eine TCP-Verbindung. Das Traefik-Dashboard und die Mosquitto-Diagnose prüft der Runner im LXC auf 127.0.0.1. Bei Zigbee2MQTT prüft der Lauf den Einrichtungsassistenten. Für die Geräteanbindung sind ein Ethernet-Koordinator und ein MQTT-Broker erforderlich.

Der Runner stoppt die Zeit vom Installerstart bis zur ersten erfolgreichen Dienstprobe und vom Beginn des Neustarts bis zur erneuten Antwort. Nach zwei Minuten Leerlauf liest er den RAM-Verbrauch aus dem CT-cgroup-Zähler, ersatzweise aus `free -m`. `df` misst die Belegung der CT-Platte. Die Containerzählung erfasst den LXC und die laufenden Container seines Compose-Projekts.

Der Runner misst nach zwei Minuten Leerlauf den belegten Arbeitsspeicher ohne Datei-Cache. Unter cgroup v2 addiert er `anon` und `kernel` aus `memory.stat`. Als Ausweichmethode verwendet er im CT die Spalte `used` von `free -m`.

Nach bestandener HTTP- oder HTTPS-Prüfung und der Ressourcenmessung installiert der Runner das Debian-Paket `chromium` im Wegwerf-CT. Chromium öffnet die Einstiegsseite über `127.0.0.1` mit einem frischen Profil. Der Host holt die Aufnahme mit `pct pull` und wandelt sie mit vorhandenem `cwebp` in WebP um. Ist `cwebp` nicht verfügbar oder scheitert die Umwandlung, bleibt das PNG erhalten. Die Datei hat 1280 × 800 Pixel und liegt neben `ergebnis.json`. TCP-Dienste und die Mosquitto-Diagnose erhalten keine Bilder. Die Aufnahme hat 120 Sekunden Zeit. Bei Fehler oder Zeitüberschreitung geht der Test mit der Neustartprüfung weiter.

Wenn der Lauf Minecraft enthält, gilt die Minecraft-EULA auch für den Testcontainer. Lies sie und setze bei Zustimmung ausdrücklich `NS_MINECRAFT_EULA=true` für den Runner. Ohne Zustimmung kannst du die übrigen App-IDs auswählen. Für qBittorrent übernimmt der Runner einen mit `NS_QBITTORRENT_WEBUI_PORT` gewählten Webport.

Der Runner räumt den von ihm angelegten CT nach jedem Test auf. Bei einer belegten CT-ID oder fehlgeschlagenen Bereinigung hält der Lauf an. Pro Durchlauf gibt es ein eigenes Verzeichnis mit App-Logs sowie ergebnis.json. Der Pfad zur JSON-Datei erscheint auf stdout. Sobald ein App-Test fehlschlägt, ist der abschließende Exitcode 1. Die JSON-Datei kann dennoch bestandene Tests enthalten.

## Nachttest vom Prüfrechner

Neue Skripte kommen über [Community-Einreichungen](../CONTRIBUTING.md) in die Sammlung. Einreichungen werden geprüft und gemergt, bevor sie nachts auf dem Testhost laufen. Die wöchentliche Versionsprüfung liefert Vorschläge für vorhandene Skripte. Nach Prüfung kommen die Versionsupdates zusammen mit den gemergten Einreichungen in das freigegebene Inventar im Fabrik-Zweig. [Ablauf der Fabrik](../fabrik/LIESMICH.md)

Der Prüfrechner startet den nächtlichen Echttest per SSH und holt die Ergebnisdatei zurück. Die Remote-Tracking-Refs müssen auf dem Proxmox-Host und dem Prüfrechner vorher aktualisiert sein. Das folgende Beispiel übergibt die vollständige ID des zuvor geprüften Inventars. `/pfad/zum/Checkout` ist der Checkout und `proxmox-host` der SSH-Host.

```bash
cd /pfad/zum/Checkout || exit 1
lauf=$(mktemp -d /var/tmp/nodvard-scripts.XXXXXXXX) || exit 1
rc=0
ergebnis=$(ssh root@proxmox-host "cd /pfad/zum/Checkout && bash scripts/werkzeug/echttest.sh '$INVENTAR_COMMIT' /var/tmp/nodvard-echttests") || rc=1
if [[ -n $ergebnis ]]; then
  scp "root@proxmox-host:$ergebnis" "$lauf/ergebnis.json" &&
    python3 -B scripts/werkzeug/katalog_testdatum.py "$lauf/ergebnis.json" || rc=1
else
  rc=1
fi
exit "$rc"
```

`aufnehmen.py` übernimmt Messungen und den Verlauf passender Tests anhand der SHA-256-Werte für Installer und Bibliothek. Der ältere Aufruf `katalog_testdatum.py` startet denselben Import. Ältere Messungen überschreiben keine neueren. Für die Übernahme müssen die lokalen Installer und die Bibliothek auf dem Prüfrechner zu den getesteten Hashes passen. Nach der Übernahme erzeugt `python3 -B tools/katalog_erzeugen.py` die Seiten neu.

Für die Veröffentlichung kopiere das WebP oder PNG neben die zugehörige `ergebnis.json`. Öffne es und prüfe, ob es die unveränderte Einstiegsseite zeigt und frei von echten Daten, Zugangsdaten und Heimnetz-Adressen ist. Gib anschließend die geprüfte App-ID frei. Wiederhole die Option für jedes geprüfte Bild.

```bash
python3 -B scripts/werkzeug/aufnehmen.py /var/tmp/nodvard-scripts/ergebnis.json --bild-freigeben pihole
```

## Umfang der LXC-Installer

- Gitea ist bereits durch den vorhandenen Forgejo-Installer abgedeckt.
- Immich kann CPU-basiert laufen. Für Docker im LXC verweist Immich bei Problemen auf eine unterstützte VM. Die Kombination aus Immich und dessen VectorChord-Datenbank im unprivilegierten Standard-LXC wurde hier nicht auf Proxmox verifiziert. [Systemanforderungen von Immich](https://docs.immich.app/install/requirements/)
- wg-easy benötigt NET_ADMIN und WireGuard-Unterstützung im Kernel des Proxmox-Knotens. Das offizielle Compose sieht zusätzlich SYS_MODULE und den Zugriff auf Kernelmodule vor. Die Standard-LXC-Konfiguration stellt diese Hostvoraussetzungen nicht sicher. [Installationsbeispiel von wg-easy](https://wg-easy.github.io/wg-easy/latest/examples/tutorials/basic-installation/)
