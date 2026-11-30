# Nodvard-Scripts-Fabrik

Der PC-Selbstlauf ist aus. Neue Skripte kommen über [Community-Einreichungen](../CONTRIBUTING.md) in die Sammlung.

1. Maintainer prüfen die Einreichung und mergen sie nach bestandenem Pflichtcheck. Die Prüfung im Pull Request erfolgt mit den Werkzeugen des Basisstands.
2. Für vorhandene Skripte erzeugt die Versionsprüfung Vorschläge für neue Image-Versionen. Maintainer prüfen die Versionsupdates und übernehmen die ausgewählten Kandidaten.
3. Der nächtliche Echttest prüft die gemergten Einreichungen und die vorbereiteten Versionsupdates aus dem freigegebenen Inventar. Der Lauf vertraut dem eigenen Repository. Runner, Inventar und Testablauf sind in der [Wartungsanleitung](../werkzeug/LIESMICH.md#auf-proxmox-testen) beschrieben.
4. Übernimm die Testergebnisse mit `aufnehmen.py` und erzeuge die Katalogseiten neu. Die Aufnahme vergleicht die Prüfsummen von Installer und Bibliothek. Prüfe Aufnahmen einzeln vor der Veröffentlichung.

Der [Freigabeablauf](../werkzeug/SICHERHEIT.md) beschreibt die Signatur und die Veröffentlichung der Startbefehle.
