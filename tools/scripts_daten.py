"""Gemeinsame Datenregeln und RSS-Ausgabe für den Skriptkatalog."""
from datetime import date, datetime, time, timezone
from email.utils import format_datetime
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET


APP_FELDER = {
    "minecraft": {"NS_MINECRAFT_EULA"},
    "qbittorrent": {"NS_QBITTORRENT_WEBUI_PORT"},
}
HILFELINKS = {("minecraft", "NS_MINECRAFT_EULA"): "https://www.minecraft.net/eula"}
ABGELEITET = {"release_commit", "trockenlauf", "befehl", "ct", "stand", "test_stand", "ansehen",
               "verlauf", "anforderungen_de", "anforderungen_en", "download_sha256"}
RESERVIERTE_IDS = {"index", "kategorien", "generator", "einreichen"}


def generator_felder(eintrag):
    sid = eintrag["id"]
    if set(eintrag) & ABGELEITET:
        raise ValueError(f"{sid}: Katalog enthält abgeleitete Ausgabefelder.")
    felder = eintrag.get("generator_felder", [])
    if not isinstance(felder, list) or any(not isinstance(feld, dict) for feld in felder):
        raise ValueError(f"{sid}: generator_felder muss eine Liste von Feldern sein.")
    namen = [feld.get("name") for feld in felder]
    if (any(not isinstance(name, str) or name not in APP_FELDER.get(sid, ()) for name in namen)
            or len(namen) != len(set(namen))):
        raise ValueError(f"{sid}: Unbekannte oder doppelte NS_-Variable im Generator.")
    for feld in felder:
        if {"name_de", "name_en"} & feld.keys():
            raise ValueError(f"{sid}: Generator-Variablennamen sind sprachunabhängig.")
        for key in ("url", "url_de", "url_en"):
            if key in feld and (not isinstance(feld[key], str) or feld[key] != HILFELINKS.get((sid, feld["name"]))):
                raise ValueError(f"{sid}: Unzulässiger Generator-Hilfelink.")


def katalogschema(entries):
    ids = set()
    for entry in entries:
        sid = entry["id"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", sid) or sid in ids:
            raise ValueError(f"{sid}: Ungültige oder doppelte ID.")
        if sid in RESERVIERTE_IDS:
            raise ValueError(f"{sid}: Die ID ist für eine Katalogseite reserviert.")
        ids.add(sid)
        generator_felder(entry)
        if "echttest" in entry:
            test = entry["echttest"]
            port = test.get("port") if isinstance(test, dict) else None
            if type(port) is not int or not 1 <= port <= 65535:
                raise ValueError(f"{sid}: echttest.port muss eine Ganzzahl von 1 bis 65535 sein.")


def validiere(entries):
    entries = list(entries)
    katalogschema(entries)
    for entry in entries:
        sid = entry["id"]
        if not isinstance(entry.get("sha256"), str) or not re.fullmatch(r"[a-f0-9]{64}", entry["sha256"]):
            raise ValueError(f"{sid}: Ungültige SHA-256-Prüfsumme.")
        for field in ("app_lizenz", "beschreibung_lang_de", "beschreibung_lang_en"):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError(f"{sid}: {field} fehlt.")
        for field in ("beschreibung_lang_de", "beschreibung_lang_en"):
            sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", entry[field].strip())
            if not 3 <= len(sentences) <= 5 or not re.search(r"[.!?]$", sentences[-1]):
                raise ValueError(f"{sid}: {field} braucht drei bis fünf Sätze.")
        for field in ("webseite", "doku", "quellcode", "quellcode_app", "quellcode_oberflaeche"):
            if field not in entry and field in ("quellcode_app", "quellcode_oberflaeche"):
                continue
            value = entry.get(field)
            parts = urlsplit(value) if isinstance(value, str) else None
            if not parts or parts.scheme != "https" or not parts.hostname or parts.username:
                raise ValueError(f"{sid}: {field} braucht eine HTTPS-Adresse.")
            if field == "quellcode" and (parts.hostname not in {"github.com", "codeberg.org"}
                                       or len(parts.path.strip("/").split("/")) != 2):
                raise ValueError(f"{sid}: {field} muss auf das Repository zeigen.")
        for suffix in ("de", "en"):
            notes = entry.get("hinweise_" + suffix, [])
            notes = [notes] if isinstance(notes, str) else notes
            if not isinstance(notes, list) or any(not isinstance(note, str) or not note.strip() for note in notes):
                raise ValueError(f"{sid}: hinweise_{suffix} braucht Text oder eine Liste mit Texten.")
        if ("hinweise_de" in entry) != ("hinweise_en" in entry):
            raise ValueError(f"{sid}: Hinweise müssen zweisprachig sein.")
        if ("nach_installation_de" in entry) != ("nach_installation_en" in entry):
            raise ValueError(f"{sid}: Einrichtungsschritte müssen zweisprachig sein.")
        for suffix in ("de", "en"):
            field = "nach_installation_" + suffix
            if field in entry:
                steps = entry[field]
                if (not isinstance(steps, list) or not 5 <= len(steps) <= 8
                        or any(not isinstance(step, str) or not step.strip() for step in steps)):
                    raise ValueError(f"{sid}: {field} braucht fünf bis acht Schritte.")
        value = entry.get("hinzugefuegt", "")
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError(f"{sid}: hinzugefuegt braucht ein ISO-Datum.")


def rss(entries, en, base, display_name):
    language = "en" if en else "de"
    url = base + ("en/" if en else "") + "scripts/"
    ns = "http://www.w3.org/2005/Atom"
    ET.register_namespace("atom", ns)
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, f"{{{ns}}}link", {"href": url + "neu.xml", "rel": "self",
                                            "type": "application/rss+xml"})
    for key, value in {
        "title": "Nodvard Scripts",
        "link": url,
        "description": "New scripts in the Nodvard catalog." if en else "Neue Skripte im Nodvard-Katalog.",
        "language": language,
    }.items():
        ET.SubElement(channel, key).text = value
    entries = sorted(entries, key=lambda entry: entry["id"])
    entries.sort(key=lambda entry: entry["hinzugefuegt"], reverse=True)
    for entry in entries:
        link = f"{url}{entry['id']}.html"
        added = datetime.combine(date.fromisoformat(entry["hinzugefuegt"]), time(), tzinfo=timezone.utc)
        item = ET.SubElement(channel, "item")
        for key, value in {"title": display_name(entry, en), "link": link, "guid": link,
                           "description": entry["beschreibung_" + language],
                           "pubDate": format_datetime(added, usegmt=True)}.items():
            ET.SubElement(item, key).text = value
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8") + "\n"
