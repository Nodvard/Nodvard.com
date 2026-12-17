  <header class="page-head">
    <h1>Doku zu Nodvard Scripts</h1>
    <p class="lead">LXC-Installer vorbereiten, im Trockenlauf prüfen und Apps im Container aktualisieren.</p>
  </header>
  <div class="script-doc-layout">
  <nav class="scripts-doc-toc" aria-label="Auf dieser Seite">
    <p>Auf dieser Seite</p>
    <ul class="script-doc-links">
      <li><a href="#voraussetzungen">Voraussetzungen</a></li>
      <li><a href="#ablauf">Ablauf</a></li>
      <li><a href="#variablen">Variablen</a></li>
      <li><a href="#trockenlauf">Trockenlauf</a></li>
      <li><a href="#aufraeumen">Aufräumen</a></li>
      <li><a href="#updates">Wartung</a></li>
      <li><a href="#fehler">Fehlersuche</a></li>
      <li><a href="#was-wir-nicht-verhindern-koennen">Was wir nicht verhindern können</a></li>
      <li><a href="#faq">FAQ</a></li>
      <li><a href="#app-logos">App-Logos</a></li>
    </ul>
  </nav>
  <article class="prose docs">

    <h2 id="voraussetzungen">Voraussetzungen</h2>
    <ul>
      <li>Proxmox VE und eine Root-Shell auf dem Knoten. Die Bibliothek prüft <code>/etc/pve/.version</code> und benötigt <code>pct</code>, <code>pvesm</code>, <code>pveam</code>, <code>pvesh</code>, <code>dpkg</code> und <code>curl</code>.</li>
      <li>Internetzugang und DNS auf dem Knoten für Bibliothek, Vorlagen und den Debian-Paketserver. Der Container braucht für die Installation Zugang zu den Paketquellen und zur Registry des App-Images.</li>
      <li>Aktive Speicher für Container-Vorlagen (<code>vztmpl</code>) und Container-Dateisysteme (<code>rootdir</code>), eine freie CT-ID und eine Netzwerkbrücke mit IPv4-DHCP oder statischer IPv4-Konfiguration.</li>
    </ul>

    <h2 id="ablauf">So arbeiten die Skripte</h2>
    <p>Dieser Ablauf gilt für die LXC-Installer im Katalog. Der <a href="../deck-lxc.html">Deck-LXC-Installer</a> und die <a href="../deck-compose.html">Deck-</a> und <a href="../dock-compose.html">Dock-Compose-Dateien</a> haben ihre eigenen Anleitungen.</p>
    <ol>
      <li>Der App-Installer aus dem <a href="../">Katalog</a> lädt die LXC-Bibliothek über HTTPS, vergleicht ihre SHA-256-Prüfsumme mit dem hinterlegten Wert und lädt sie erst nach dem Abgleich.</li>
      <li><code>ns_check_host</code> prüft den Knoten und die Erreichbarkeit des Debian-Paketservers. <code>ns_configure</code> fragt bei interaktiver Nutzung fehlende Werte ab und prüft Eingaben und Speicher.</li>
      <li><code>ns_template</code> wählt die neueste gelistete Debian-13-Standardvorlage für die Architektur aus <code>dpkg --print-architecture</code>. <code>ns_install</code> aktualisiert den Vorlagenkatalog und lädt die Vorlage bei Bedarf herunter.</li>
      <li><code>ns_install</code> legt einen unprivilegierten LXC mit <code>nesting</code>, <code>keyctl</code> und Autostart an und wartet nach dem Start auf eine IPv4-Adresse für <code>eth0</code>.</li>
      <li><code>ns_start_app</code> installiert Docker und Docker Compose aus Debian-Paketen. Es schreibt <code>/opt/&lt;id&gt;/compose.yml</code> mit dem festgelegten Image-Tag und startet den Compose-Dienst. Zum Schluss meldet der Installer Webadresse und erste Schritte.</li>
    </ol>

    <p><a href="sicherheit.html">Weitere Hinweise zur Sicherheit</a></p>

    <h2 id="variablen">Variablen</h2>
    <p>Setze die Variablen vor den Starter-Aufruf. Im Terminal übernimmt Enter die angezeigte Vorgabe. Ohne Terminal sind die ersten acht Werte erforderlich. Der <a href="../generator.html">Befehlsgenerator</a> setzt sie für dich zusammen.</p>
    <div class="script-variable-list">
      <details class="script-variable" id="NS_CTID">
        <summary><code>NS_CTID</code><span>Nächste freie ID laut Proxmox</span></summary>
        <p>Freie ID mit 3 bis 9 Ziffern, ab 100.</p>
      </details>
      <details class="script-variable" id="NS_HOSTNAME">
        <summary><code>NS_HOSTNAME</code><span>App-ID</span></summary>
        <p>Bis 253 Zeichen, je Namensabschnitt bis 63. Buchstaben, Ziffern und innere Bindestriche, durch Punkte getrennt.</p>
      </details>
      <details class="script-variable" id="NS_CORES">
        <summary><code>NS_CORES</code><span>Je App</span></summary>
        <p>Positive ganze Zahl.</p>
      </details>
      <details class="script-variable" id="NS_MEMORY">
        <summary><code>NS_MEMORY</code><span>Je App</span></summary>
        <p>Positive ganze Zahl in MiB.</p>
      </details>
      <details class="script-variable" id="NS_DISK">
        <summary><code>NS_DISK</code><span>Je App</span></summary>
        <p>Positive ganze Zahl in GiB.</p>
      </details>
      <details class="script-variable" id="NS_BRIDGE">
        <summary><code>NS_BRIDGE</code><span><code>vmbr0</code></span></summary>
        <p>1 bis 15 Zeichen, beginnt mit einem Buchstaben. Danach sind auch Ziffern, Punkt, Unterstrich und Bindestrich erlaubt.</p>
      </details>
      <details class="script-variable" id="NS_STORAGE">
        <summary><code>NS_STORAGE</code><span>Erster passender Speicher</span></summary>
        <p>Aktiver Speicher mit <code>rootdir</code>. Erlaubt sind Buchstaben, Ziffern, Punkt, Unterstrich und Bindestrich.</p>
      </details>
      <details class="script-variable" id="NS_TEMPLATE_STORAGE">
        <summary><code>NS_TEMPLATE_STORAGE</code><span>Erster passender Speicher</span></summary>
        <p>Aktiver Speicher mit <code>vztmpl</code>. Es gelten die gleichen Zeichen wie bei <code>NS_STORAGE</code>.</p>
      </details>
      <details class="script-variable" id="NS_IP">
        <summary><code>NS_IP</code><span>Leer für DHCP</span></summary>
        <p>Feste IPv4-Adresse mit CIDR-Präfix von <code>/1</code> bis <code>/31</code>.</p>
      </details>
      <details class="script-variable" id="NS_GATEWAY">
        <summary><code>NS_GATEWAY</code><span>Leer</span></summary>
        <p>Bei fester IP erforderlich. Andere IPv4-Hostadresse im selben Subnetz.</p>
      </details>
      <details class="script-variable" id="NS_DNS">
        <summary><code>NS_DNS</code><span>Vorgabe des Proxmox-Knotens</span></summary>
        <p>Optional bei fester IP. Einzelner IPv4-Nameserver.</p>
      </details>
      <details class="script-variable" id="NS_DRY_RUN">
        <summary><code>NS_DRY_RUN</code><span><code>0</code></span></summary>
        <p><code>1</code> zeigt die geplanten Änderungen, <code>0</code> führt sie aus.</p>
      </details>
      <details class="script-variable" id="NS_REMOVE_ON_ERROR">
        <summary><code>NS_REMOVE_ON_ERROR</code><span>Interaktiv (0 ohne Terminal)</span></summary>
        <p><code>1</code> versucht, den in diesem Lauf angelegten Container bei einem Fehler zu löschen. <code>0</code> behält ihn.</p>
      </details>
    </div>

    <h3 id="app-variablen">Einstellungen einzelner Apps</h3>
    <div class="script-variable-list">
      <details class="script-variable" id="NS_QBITTORRENT_WEBUI_PORT">
        <summary><code>NS_QBITTORRENT_WEBUI_PORT</code><span><code>8080</code></span></summary>
        <p>Wähle einen Port von 1 bis 65535 und halte 6881 für BitTorrent frei.</p>
      </details>
      <details class="script-variable" id="NS_MINECRAFT_EULA">
        <summary><code>NS_MINECRAFT_EULA</code><span>Leer</span></summary>
        <p>Setze <code>NS_MINECRAFT_EULA=true</code>, wenn du der <a href="https://www.minecraft.net/eula">Minecraft-EULA</a> zugestimmt hast.</p>
      </details>
    </div>

    <h3 id="wartungsvariablen">Wartung (Sichern und Entfernen)</h3>
    <div class="script-variable-list">
      <details class="script-variable" id="NS_BACKUP_STORAGE">
        <summary><code>NS_BACKUP_STORAGE</code><span>Sicherungsspeicher</span></summary>
        <p>ID eines Proxmox-Speichers, der Sicherungen annimmt.</p>
      </details>
      <details class="script-variable" id="NS_BESTAETIGEN">
        <summary><code>NS_BESTAETIGEN</code><span>Entfernen ohne Terminal</span></summary>
        <p>Setze die Variable auf die CT-ID, um das Entfernen ohne Terminal zu bestätigen.</p>
      </details>
    </div>

    <h2 id="trockenlauf">Trockenlauf</h2>
    <p>Prüfe den Starter wie auf der Detailseite im <a href="../">Katalog</a> beschrieben. Setze <code>NS_DRY_RUN=1</code> vor den Starter-Aufruf oder wähle den Trockenlauf im Generator. Der Installer prüft den Knoten und liest den vorhandenen Vorlagenkatalog. Änderungen wie <code>pveam update</code>, Downloads von Vorlagen und das Anlegen des Containers gibt er als geplante Befehle aus. Wenn der vorhandene Katalog keine passende Vorlage enthält, aktualisiere ihn am Knoten mit <code>pveam update</code> und wiederhole den Trockenlauf.</p>
    <!-- starter-trockenlauf -->

    <h2 id="aufraeumen">Aufräumen bei Fehlern</h2>
    <p>Wenn das Skript nach dem erfolgreichen Anlegen eines neuen Containers fehlschlägt, fragt es im Terminal, ob dieser entfernt werden soll. Mit <code>NS_REMOVE_ON_ERROR=1</code> versucht es, den Container zu stoppen und mit <code>pct destroy</code> zu löschen. Mit <code>0</code> bleibt er zur Diagnose erhalten. Schau vor einem erneuten Lauf mit <code>pct status 123</code> nach, ob die verwendete CT-ID noch belegt ist.</p>

    <h2 id="updates">Aktualisieren, sichern und entfernen</h2>
    <p>Wähle im <a href="../generator.html">Generator</a> das Skript und die gewünschte Aktion. Gib die ID des bestehenden CT an und führe den Befehl als root am Proxmox-Knoten aus.</p>
    <p>Die Beispiele verwenden die Befehle des veröffentlichten Starters. <code>update</code> aktualisiert die App, <code>sichern</code> sichert den CT und <code>entfernen</code> löscht ihn.</p>
    <!-- starter-wartung -->
    <p>Die Aktualisierung prüft die Compose-Dienste und ihre Image-Repositories und übernimmt die Image-Tags aus dem geladenen Skript. Proxmox versucht vorher einen Snapshot. Unterstützt der Speicher keine Snapshots, läuft die Aktualisierung nach einem Hinweis weiter. Scheitert die Aktualisierung nach dem Snapshot, zeigt das Skript den passenden Befehl für <code>pct rollback</code> an.</p>
    <p>Zum Sichern brauchst du einen Speicher, der Proxmox-Backups akzeptiert. Zum Entfernen musst du die CT-ID im Terminal erneut eintippen. Ohne Terminal bestätigst du mit <code>NS_BESTAETIGEN=123</code>. Für alle Aktionen ist <code>NS_DRY_RUN=1</code> verfügbar. Starte ältere CTs zur Prüfung, wenn ihnen die Nodvard-Kennung fehlt. Für die Aktualisierung muss der CT laufen.</p>

    <h2 id="fehler">Bekannte Fehler und Lösungen</h2>
    <dl>
      <dt><strong>Debian-Vorlage für die falsche Architektur</strong></dt>
      <dd>Wählt ein älterer Starter eine unpassende Vorlage, richte ihn mit dem Abschnitt <a href="../pihole.html#starter-einrichten">Starter einmal einrichten</a> erneut ein. Vergleiche bei Problemen <code>dpkg --print-architecture</code> mit den Debian-13-Einträgen aus <code>pveam available --section system</code>.</dd>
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

    <h2 id="geprueft">Was „geprüft“ bedeutet</h2>
    <p>„Geprüft von Nodvard“ bei einem Skript, „echt getestet“ im Katalog und die Zahl der geprüften Installer auf der Startseite meinen dasselbe:</p>
    <ul>
      <li>Nodvard hat den Installer vor der Freigabe gelesen und freigegeben. Seine SHA-256-Prüfsumme steht auf der Detailseite.</li>
      <li>Der Installer hat einen Echttest bestanden. Die Installation lief an dem angegebenen Tag auf einem Testsystem, bei den LXC-Installern mit der genannten Proxmox-VE-Version, und die App war danach erreichbar. Bei den LXC-Installern prüft der Test die App auch nach einem Neustart des Containers.</li>
    </ul>
    <p>Das ist keine Garantie, dass ein Skript sicher, fehlerfrei oder für dein System geeignet ist. Neue App-Versionen, andere Hardware oder andere Einstellungen können zu Fehlern führen. Die Installer kommen ohne Gewähr.</p>

    <!-- restrisiken -->

    <h2 id="faq">FAQ</h2>
    <h3>Kann ich eine feste IP verwenden?</h3>
    <p>Ja. Setze <code>NS_IP</code> und <code>NS_GATEWAY</code> passend zur gewählten Netzwerkbrücke. Für Präfixe unter <code>/31</code> sind Netz- und Broadcastadresse reserviert. <code>NS_DNS</code> ist optional. Sind die drei Variablen leer, nutzt der Installer DHCP.</p>
    <h3>Kann derselbe Speicher Vorlage und Container aufnehmen?</h3>
    <p>Ja, wenn Proxmox den aktiven Speicher für <code>vztmpl</code> und <code>rootdir</code> ausweist.</p>
    <h3>Wo finde ich die Prüfsumme und die Beiträge?</h3>
    <p>Die SHA-256-Prüfsumme der Installationsdatei steht auf ihrer <a href="../">Katalog-Detailseite</a>. Die Installer stehen unter der MIT-Lizenz. Über das <a href="../einreichen.html">Formular für Skriptwünsche und Einreichungen</a> kannst du mitmachen.</p>
    <section id="app-logos"><h2>App-Logos</h2><p>Die Logos externer Apps stammen aus Dashboard Icons (Apache 2.0). App-Namen und Logos sind Marken ihrer jeweiligen Inhaber und dienen nur dazu, die App zu erkennen. Nodvard steht in keiner Verbindung zu ihnen und wird von ihnen nicht unterstützt. Möchte ein Inhaber sein Logo hier nicht sehen, genügt eine Nachricht an <!--email_off--><a href="mailto:kontakt@nodvard.com">kontakt@nodvard.com</a><!--/email_off-->. <a href="https://github.com/homarr-labs/dashboard-icons">Dashboard Icons</a> · <a href="/assets/scripts/logos/LICENSE">Apache-2.0</a></p></section>
  </article>
</div>
