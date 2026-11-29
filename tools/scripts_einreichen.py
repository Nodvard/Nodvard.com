"""Formulare für Skriptwünsche und Einreichungen in beiden Sprachfassungen."""

from html import escape


def feld(art, name, label, attribute, hilfe="", zusatz=""):
    id_ = f"{art}-{name}"
    beschreibung = f' aria-describedby="{id_}-hilfe"' if hilfe else ""
    eigenschaften = f'id="{id_}" name="{name}" required{beschreibung}'
    if name in {"zweck", "erster-schritt", "compose"}:
        eingabe = f'<textarea {eigenschaften} {attribute}></textarea>'
    else:
        eingabe = f'<input {eigenschaften} {attribute}>'
    hinweis = f'<small id="{id_}-hilfe">{escape(hilfe)}</small>' if hilfe else ""
    return f'<div><label for="{id_}">{escape(label)}</label>{eingabe}{hinweis}{zusatz}</div>'


def einreichen(en, kategorien):
    def t(de, englisch):
        return englisch if en else de

    wunsch = t("Skript wünschen", "Request a script")
    beitrag = t("Skript einreichen", "Submit a script")
    discord = t("Für Discord vorbereiten", "Prepare for Discord")
    github = t("GitHub-Issue vorbereiten", "Prepare a GitHub issue")
    optionen = "".join(f'<option value="{key}">{escape(labels[en])}</option>' for key, labels in kategorien.items())
    optionen += f'<option value="sonstiges">{t("Sonstiges", "Other")}</option>'

    def grundfelder(art):
        vorschlaege = f"""<div class="submission-matches" data-submission-matches hidden>
            <p role="status" data-one="{t('1 Vorschlag aus dem Katalog', '1 suggestion from the catalog')}"
               data-many="{{n}} {t('Vorschläge aus dem Katalog', 'suggestions from the catalog')}"></p>
            <ul></ul>
          </div>"""
        return f"""
        <div class="submission-grid">
          {feld(art, "app", t("App-Name", "App name"), 'maxlength="80"', zusatz=vorschlaege)}
          <div><label for="{art}-kategorie">{t("Kategorie", "Category")}</label>
          <select id="{art}-kategorie" name="kategorie" required>
            <option value="">{t("Bitte wählen", "Select a category")}</option>{optionen}
          </select></div>
        </div>"""

    def aktionen():
        return f"""
        <div class="submission-actions">
            <div><button class="btn btn-main" type="submit" value="discord">{discord}</button>
              <p>{t("Erstellt einen Textblock zum Kopieren. Der Beitrag geht an Discord, sobald du ihn dort absendest.",
                    "Creates a block of text to copy. Discord receives it when you submit it there.")}</p></div>
            <div><button class="btn btn-alt" type="submit" value="github">{github}</button>
              <p>{t("Beim Öffnen des Formulars werden die vorausgefüllten Angaben an GitHub übertragen. Das veröffentlichte Issue ist öffentlich.",
                    "Opening the form sends the prefilled details to GitHub. The issue is public once you submit it.")}</p></div>
        </div>"""

    zahlen = 'inputmode="numeric" pattern="[1-9][0-9]{0,5}" maxlength="6"'
    return f"""<main id="{t("inhalt", "content")}">
<div class="wrap script-guide submission">
  <header class="page-head">
    <h1>{t("Skript wünschen oder einreichen", "Request or submit a script")}</h1>
    <p class="lead">{t(
        "Schlage eine App vor oder reiche getestete Compose-Daten für einen LXC-Installer ein.",
        "Suggest an app or submit tested Compose data for an LXC installer.")}</p>
    <p>{t(
        "Echttests für den Katalog laufen für LXC auf einem echten Proxmox-Knoten und für Docker Compose auf einem echten Docker-Host.",
        "Catalog tests run on a real Proxmox node for LXC and a real Docker host for Docker Compose.")}</p>
    <p><a href="https://github.com/Nodvard/Nodvard.com/issues?q=is%3Aissue+is%3Aopen+label%3Askript-wunsch">{t("Offene Skriptwünsche ansehen", "View open script requests")}</a></p>
  </header>
  <noscript><p>{t("Das Formular braucht JavaScript. Du kannst auch eine GitHub-Vorlage direkt öffnen.", "The form needs JavaScript. You can also open a GitHub template directly.")}
    <a href="https://github.com/Nodvard/Nodvard.com/issues/new?template=skript-wunsch.yml">{wunsch}</a> ·
    <a href="https://github.com/Nodvard/Nodvard.com/issues/new?template=skript-einreichen.yml">{beitrag}</a></p></noscript>
  <div id="submission-ui" hidden>
    <div class="submission-tabs" role="tablist" aria-label="{t("Art des Beitrags", "Contribution type")}">
      <button id="tab-wunsch" type="button" role="tab" aria-controls="panel-wunsch" aria-selected="true">{wunsch}</button>
      <button id="tab-einreichung" type="button" role="tab" aria-controls="panel-einreichung" aria-selected="false" tabindex="-1">{beitrag}</button>
    </div>
    <p class="submission-note">{t(
        "Alle Felder sind Pflichtfelder. Lass Passwörter und Tokens weg.",
        "All fields are required. Leave out passwords and tokens.")}</p>
    <div id="panel-wunsch" role="tabpanel" aria-labelledby="tab-wunsch">
      <form class="script-form" data-kind="wunsch" autocomplete="off">
        {grundfelder("wunsch")}
        {feld("wunsch", "link", t("Offizielle Seite oder Image-Seite", "Official website or image page"), 'type="url" maxlength="300"')}
        {feld("wunsch", "zweck", t("Wozu möchtest du die App nutzen?", "What would you use the app for?"), 'rows="4" maxlength="500"')}
        {aktionen()}
      </form>
    </div>
    <div id="panel-einreichung" role="tabpanel" aria-labelledby="tab-einreichung" hidden>
      <form class="script-form" data-kind="einreichung" autocomplete="off">
        {grundfelder("einreichung")}
        {feld("einreichung", "image", t("Image mit fester Version", "Image with a fixed version"), 'maxlength="255" spellcheck="false"',
              t("Zum Beispiel redis:7.4.1. Verwende einen Versions-Tag mit Zahl. latest und andere laufend aktualisierte Tags sind ungeeignet.",
                "For example, redis:7.4.1. Use a numbered version tag. latest and other rolling tags are unsuitable."))}
        {feld("einreichung", "ports", "Ports", 'maxlength="120"',
              t("Zum Beispiel 80/tcp, 53/udp. Wenn die App keinen Port veröffentlicht, gib - ein.",
                "For example, 80/tcp, 53/udp. Enter - if the app exposes no ports."))}
        <fieldset class="submission-resources">
          <legend>{t("Ressourcenvorgaben", "Default resources")}</legend>
          {feld("einreichung", "kerne", t("CPU-Kerne", "CPU cores"), zahlen)}
          {feld("einreichung", "ram", "RAM (MiB)", zahlen)}
          {feld("einreichung", "platte", t("Platte (GiB)", "Disk (GiB)"), zahlen)}
        </fieldset>
        {feld("einreichung", "erster-schritt", t("Erster Schritt nach der Installation", "First step after installation"), 'rows="3" maxlength="350"')}
        {feld("einreichung", "compose", t("Compose-Inhalt", "Compose contents"), 'rows="8" maxlength="12000" spellcheck="false"',
              t("Dienste mit Image-Digest, Ports und Volumes unter /opt/<id>. Optionale Variablennamen stehen als Liste in x-nodvard-env.",
                "Use service image digests, ports and volumes under /opt/<id>. List optional variable names in x-nodvard-env."))}
        {feld("einreichung", "quelle", t("Quelle (Link)", "Source (link)"), 'type="url" maxlength="300"')}
        <fieldset class="submission-confirmations">
          <legend>{t("Lizenz und Echttest", "License and real-world test")}</legend>
          <label><input type="checkbox" name="mit" required> <span>{t(
              "Ich habe den eingereichten Text selbst geschrieben und stelle ihn unter die MIT-Lizenz.",
              "I wrote the submitted text myself and license it under the MIT License.")}</span></label>
          <label><input type="checkbox" name="getestet" required> <span>{t(
              "Ich habe das LXC-Skript selbst auf einem Proxmox-VE-Knoten getestet.", "I tested the LXC script myself on a Proxmox VE node.")}</span></label>
          {feld("einreichung", "proxmox", t("Getestete Proxmox-VE-Version", "Tested Proxmox VE version"), 'maxlength="16" placeholder="9.1.1"')}
        </fieldset>
        {aktionen()}
      </form>
    </div>
    <section class="submission-result" id="discord-result" aria-labelledby="discord-heading" hidden>
      <h2 id="discord-heading" tabindex="-1">{discord}</h2>
      <p data-discord-limit hidden>{t(
          "Der Block passt nicht in das Discord-Formular (maximal 4.000 Zeichen). Kürze deine Eingaben oder nutze GitHub.",
          "The block exceeds Discord’s 4,000-character limit. Shorten your entries or use GitHub.")}</p>
      <div data-discord-instructions>
        <p>{t("Dein Block ist bereit. Sende ihn selbst im Discord-Formular ab.", "Your block is ready. Submit it in the Discord form.")}</p>
        <ol>
          <li><a href="https://discord.gg/gTTs7qMabt" target="_blank" rel="noopener noreferrer">{t("Discord-Einladung öffnen", "Open the Discord invite")}</a>.</li>
          <li>{t("Gib auf dem Server", "In the server, enter")} <code>/skript</code> {t(
              "ein und wähle", "and select")} <strong data-discord-choice></strong>.</li>
          <li>{t("Kopiere den Block, füge ihn in das Discord-Formular ein und sende ihn ab.",
                  "Copy the block, paste it into the Discord form and submit it.")}</li>
        </ol>
        <label for="discord-block">{t("Block von der Webseite", "Block from the website")}</label>
        <textarea id="discord-block" rows="6" readonly spellcheck="false"></textarea>
        <button class="btn btn-alt" type="button" data-copy-field="discord-block">{t("Block kopieren", "Copy block")}</button>
      </div>
    </section>
    <section class="submission-result" id="github-result" aria-labelledby="github-heading" hidden>
      <h2 id="github-heading" tabindex="-1">{github}</h2>
      <p data-github-truncated hidden>{t(
          "Der Link enthält nur einen Ausschnitt aus Compose. Ersetze den Ausschnitt im GitHub-Formular durch den vollständigen Inhalt unten.",
          "The link contains only an excerpt of Compose. Replace it in the GitHub form with the full contents below.")}</p>
      <p data-github-manual hidden>{t(
          "Die Angaben passen nicht in einen GitHub-Link. Übertrage die Felder unten in die GitHub-Vorlage.",
          "The details exceed GitHub’s link limit. Copy the fields below into the GitHub template.")}</p>
      <p data-github-checkboxes>{t(
          "Bestätige Lizenz und Echttest im GitHub-Formular.", "Confirm the license and test in the GitHub form.")}</p>
      <div data-github-copy hidden>
        <label for="github-copy" data-compose-label>{t("Vollständiger Compose-Inhalt", "Full Compose contents")}</label>
        <label for="github-copy" data-fields-label hidden>{t("Formulardaten", "Form details")}</label>
        <textarea id="github-copy" rows="6" readonly spellcheck="false"></textarea>
        <button class="btn btn-alt" type="button" data-copy-field="github-copy">{t("Text kopieren", "Copy text")}</button>
      </div>
      <p><a class="btn btn-main" id="github-link" target="_blank" rel="noopener noreferrer">{t("GitHub-Formular öffnen", "Open the GitHub form")}</a></p>
    </section>
    <p class="submission-note" id="submission-status" role="status"></p>
  </div>
</div>
</main>"""
