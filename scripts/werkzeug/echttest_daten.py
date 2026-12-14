"""Validiert den Echttest-Plan und schreibt das Ergebnis für die Shell."""

import argparse
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from katalog_daten import ID, atomar_schreiben, installer, lesen, sha256, skripte

RAM_METHODEN = {"cgroup_anon_kernel", "free_used"}
HASH = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


def datei_aus_commit(wurzel, commit, pfad):
    name = Path(pfad).as_posix()
    baum = subprocess.check_output(["git", "ls-tree", "-z", commit, "--", name], cwd=wurzel, timeout=15)
    if not baum.startswith((b"100644 blob ", b"100755 blob ")):
        raise ValueError(f"{name}: Keine reguläre Datei im Inventar-Commit.")
    return subprocess.check_output(["git", "cat-file", "blob", f"{commit}:{name}"], cwd=wurzel, timeout=15)


def plan_erstellen(wurzel, lauf, ids, *, inventar_commit=None):
    inventar = None
    if inventar_commit is None:
        def datei(pfad):
            return (wurzel / pfad).read_bytes()
    else:
        if not COMMIT.fullmatch(inventar_commit):
            raise ValueError("Vollständige Inventar-Commit-ID erforderlich.")

        def datei(pfad):
            return datei_aus_commit(wurzel, inventar_commit, pfad)

        freigabe = json.loads(datei("scripts/echttest-inventar.json"))
        inventar = freigabe["installer"]
        if (freigabe["schema"] != 1 or not HASH.fullmatch(freigabe["lib_sha256"])
                or not isinstance(inventar, dict) or not inventar
                or any(not ID.fullmatch(app) or not HASH.fullmatch(wert) for app, wert in inventar.items())):
            raise ValueError("Ungültiges Echttest-Inventar.")
        if offen := set(ids) - inventar.keys():
            raise ValueError("Keine Echttest-Freigabe im Inventar für " + ", ".join(sorted(offen)))

    katalog = json.loads(datei("scripts/katalog.json"))
    lokal = {}
    for eintrag in skripte(katalog):
        if installer(eintrag):
            app = eintrag["id"]
            if app in lokal:
                raise ValueError(f"Doppelte App-ID {app}")
            lokal[app] = eintrag
    if len(ids) != len(set(ids)):
        raise ValueError("Doppelte App-ID in der Auswahl")
    auswahl = ids or list(inventar if inventar is not None else lokal)
    unbekannt = set(auswahl) - lokal.keys()
    if unbekannt:
        raise ValueError("Keine lokalen Installer für " + ", ".join(sorted(unbekannt)))
    if not auswahl:
        raise ValueError("Keine lokalen Installer vorhanden")

    kopien = lauf / "installer"
    kopien.mkdir()
    lib = datei("scripts/lib/lxc.sh")
    lib_hash = sha256(lib)
    if inventar is not None and lib_hash != freigabe["lib_sha256"]:
        raise ValueError("Prüfsumme der LXC-Bibliothek passt nicht zum Echttest-Inventar.")
    (kopien / "lxc.sh").write_bytes(lib)
    zeilen = []
    for app in auswahl:
        eintrag = lokal[app]
        daten = datei(installer(eintrag))
        skript_hash = sha256(daten)
        if inventar is not None and skript_hash != inventar[app]:
            raise ValueError(f"{app}: Prüfsumme passt nicht zum Echttest-Inventar.")
        if skript_hash != eintrag["sha256"] or lib_hash != eintrag["lib_sha256"]:
            raise ValueError(f"{app}: Prüfsumme passt nicht zum Katalog")
        test = eintrag["echttest"]
        protokoll = test.get("protokoll", "http")
        port = test["port"]
        pfad = "/" if protokoll == "tcp" else test["pfad"]
        ziel = test.get("ziel", "eth0")
        bild_pfad = test.get("bild_pfad", pfad) if protokoll != "tcp" else False
        if bild_pfad is not False and (not isinstance(bild_pfad, str) or not re.fullmatch(r"/[A-Za-z0-9._~/-]*", bild_pfad)):
            raise ValueError(f"{app}: Ungültiger Bildpfad im Katalog")
        version = eintrag["version"]
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", version):
            raise ValueError(f"{app}: Ungültiger Image-Tag im Katalog")
        if (type(port) is not int or not 0 < port < 65536
                or not any(p["port"] == port and p["protokoll"] == "tcp" for p in eintrag["ports"])
                or not re.fullmatch(r"/[A-Za-z0-9._~/-]*", pfad)
                or ziel not in {"eth0", "loopback"}
                or protokoll not in {"http", "https", "tcp"}):
            raise ValueError(f"{app}: Ungültiger Diensttest im Katalog")
        vorgaben = [eintrag["vorgaben"][k] for k in ("cores", "memory", "disk")]
        if any(type(wert) is not int or wert < 1 for wert in vorgaben):
            raise ValueError(f"{app}: Ungültige Ressourcenvorgaben")
        (kopien / f"{app}.sh").write_bytes(daten)
        werte = (app, *vorgaben, port, pfad, ziel, skript_hash, lib_hash, bild_pfad or "-", version, protokoll)
        zeilen.append("\t".join(map(str, werte)))
    atomar_schreiben(lauf / "plan.tsv", "\n".join(zeilen) + "\n")


def http_ok(code):
    return type(code) is int and (200 <= code < 400 or code == 401)


def ergebnis_speichern(lauf, ct, zeile):
    pfad = lauf / "ergebnis.json"
    ergebnis = lesen(pfad) if pfad.exists() else {"schema": 1, "ctid": ct, "apps": []}
    (app, script, lib, rc, vorher, nachher, reboot, cleanup, dauer, status, protokoll,
     version, proxmox, ram, platte, container_anzahl, bereit, nach_neustart, bild, ram_methode) = zeile
    jetzt = datetime.now(timezone.utc)
    pve_version = re.search(r"(?:^|/)\d+\.\d+(?:\.\d+)*(?=[/\s]|$)", proxmox)
    eintrag = {
        "id": app,
        "datum": jetzt.date().isoformat(),
        "zeitpunkt": jetzt.isoformat(timespec="seconds"),
        "version": version,
        "test_proxmox": pve_version[0].lstrip("/") if pve_version else None,
        "sha256": script,
        "lib_sha256": lib,
        "install_rc": int(rc),
        "protokoll": protokoll,
        "neustart": reboot == "1",
        "aufgeraeumt": cleanup == "1",
        "dauer_sekunden": int(dauer),
        "status": status,
        "bestanden": status == "ok",
        "ram_mib_leerlauf": int(ram) if ram.strip().isdigit() else None,
        "ram_methode": ram_methode if ram_methode in RAM_METHODEN else None,
        "platte_mib": int(platte) if platte.strip().isdigit() else None,
        "container_anzahl": int(container_anzahl) if container_anzahl.strip().isdigit() else None,
        "lxc_anzahl": 1 if bereit else None,
        "sek_bis_bereit": int(bereit) if bereit else None,
        "sek_nach_neustart": int(nach_neustart) if nach_neustart else None,
        "bild": bild or None,
        "bild_sha256": sha256((lauf / bild).read_bytes()) if bild else None,
    }
    if protokoll == "tcp":
        eintrag.update(tcp=vorher == "1", tcp_nach_neustart=nachher == "1")
    else:
        eintrag.update(http=int(vorher), http_nach_neustart=int(nachher))
    ergebnis["apps"].append(eintrag)
    atomar_schreiben(pfad, json.dumps(ergebnis, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="befehl", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("repo", type=Path)
    plan.add_argument("inventar_commit")
    plan.add_argument("lauf", type=Path)
    plan.add_argument("ids", nargs="*")
    ergebnis = sub.add_parser("ergebnis")
    ergebnis.add_argument("lauf", type=Path)
    ergebnis.add_argument("ct", type=int)
    ergebnis.add_argument("werte", nargs=20)
    args = parser.parse_args()
    try:
        if args.befehl == "plan":
            plan_erstellen(args.repo, args.lauf, args.ids, inventar_commit=args.inventar_commit)
        else:
            ergebnis_speichern(args.lauf, args.ct, args.werte)
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as fehler:
        parser.exit(1, f"Fehler: {fehler}\n")


if __name__ == "__main__":
    main()
