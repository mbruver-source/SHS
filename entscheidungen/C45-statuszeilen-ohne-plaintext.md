# C45: Statuszeilen deuten echte HTML-Tags in Namen als HTML

- **Status:** akzeptiertes Restrisiko / abgelehnt
- **Bereich:** Desktop
- **Datum:** 28.11.2026 (Marco, Durchsicht Runde 2)

## Entscheidung

Die Statuszeilen (`status_label` in den Reitern) bleiben im Qt-Automodus. Ein Name mit einem echten HTML-Tag
(z. B. `<b>`) würde dort formatiert angezeigt. Nicht umgesetzt: ein gemeinsames Hilfsstück, das `PlainText` setzt.

## Grund

Rein kosmetisch: Ein `QLabel` lädt nichts nach, und Qt erkennt nur bekannte Tags (`<Müller>` bleibt Text). Echte
Namen enthalten keine solchen Tags. Aufwand S bei 14 Stellen, kein Nutzen.

## Wann neu bewerten

Wenn eine Statuszeile Text aus fremden Quellen (Import, Web) mit Verweisen anzeigt oder Qt das Verhalten ändert.

## Fundstellen

- `historie/2026-11.md`, Abschnitt „28.11.2026: Zweite Durchsicht …“
