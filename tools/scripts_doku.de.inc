  <header class="page-head">
    <h1>Doku zu Nodvard Scripts</h1>
    <p class="lead">LXC-Installer vorbereiten, im Trockenlauf prüfen und Apps im Container aktualisieren.</p>
  </header>
  <div class="prose docs">
    <ul class="script-doc-links">
      <li><a href="#voraussetzungen">Voraussetzungen</a></li>
      <li><a href="#ablauf">Ablauf</a></li>
      <li><a href="#variablen">Variablen</a></li>
      <li><a href="#trockenlauf">Trockenlauf</a></li>
      <li><a href="#aufraeumen">Aufräumen</a></li>
      <li><a href="#updates">Updates</a></li>
      <li><a href="#fehler">Fehlersuche</a></li>
      <li><a href="#faq">FAQ</a></li>
    </ul>

    <h2 id="voraussetzungen">Voraussetzungen</h2>
    <ul>
      <li>Proxmox VE und eine Root-Shell auf dem Knoten. Die Bibliothek prüft <code>/etc/pve/.version</code> und benötigt <code>pct</code>, <code>pvesm</code>, <code>pveam</code>, <code>pvesh</code>, <code>dpkg</code> und <code>curl</code>.</li>
      <li>Internetzugang und DNS auf dem Knoten für Bibliothek, Vorlagen und den Debian-Paketserver. Der Container braucht für die Installation Zugang zu den Paketquellen und zur Registry des App-Images.</li>
      <li>Aktive Speicher für Container-Vorlagen (<code>vztmpl</code>) und Container-Dateisysteme (<code>rootdir</code>), eine freie CT-ID und eine Netzwerkbrücke mit IPv4-DHCP oder statischer IPv4-Konfiguration.</li>
    </ul>

    <h2 id="ablauf">So arbeiten die Skripte</h2>
    <p>Dieser Ablauf gilt für die App-Installer unter <code>scripts/ct/</code>. Der <a href="../deck-lxc.html">Deck-LXC-Installer</a> und die <a href="../deck-compose.html">Deck-</a> und <a href="../dock-compose.html">Dock-Compose-Dateien</a> haben ihre eigenen Anleitungen.</p>
    <ol>
      <li>Der App-Installer aus dem <a href="../">Katalog</a> lädt die LXC-Bibliothek über HTTPS, vergleicht ihre SHA-256-Prüfsumme mit dem hinterlegten Wert und lädt sie erst nach dem Abgleich.</li>
      <li><code>ns_check_host</code> prüft den Knoten und die Erreichbarkeit des Debian-Paketservers. <code>ns_configure</code> fragt bei interaktiver Nutzung fehlende Werte ab und prüft Eingaben und Speicher.</li>
      <li><code>ns_template</code> wählt die neueste gelistete Debian-13-Standardvorlage für die Architektur aus <code>dpkg --print-architecture</code>. <code>ns_install</code> aktualisiert den Vorlagenkatalog und lädt die Vorlage bei Bedarf herunter.</li>
      <li><code>ns_install</code> legt einen unprivilegierten LXC mit <code>nesting</code>, <code>keyctl</code> und Autostart an und wartet nach dem Start auf eine IPv4-Adresse für <code>eth0</code>.</li>
      <li><code>ns_start_app</code> installiert Docker und Docker Compose aus Debian-Paketen. Es schreibt <code>/opt/&lt;id&gt;/compose.yml</code> mit dem festgelegten Image-Tag und startet den Compose-Dienst. Zum Schluss meldet der Installer Webadresse und erste Schritte.</li>
    </ol>

    <h2 id="variablen">Variablen</h2>
    <p>Setze die Variablen vor <code>bash</code>. Im Terminal übernimmt Enter die angezeigte Vorgabe. Ohne Terminal sind die ersten acht Werte erforderlich. Der <a href="../generator.html">Befehlsgenerator</a> setzt sie für dich zusammen.</p>
    <div class="tablewrap script-variables" tabindex="0" role="region" aria-labelledby="variablen">
      <table role="table">
        <thead><tr><th scope="col">Variable</th><th scope="col">Wert</th><th scope="col">Vorgabe</th></tr></thead>
        <tbody>
          <tr id="NS_CTID" role="row"><th scope="row" role="rowheader"><code>NS_CTID</code></th><td role="cell">Freie ID mit 3 bis 9 Ziffern, ab 100.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Nächste freie ID laut Proxmox</td></tr>
          <tr id="NS_HOSTNAME" role="row"><th scope="row" role="rowheader"><code>NS_HOSTNAME</code></th><td role="cell">Bis 253 Zeichen, je Namensabschnitt bis 63. Buchstaben, Ziffern und innere Bindestriche, durch Punkte getrennt.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>App-ID</td></tr>
          <tr id="NS_CORES" role="row"><th scope="row" role="rowheader"><code>NS_CORES</code></th><td role="cell">Positive ganze Zahl.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Je App</td></tr>
          <tr id="NS_MEMORY" role="row"><th scope="row" role="rowheader"><code>NS_MEMORY</code></th><td role="cell">Positive ganze Zahl in MiB.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Je App</td></tr>
          <tr id="NS_DISK" role="row"><th scope="row" role="rowheader"><code>NS_DISK</code></th><td role="cell">Positive ganze Zahl in GiB.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Je App</td></tr>
          <tr id="NS_BRIDGE" role="row"><th scope="row" role="rowheader"><code>NS_BRIDGE</code></th><td role="cell">1 bis 15 Zeichen, beginnt mit einem Buchstaben. Danach sind auch Ziffern, Punkt, Unterstrich und Bindestrich erlaubt.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span><code>vmbr0</code></td></tr>
          <tr id="NS_STORAGE" role="row"><th scope="row" role="rowheader"><code>NS_STORAGE</code></th><td role="cell">Aktiver Speicher mit <code>rootdir</code>. Erlaubt sind Buchstaben, Ziffern, Punkt, Unterstrich und Bindestrich.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Erster passender Speicher</td></tr>
          <tr id="NS_TEMPLATE_STORAGE" role="row"><th scope="row" role="rowheader"><code>NS_TEMPLATE_STORAGE</code></th><td role="cell">Aktiver Speicher mit <code>vztmpl</code>. Es gelten die gleichen Zeichen wie bei <code>NS_STORAGE</code>.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Erster passender Speicher</td></tr>
          <tr id="NS_IP" role="row"><th scope="row" role="rowheader"><code>NS_IP</code></th><td role="cell">Feste IPv4-Adresse mit CIDR-Präfix von <code>/1</code> bis <code>/31</code>.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Leer für DHCP</td></tr>
          <tr id="NS_GATEWAY" role="row"><th scope="row" role="rowheader"><code>NS_GATEWAY</code></th><td role="cell">Bei fester IP erforderlich. Andere IPv4-Hostadresse im selben Subnetz.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Leer</td></tr>
          <tr id="NS_DNS" role="row"><th scope="row" role="rowheader"><code>NS_DNS</code></th><td role="cell">Optional bei fester IP. Einzelner IPv4-Nameserver.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Vorgabe des Proxmox-Knotens</td></tr>
          <tr id="NS_DRY_RUN" role="row"><th scope="row" role="rowheader"><code>NS_DRY_RUN</code></th><td role="cell"><code>1</code> zeigt die geplanten Änderungen, <code>0</code> führt sie aus.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span><code>0</code></td></tr>
          <tr id="NS_REMOVE_ON_ERROR" role="row"><th scope="row" role="rowheader"><code>NS_REMOVE_ON_ERROR</code></th><td role="cell"><code>1</code> versucht, den in diesem Lauf angelegten Container bei einem Fehler zu löschen. <code>0</code> behält ihn.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Vorgabe</span>Terminal fragt nach. Ohne Terminal bleibt der Container erhalten.</td></tr>
        </tbody>
      </table>
    </div>

    <h3>Einstellungen einzelner Apps</h3>
    <dl>
      <div id="NS_QBITTORRENT_WEBUI_PORT"><dt>qBittorrent-Webport</dt><dd>Die Vorgabe ist 8080. Wähle einen Port von 1 bis 65535 und halte 6881 für BitTorrent frei.</dd></div>
      <div id="NS_MINECRAFT_EULA"><dt>Minecraft-EULA</dt><dd>Setze <code>NS_MINECRAFT_EULA=true</code>, wenn du der <a href="https://www.minecraft.net/eula">Minecraft-EULA</a> zugestimmt hast.</dd></div>
    </dl>

    <h2 id="trockenlauf">Trockenlauf</h2>
    <p>Lade den Installer aus dem <a href="../">Katalog</a> herunter und lies ihn. Setze <code>NS_DRY_RUN=1</code> vor dem Aufruf mit <code>bash</code>. Der Installer lädt und prüft die Bibliothek, führt die Prüfungen am Knoten aus und liest den vorhandenen Vorlagenkatalog. Änderungen wie <code>pveam update</code>, Downloads von Vorlagen und das Anlegen des Containers gibt er als geplante Befehle aus. Wenn der vorhandene Katalog keine passende Vorlage enthält, aktualisiere ihn am Knoten mit <code>pveam update</code> und wiederhole den Trockenlauf.</p>
    <pre tabindex="0"><code>NS_CTID=123 NS_HOSTNAME=pihole NS_CORES=1 NS_MEMORY=1024 NS_DISK=8 \
NS_BRIDGE=vmbr0 NS_STORAGE=local-lvm NS_TEMPLATE_STORAGE=local \
NS_DRY_RUN=1 bash pihole.sh</code></pre>

    <h2 id="aufraeumen">Aufräumen bei Fehlern</h2>
    <p>Wenn das Skript nach dem erfolgreichen Anlegen eines neuen Containers fehlschlägt, fragt es im Terminal, ob dieser entfernt werden soll. Mit <code>NS_REMOVE_ON_ERROR=1</code> versucht es, den Container zu stoppen und mit <code>pct destroy</code> zu löschen. Mit <code>0</code> bleibt er zur Diagnose erhalten. Schau vor einem erneuten Lauf mit <code>pct status 123</code> nach, ob die verwendete CT-ID noch belegt ist.</p>

    <h2 id="updates">Aktualisieren, sichern und entfernen</h2>
    <p>Wähle im <a href="../generator.html">Generator</a> das Skript und die gewünschte Aktion. Gib die ID des bestehenden CT an und führe den Befehl als root am Proxmox-Knoten aus.</p>
    <pre tabindex="0"><code>NS_AKTION=update NS_CTID=123 bash pihole.sh
NS_AKTION=sichern NS_CTID=123 NS_BACKUP_STORAGE=backup bash pihole.sh
NS_AKTION=entfernen NS_CTID=123 bash pihole.sh</code></pre>
    <p>Das Update prüft die Compose-Dienste und ihre Image-Repositories und übernimmt die Image-Tags aus dem geladenen Skript. Proxmox versucht vorher einen Snapshot. Unterstützt der Speicher keine Snapshots, läuft das Update nach einem Hinweis weiter. Bei einem Updatefehler mit Snapshot gibt das Skript den passenden <code>pct rollback</code>-Befehl aus.</p>
    <p>Zum Sichern brauchst du einen Speicher, der Proxmox-Backups akzeptiert. Zum Entfernen musst du die CT-ID im Terminal erneut eintippen. Ohne Terminal bestätigst du mit <code>NS_BESTAETIGEN=123</code>. Für alle Aktionen ist <code>NS_DRY_RUN=1</code> verfügbar. Starte ältere CTs zur Prüfung, wenn ihnen die Nodvard-Kennung fehlt. Für ein Update muss der CT laufen.</p>

    <h2 id="fehler">Bekannte Fehler und Lösungen</h2>
    <dl>
      <dt><strong>Debian-Vorlage für die falsche Architektur</strong></dt>
      <dd>Die Vorlagenauswahl ist korrigiert und gleicht den Dateinamen mit der Knotenarchitektur ab. Verwende den aktuellen Installer. Vergleiche bei Problemen <code>dpkg --print-architecture</code> mit den Debian-13-Einträgen aus <code>pveam available --section system</code>.</dd>
      <dt><strong>TMPDIR in der Proxmox-Shell</strong></dt>
      <dd>Die App-Installer erzeugen ihre temporäre Bibliotheksdatei ausdrücklich unter <code>/tmp</code>. Auch der Paketinstallationsbefehl im Container setzt <code>TMPDIR=/tmp</code>. Prüfe bei einem Fehler beim Anlegen der Datei, ob <code>/tmp</code> beschreibbar ist und Platz hat.</dd>
      <dt><strong>Kein Internetzugang am Knoten</strong></dt>
      <dd>Prüfe DNS, Standardroute und HTTPS zum Debian-Paketserver. Die Prüfung der Bibliothek lässt sich mit <code>curl -fsSI --max-time 15 https://deb.debian.org/debian/dists/trixie/Release</code> nachvollziehen.</dd>
      <dt><strong>Speicher ohne Vorlagen</strong></dt>
      <dd>Liste geeignete Speicher mit <code>pvesm status --enabled 1 --content vztmpl</code>. Setze <code>NS_TEMPLATE_STORAGE</code> auf einen aktiven Eintrag. Für <code>NS_STORAGE</code> verwende einen aktiven Eintrag mit <code>rootdir</code>.</dd>
      <dt><strong>CT-ID bereits belegt</strong></dt>
      <dd>Prüfe <code>pct status &lt;id&gt;</code> und wähle eine freie ID. <code>pvesh get /cluster/nextid</code> zeigt die nächste freie ID zu diesem Zeitpunkt.</dd>
      <dt><strong>DHCP liefert keine IPv4-Adresse</strong></dt>
      <dd>Der Installer bricht nach ungefähr 60 Sekunden Wartezeit ab. Prüfe, ob die gewählte Bridge mit dem richtigen Netz verbunden ist und der DHCP-Server Adressen vergibt. Wenn der Container erhalten bleibt, prüfe <code>pct config &lt;id&gt;</code> und <code>pct exec &lt;id&gt; -- ip -4 addr show dev eth0</code>.</dd>
    </dl>

    <h2 id="faq">FAQ</h2>
    <h3>Kann ich eine feste IP verwenden?</h3>
    <p>Ja. Setze <code>NS_IP</code> und <code>NS_GATEWAY</code> passend zur gewählten Netzwerkbrücke. Für Präfixe unter <code>/31</code> sind Netz- und Broadcastadresse reserviert. <code>NS_DNS</code> ist optional. Sind die drei Variablen leer, nutzt der Installer DHCP.</p>
    <h3>Kann derselbe Speicher Vorlage und Container aufnehmen?</h3>
    <p>Ja, wenn Proxmox den aktiven Speicher für <code>vztmpl</code> und <code>rootdir</code> ausweist.</p>
    <h3>Wo finde ich die Prüfsumme und die Beiträge?</h3>
    <p>Die SHA-256-Prüfsumme der Installationsdatei steht auf ihrer <a href="../">Katalog-Detailseite</a>. Die Installer stehen unter der MIT-Lizenz. Über das <a href="../einreichen.html">Formular für Skriptwünsche und Einreichungen</a> kannst du mitmachen.</p>
    <section id="app-logos"><h2>App-Logos</h2><p>Die Logos externer Apps stammen aus Dashboard Icons (Apache 2.0). Logos gehören ihren Inhabern. <a href="https://github.com/homarr-labs/dashboard-icons">Dashboard Icons</a> · <a href="/assets/scripts/logos/LICENSE">Apache-2.0</a></p></section>
</div>
