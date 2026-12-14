"""Liest Compose als Daten und erzeugt die eingeschränkte Einreichungsvariante."""

import json
from pathlib import Path
import re
import subprocess

from versionen_pruefen import DIGEST, referenz


PARSER = Path(__file__).with_name("compose_lesen.cjs")


NAME = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*")
ENV = re.compile(r"[A-Z_][A-Z0-9_]{0,63}")
PORT = re.compile(r"([1-9][0-9]{0,4}):([1-9][0-9]{0,4})(?:/(?:tcp|udp))?")
PFAD = re.compile(r"(?:[a-zA-Z0-9_][a-zA-Z0-9_.-]*)(?:/[a-zA-Z0-9_][a-zA-Z0-9_.-]*)*")
ENV_DATEI = ".nodvard.env"


def yaml_werkzeug(modus, inhalt):
    result = subprocess.run(["node", PARSER, modus], input=inhalt, encoding="utf-8",
                            capture_output=True, timeout=10, check=False)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "Compose-Parser fehlgeschlagen.")
    return result.stdout


def lade_compose(text):
    if not isinstance(text, str) or not 0 < len(text) <= 64000:
        raise ValueError("Compose-Inhalt fehlt oder ist zu groß.")
    daten = json.loads(yaml_werkzeug("lesen", text))
    if not isinstance(daten, dict) or not isinstance(daten.get("services"), dict) or not daten["services"]:
        raise ValueError("Compose braucht mindestens einen Dienst.")
    return daten


def image_pin(pin):
    if not isinstance(pin, str):
        raise ValueError("Image muss eine feste Referenz mit Digest sein.")
    name_tag, _, digest = pin.partition("@")
    name, _, tag = name_tag.rpartition(":")
    referenz(name)
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", tag) or not DIGEST.fullmatch(digest):
        raise ValueError(f"Image braucht einen Tag und SHA-256-Digest: {pin!r}")
    return pin


def liste(daten, feld):
    werte = daten.get(feld, [])
    if not isinstance(werte, list) or any(not isinstance(wert, str) for wert in werte):
        raise ValueError(f"{feld} muss eine Liste aus Textwerten sein.")
    if len(werte) != len(set(werte)):
        raise ValueError(f"{feld} enthält doppelte Werte.")
    return werte


def volume(wert, sid):
    quelle, trennzeichen, ziel_modus = wert.partition(":")
    ziel, _, modus = ziel_modus.partition(":")
    projekt = f"/opt/{sid}"
    if quelle.startswith("./"):
        quelle = quelle[2:]
    elif quelle.startswith(projekt + "/"):
        quelle = quelle[len(projekt) + 1:]
    else:
        raise ValueError("Volumes brauchen einen Pfad unter /opt/" + sid + ".")
    if (not trennzeichen or not PFAD.fullmatch(quelle) or not ziel.startswith("/")
            or not PFAD.fullmatch(ziel[1:]) or modus not in ("", "ro", "rw")
            or any("docker.sock" in teil.lower() for teil in (quelle, ziel))):
        raise ValueError(f"Unzulässiges Volume: {wert!r}")
    return f"./{quelle}:{ziel}" + (f":{modus}" if modus else "")


def einreichung_compose(text, sid):
    daten = lade_compose(text)
    if set(daten) - {"services", "x-nodvard-env"}:
        raise ValueError("Unzulässiger Compose-Schlüssel außerhalb von services.")
    env = liste(daten, "x-nodvard-env")
    if any(not ENV.fullmatch(name) for name in env):
        raise ValueError("In x-nodvard-env sind nur Variablennamen zulässig.")
    dienste = {}
    verwendet_env = False
    for name, dienst in daten["services"].items():
        if not NAME.fullmatch(name) or not isinstance(dienst, dict):
            raise ValueError("Ungültiger Dienstname oder Diensteintrag.")
        if set(dienst) - {"image", "ports", "volumes", "env_file", "restart"}:
            raise ValueError(f"{name}: Unzulässiger Compose-Schlüssel.")
        neu = {"image": image_pin(dienst.get("image")), "restart": "unless-stopped"}
        if dienst.get("restart", "unless-stopped") != "unless-stopped":
            raise ValueError(f"{name}: Unzulässige Restart-Regel.")
        ports = liste(dienst, "ports")
        for port in ports:
            match = PORT.fullmatch(port)
            if not match or any(int(wert) > 65535 for wert in match.groups()):
                raise ValueError(f"{name}: Ungültige Portzuordnung.")
        if ports:
            neu["ports"] = ports
        volumes = liste(dienst, "volumes")
        if volumes:
            neu["volumes"] = [volume(wert, sid) for wert in volumes]
        if "env_file" in dienst:
            if liste(dienst, "env_file") != [ENV_DATEI] or not env:
                raise ValueError(f"{name}: Nur die erzeugte Datei {ENV_DATEI} ist zulässig.")
            verwendet_env = True
            neu["env_file"] = [ENV_DATEI]
        dienste[name] = neu
    if env and not verwendet_env:
        raise ValueError(f"x-nodvard-env braucht mindestens einen Verweis auf {ENV_DATEI}.")
    return yaml_werkzeug("schreiben", json.dumps({"services": dienste})), env


def laufzeit_images(daten):
    images = {}
    if set(daten) & {"include"}:
        raise ValueError("Compose darf keine zusätzlichen Projekte einbinden.")
    for name, dienst in daten["services"].items():
        if not isinstance(dienst, dict) or set(dienst) & {"build", "extends", "provider"}:
            raise ValueError("Jeder Dienst braucht ein direkt angegebenes Image.")
        images[name] = image_pin(dienst.get("image"))
    return images
