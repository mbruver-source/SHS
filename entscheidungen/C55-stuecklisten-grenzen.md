# C55: Stücklisten: bekannte Grenzen

- **Status:** akzeptiertes Restrisiko
- **Bereich:** Sonstiges
- **Datum:** 02.01.2027 (Marco, Vorbereitung des Builds)

## Entscheidung

Die Software-Stücklisten am Release bleiben mit diesen Grenzen:

1. Welche Bibliotheken in Qt selbst stecken, steht nicht einzeln darin, nur ein Hinweis darauf.
2. Für die Container-Images gibt es Listen nur für normale PCs (amd64), nicht für ARM.
3. Verrät eine Bibliothek ihre Version nicht, steht sie ohne Version in der Liste.
4. Fehlt eine Liste, erscheint das Release trotzdem.

## Grund

PySide6 nennt die eingebauten Bibliotheken von Qt nirgends; sie zu raten wäre schlechter als der offene Hinweis. Die Stücklisten sind
eine Zugabe und sollen einen fertigen Installer nicht aufhalten. Der fehlgeschlagene Schritt ist im Lauf auf GitHub zu sehen.

## Wann neu bewerten

Wenn PySide6 eine eigene Stückliste mitliefert, wenn Vereine die Web-Version auf ARM-Geräten betreiben oder wenn jemand vollständige
Listen verlangt.

## Fundstellen

- `Fortschritt.md`, Abschnitt „02.01.2027: Software-Stücklisten (SBOM) je Release (Marco)“
- `tools/stueckliste.py`, `.github/workflows/build-container.yml`, `.github/workflows/build-installer.yml`
