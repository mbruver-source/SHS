# B15: Auto-Sicherung

- **Status:** erledigt 02.01.2027
- **Bereich:** B. Bewusst zurückgestellt (Marcos Entscheidung)
- **Datum:** 10.11.2026

## Entscheidung

Auto-Sicherung: Das Dateimuster `{name}_JJJJ-MM-TT_HHMMSS.sqlite` kann bei einem Terminnamen, der selbst so endet, Kopien eines anderen Termins mitzählen und löschen (sehr unwahrscheinlich)

## Erledigt am 02.01.2027

Nachgestellt: Der beschriebene Fall tritt nicht auf, das Muster hat eine feste Länge. Gefunden wurde dabei ein verwandter:
Namen, die sich nur in Zeichen unterscheiden, die im Namen der Kopie ersetzt werden oder am Ende wegfallen („A“ und „A-“),
teilten sich die Kopien. Auf Wunsch von Marco behoben, beide Fälle haben jetzt einen Test.

## Fundstellen

- `Fortschritt.md`, Abschnitt „02.01.2027: Kopien ähnlich benannter Termine getrennt (Marco)“

- `historie/2026-11.md`, Abschnitt „10.11.2026: Automatische Kopie des Termins und Hinweis bei USB-Stick/Netzlaufwerk“

Neue Entscheidungen bitte nach `entscheidungen/VORLAGE.md` anlegen und in `OFFEN.md` eintragen.
