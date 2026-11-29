  <header class="page-head">
    <h1>Nodvard Scripts documentation</h1>
    <p class="lead">Prepare an LXC installer, preview its commands with a dry run and update apps inside the container.</p>
  </header>
  <div class="prose docs">
    <ul class="script-doc-links">
      <li><a href="#requirements">Requirements</a></li>
      <li><a href="#how-it-works">How it works</a></li>
      <li><a href="#variables">Variables</a></li>
      <li><a href="#dry-run">Dry run</a></li>
      <li><a href="#cleanup">Cleanup</a></li>
      <li><a href="#updates">Updates</a></li>
      <li><a href="#troubleshooting">Troubleshooting</a></li>
      <li><a href="#faq">FAQ</a></li>
    </ul>

    <h2 id="requirements">Requirements</h2>
    <ul>
      <li>Proxmox VE and a root shell on the node. The library checks <code>/etc/pve/.version</code> and requires <code>pct</code>, <code>pvesm</code>, <code>pveam</code>, <code>pvesh</code>, <code>dpkg</code> and <code>curl</code>.</li>
      <li>Internet access and DNS on the node for the library, templates and Debian package server. During installation, the container needs access to the package sources and to the app's image registry.</li>
      <li>Active storage for container templates (<code>vztmpl</code>) and container file systems (<code>rootdir</code>), an unused CT ID and a network bridge with IPv4 DHCP or static IPv4 configuration.</li>
    </ul>

    <h2 id="how-it-works">How the scripts work</h2>
    <p>These steps apply to the app installers in <code>scripts/ct/</code>. The <a href="../deck-lxc.html">Deck LXC installer</a> and the <a href="../deck-compose.html">Deck</a> and <a href="../dock-compose.html">Dock</a> Compose files have their own instructions.</p>
    <ol>
      <li>The app installer from the <a href="../">catalog</a> downloads the LXC library over HTTPS, compares its SHA-256 checksum with the expected value and loads the library after verification.</li>
      <li><code>ns_check_host</code> checks the node and access to the Debian package server. <code>ns_configure</code> prompts for missing values in a terminal and checks the settings and storage.</li>
      <li><code>ns_template</code> selects the newest listed Debian 13 standard template matching the architecture from <code>dpkg --print-architecture</code>. <code>ns_install</code> updates the template catalog and downloads the template if needed.</li>
      <li><code>ns_install</code> creates an unprivileged LXC with <code>nesting</code>, <code>keyctl</code> and autostart. After starting it, the installer waits for an IPv4 address on <code>eth0</code>.</li>
      <li><code>ns_start_app</code> installs Docker and Docker Compose from Debian packages. It writes <code>/opt/&lt;id&gt;/compose.yml</code> with the specified image tag and starts the Compose service. The installer then prints the web address and next steps.</li>
    </ol>

    <h2 id="variables">Variables</h2>
    <p>Set the variables before <code>bash</code>. In a terminal, press Enter to accept the displayed default. The first eight values are required without a terminal. Use the <a href="../generator.html">command generator</a> to put them together.</p>
    <div class="tablewrap script-variables" tabindex="0" role="region" aria-labelledby="variables">
      <table role="table">
        <thead><tr><th scope="col">Variable</th><th scope="col">Value</th><th scope="col">Default</th></tr></thead>
        <tbody>
          <tr id="NS_CTID" role="row"><th scope="row" role="rowheader"><code>NS_CTID</code></th><td role="cell">Unused ID with 3 to 9 digits, starting at 100.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>Next unused ID reported by Proxmox</td></tr>
          <tr id="NS_HOSTNAME" role="row"><th scope="row" role="rowheader"><code>NS_HOSTNAME</code></th><td role="cell">Up to 253 characters and 63 per label. Dot-separated labels can include letters, digits and interior hyphens.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>App ID</td></tr>
          <tr id="NS_CORES" role="row"><th scope="row" role="rowheader"><code>NS_CORES</code></th><td role="cell">Positive whole number.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>Per app</td></tr>
          <tr id="NS_MEMORY" role="row"><th scope="row" role="rowheader"><code>NS_MEMORY</code></th><td role="cell">Positive whole number in MiB.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>Per app</td></tr>
          <tr id="NS_DISK" role="row"><th scope="row" role="rowheader"><code>NS_DISK</code></th><td role="cell">Positive whole number in GiB.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>Per app</td></tr>
          <tr id="NS_BRIDGE" role="row"><th scope="row" role="rowheader"><code>NS_BRIDGE</code></th><td role="cell">1 to 15 characters, starting with a letter. Digits, dots, underscores and hyphens are also accepted.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span><code>vmbr0</code></td></tr>
          <tr id="NS_STORAGE" role="row"><th scope="row" role="rowheader"><code>NS_STORAGE</code></th><td role="cell">Active storage with <code>rootdir</code>. Use letters, digits, dots, underscores or hyphens.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>First matching storage</td></tr>
          <tr id="NS_TEMPLATE_STORAGE" role="row"><th scope="row" role="rowheader"><code>NS_TEMPLATE_STORAGE</code></th><td role="cell">Active storage with <code>vztmpl</code>. Uses the same characters as <code>NS_STORAGE</code>.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>First matching storage</td></tr>
          <tr id="NS_IP" role="row"><th scope="row" role="rowheader"><code>NS_IP</code></th><td role="cell">Static IPv4 address with a CIDR prefix from <code>/1</code> to <code>/31</code>.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>Blank for DHCP</td></tr>
          <tr id="NS_GATEWAY" role="row"><th scope="row" role="rowheader"><code>NS_GATEWAY</code></th><td role="cell">Required with a static IP. A different IPv4 host address in the same subnet.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>Blank</td></tr>
          <tr id="NS_DNS" role="row"><th scope="row" role="rowheader"><code>NS_DNS</code></th><td role="cell">Optional with a static IP. One IPv4 name server.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>Proxmox node default</td></tr>
          <tr id="NS_DRY_RUN" role="row"><th scope="row" role="rowheader"><code>NS_DRY_RUN</code></th><td role="cell"><code>1</code> previews the planned changes. <code>0</code> applies them.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span><code>0</code></td></tr>
          <tr id="NS_REMOVE_ON_ERROR" role="row"><th scope="row" role="rowheader"><code>NS_REMOVE_ON_ERROR</code></th><td role="cell"><code>1</code> attempts to remove the container created in this run if it fails. <code>0</code> keeps it.</td><td role="cell"><span class="script-variable-default" aria-hidden="true">Default</span>Prompts in a terminal. Keeps the container without a terminal.</td></tr>
        </tbody>
      </table>
    </div>

    <h3>App-specific settings</h3>
    <dl>
      <div id="NS_QBITTORRENT_WEBUI_PORT"><dt>qBittorrent web port</dt><dd>The default is 8080. Choose a port from 1 to 65535 and keep 6881 available for BitTorrent.</dd></div>
      <div id="NS_MINECRAFT_EULA"><dt>Minecraft EULA</dt><dd>Set <code>NS_MINECRAFT_EULA=true</code> once you have accepted the <a href="https://www.minecraft.net/eula">Minecraft EULA</a>.</dd></div>
    </dl>

    <h2 id="dry-run">Dry run</h2>
    <p>Download the installer from the <a href="../">catalog</a> and read it. Set <code>NS_DRY_RUN=1</code> before the <code>bash</code> command. The installer downloads and verifies the library, runs host checks and reads the existing template catalog. It prints changes such as <code>pveam update</code>, template downloads and container creation as planned commands. If the existing catalog has no matching template, run <code>pveam update</code> on the node and retry the dry run.</p>
    <pre tabindex="0"><code>NS_CTID=123 NS_HOSTNAME=pihole NS_CORES=1 NS_MEMORY=1024 NS_DISK=8 \
NS_BRIDGE=vmbr0 NS_STORAGE=local-lvm NS_TEMPLATE_STORAGE=local \
NS_DRY_RUN=1 bash pihole.sh</code></pre>

    <h2 id="cleanup">Cleanup on error</h2>
    <p>When a run fails after successfully creating a new container, the installer asks in a terminal whether to remove it. Set <code>NS_REMOVE_ON_ERROR=1</code> to have it attempt to stop and remove the container with <code>pct destroy</code>. Use <code>0</code> to keep it for troubleshooting. Before retrying, use <code>pct status 123</code> to check whether the CT ID is still in use.</p>

    <h2 id="updates">Update, back up and remove</h2>
    <p>Choose a script and an action in the <a href="../generator.html">command generator</a>. Enter the existing CT ID and run the command as root on the Proxmox node.</p>
    <pre tabindex="0"><code>NS_AKTION=update NS_CTID=123 bash pihole.sh
NS_AKTION=sichern NS_CTID=123 NS_BACKUP_STORAGE=backup bash pihole.sh
NS_AKTION=entfernen NS_CTID=123 bash pihole.sh</code></pre>
    <p>The update verifies the Compose services and their image repositories and applies the tags from the downloaded script. Proxmox attempts to take a snapshot first. If the storage lacks snapshot support, the update prints a message and continues. If an update fails after a snapshot, the script prints the matching <code>pct rollback</code> command.</p>
    <p>Backups require storage that accepts Proxmox backups. To remove a CT, type its ID again in the terminal. For non-interactive use, confirm with <code>NS_BESTAETIGEN=123</code>. Set <code>NS_DRY_RUN=1</code> to preview any action. Start older CTs for verification if they lack the Nodvard tag. The CT must be running for an update.</p>

    <h2 id="troubleshooting">Known issues and fixes</h2>
    <dl>
      <dt><strong>Debian template for the wrong architecture</strong></dt>
      <dd>Template selection has been fixed and matches the filename to the node architecture. Use the current installer. If you still have trouble, compare <code>dpkg --print-architecture</code> with the Debian 13 entries from <code>pveam available --section system</code>.</dd>
      <dt><strong>TMPDIR in the Proxmox shell</strong></dt>
      <dd>The app installers explicitly create the temporary library file under <code>/tmp</code>. The package installation command also sets <code>TMPDIR=/tmp</code> in the container. If file creation fails, check that <code>/tmp</code> is writable and has free space.</dd>
      <dt><strong>The node cannot reach the internet</strong></dt>
      <dd>Check DNS, the default route and HTTPS access to the Debian package server. To repeat the library's check, run <code>curl -fsSI --max-time 15 https://deb.debian.org/debian/dists/trixie/Release</code>.</dd>
      <dt><strong>Storage lacks template support</strong></dt>
      <dd>Use <code>pvesm status --enabled 1 --content vztmpl</code> to list suitable storage. Set <code>NS_TEMPLATE_STORAGE</code> to an active entry. For <code>NS_STORAGE</code>, select an active entry that supports <code>rootdir</code>.</dd>
      <dt><strong>CT ID is already in use</strong></dt>
      <dd>Check <code>pct status &lt;id&gt;</code> and choose an unused ID. <code>pvesh get /cluster/nextid</code> returns the next unused ID at the time of the query.</dd>
      <dt><strong>DHCP assigns no IPv4 address</strong></dt>
      <dd>The installer stops after waiting approximately 60 seconds. Check that the chosen bridge is connected to the intended network and the DHCP server is assigning addresses. If you kept the container, inspect <code>pct config &lt;id&gt;</code> and <code>pct exec &lt;id&gt; -- ip -4 addr show dev eth0</code>.</dd>
    </dl>

    <h2 id="faq">FAQ</h2>
    <h3>Can I use a fixed IP address?</h3>
    <p>Yes. Set <code>NS_IP</code> and <code>NS_GATEWAY</code> to match the selected network bridge. Network and broadcast addresses are reserved for prefixes below <code>/31</code>. <code>NS_DNS</code> is optional. The installer uses DHCP when all three variables are blank.</p>
    <h3>Can the template and container share the same storage?</h3>
    <p>Yes, if Proxmox lists the active storage for both <code>vztmpl</code> and <code>rootdir</code>.</p>
    <h3>Where are the checksum and contribution instructions?</h3>
    <p>The SHA-256 checksum of the installation file is on its detail page in the <a href="../">catalog</a>. The installers are under the MIT license. Use the <a href="../einreichen.html">request and submission form</a> to contribute.</p>
    <section id="app-logos"><h2>App logos</h2><p>Third-party app logos come from Dashboard Icons (Apache 2.0). Logos belong to their respective owners. <a href="https://github.com/homarr-labs/dashboard-icons">Dashboard Icons</a> · <a href="/assets/scripts/logos/LICENSE">Apache-2.0</a></p></section>
</div>
