# B13: Python-Version anheben

- **Status:** erledigt (05.12.2026, vorgezogen von Juni 2027)
- **Bereich:** B. Bewusst zurückgestellt (Marcos Entscheidung)
- **Datum:** 19.10.2026

## Entscheidung

Ursprünglich am 19.10.2026: bei Python 3.11 bleiben (CI, Installer, Pakete, Container; Sicherheitsupdates bis Oktober 2027) und etwa Mitte 2027 direkt auf 3.13/3.14 wechseln, nicht über 3.12.

Am 05.12.2026 hat Marco den Wechsel vorgezogen. CI, Installer, Mac-/Linux-Pakete und Container laufen jetzt mit Python 3.14, also derselben Version wie lokal (Anaconda).

## Grund

Für Nutzer bringt der Wechsel kaum etwas. Die Geschwindigkeit hängt an Qt, SQLite und den PDFs. Die Gründe für das Vorziehen liegen beim Entwickeln:
- Lokal und in der CI läuft dieselbe Version. Der 3.11-Prüfer und die Regel „keine Syntax ab 3.12“ entfallen.
- Neuere Versionen der Bibliotheken bleiben erreichbar. Ältere Python-Versionen verlieren ihre Unterstützung dort meist vor dem offiziellen Ende.
- Bis zum Ende der Sicherheitsupdates für 3.11 bleibt genug Puffer.

## Wann neu bewerten

Wenn 3.14 sich dem Ende seiner Unterstützung nähert (Sicherheitsupdates bis Oktober 2030) oder eine Bibliothek 3.14 nicht mehr unterstützt.

## Fundstellen

- `historie/2026-10.md`, Abschnitt „19.10.2026: Python-Version bleibt vorerst 3.11 (Marco)“
- `historie/2026-12.md`, Abschnitt „05.12.2026: Umstellung auf Python 3.14 (Marco)“

Neue Entscheidungen bitte nach `entscheidungen/VORLAGE.md` anlegen und in `OFFEN.md` eintragen.
