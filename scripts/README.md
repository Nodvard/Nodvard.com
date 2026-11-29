# Nodvard Scripts

Die Installer unter `ct/` laufen als root in der Shell eines Proxmox-VE-Knotens. Der Knoten braucht Internetzugang, aktiven Speicher für Debian-13-Vorlagen und Container sowie eine Netzwerkbrücke mit IPv4-DHCP oder statischer IPv4-Konfiguration. Die Apps, ihre Ports, Ressourcen und Prüfsummen stehen im [Katalog](katalog.json).

## Start auf dem Proxmox-Knoten

Lies zuerst den [Installer](ct/pihole.sh) und die [LXC-Bibliothek](lib/lxc.sh). Nach Veröffentlichung auf nodvard.com lädt dieser Befehl Pi-hole und startet den Installer. Ersetze für eine andere App `pihole` durch ihre ID aus dem Katalog.

```bash
curl -fsSLo pihole.sh https://nodvard.com/scripts/ct/pihole.sh && bash pihole.sh
```

Bei interaktiver Eingabe übernimmt Enter den angezeigten Wert. Für einen unbeaufsichtigten Trockenlauf gib alle abgefragten Werte mit. Passe die CT-ID, Speicher und Netzwerkbrücke an deinen Knoten an.

```bash
NS_CTID=123 NS_HOSTNAME=pihole NS_TEMPLATE_STORAGE=local NS_STORAGE=local-lvm \
NS_CORES=1 NS_MEMORY=1024 NS_DISK=8 NS_BRIDGE=vmbr0 NS_DRY_RUN=1 \
NS_REMOVE_ON_ERROR=0 bash pihole.sh
```

Der Trockenlauf nutzt den vorhandenen Proxmox-Vorlagenkatalog und zeigt die geplanten Änderungen an. Mit `NS_DRY_RUN=0` führst du die Installation aus. Nach einem Fehler löscht `NS_REMOVE_ON_ERROR=1` den in diesem Lauf angelegten Container. Ohne Einstellung fragt der Installer im Terminal nach. Ohne Terminal oder mit `NS_REMOVE_ON_ERROR=0` bleibt der Container für die Fehlersuche erhalten.

Ohne Netzwerkinformationen nutzt der Installer DHCP. Für eine feste Adresse setze `NS_IP` als IPv4-CIDR und `NS_GATEWAY` als andere Hostadresse im selben Subnetz. Übergib optional `NS_DNS` als einzelnen IPv4-Nameserver. Ohne diese Angabe übernimmt Proxmox die Nameserver-Vorgabe des Knotens. Das Adresspaar muss zu der gewählten Bridge passen.

```bash
NS_IP=192.0.2.10/24 NS_GATEWAY=192.0.2.1 NS_DNS=192.0.2.53 bash pihole.sh
```

## Einstellungen für einzelne Apps

- **Ollama und Open WebUI** laufen im selben Compose-Projekt. Die Weboberfläche ist auf Port 8080 erreichbar und spricht Ollama intern an. Wähle ein Modell passend zum verfügbaren RAM. Für GPU-Betrieb müssen Proxmox und Docker Zugriff auf die GPU erhalten.
- **qBittorrent** nutzt standardmäßig Port 8080 für die Weboberfläche. Mit `NS_QBITTORRENT_WEBUI_PORT=9080 bash qbittorrent.sh` setzt du den Webport auf 9080. BitTorrent nutzt Port 6881 für TCP und UDP.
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

Der Katalog enthält auch die drei vorhandenen Nodvard-Einträge. Für diese beziehen sich die Prüfsummen auf feste Git-Stände. Der Deck-LXC-Installer ermittelt seine Image-Version zur Laufzeit. Bei den beiden Compose-Dateien beschreibt das Versionsfeld den dort verwendeten Image-Tag. Bei den neuen Apps bleibt das Datum bis zum Echttest leer.

Die [Wartungswerkzeuge](werkzeug/LIESMICH.md) prüfen Image-Versionen, testen die Installer auf Proxmox und übernehmen Testdaten.
