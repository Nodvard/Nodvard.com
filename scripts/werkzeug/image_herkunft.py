"""Prüft gepinnte Images mit einer separat freigegebenen Herausgeberliste."""

import subprocess

from freigabe_format import textwert


def image_nachweise(pins, richtlinie):
    if not isinstance(richtlinie, dict) or set(richtlinie) - {"signaturen", "ausnahmen"}:
        raise ValueError("Die Image-Richtlinie akzeptiert signaturen und ausnahmen.")
    signaturen = richtlinie.get("signaturen", {})
    ausnahmen = richtlinie.get("ausnahmen", {})
    if not isinstance(signaturen, dict) or not isinstance(ausnahmen, dict):
        raise ValueError("Signaturen und Ausnahmen brauchen Zuordnungen.")
    nachweise = {}
    for pin in sorted(pins):
        name_tag, digest = pin.split("@")
        repository = name_tag.rpartition(":")[0]
        if pin in ausnahmen:
            if not textwert(ausnahmen[pin]):
                raise ValueError(f"Ausnahme braucht eine Begründung und einen Review-Verweis: {pin}")
            nachweise[pin] = {"ausnahme": ausnahmen[pin]}
            continue
        info = signaturen.get(repository)
        if (not isinstance(info, dict) or set(info) != {"identity", "issuer"}
                or not all(map(textwert, info.values())) or not info["issuer"].startswith("https://")):
            raise ValueError(f"Kein freigegebener Image-Herausgeber oder Ausnahme: {pin}")
        result = subprocess.run([
            "cosign", "verify", "--certificate-identity=" + info["identity"],
            "--certificate-oidc-issuer=" + info["issuer"], f"{repository}@{digest}",
        ], stdout=subprocess.DEVNULL, timeout=120, check=False)
        if result.returncode:
            raise ValueError(f"Upstream-Signatur konnte nicht geprüft werden: {pin}")
        nachweise[pin] = info
    return nachweise
