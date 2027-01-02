# Sicherheitskorrektur S-1 (QS-Prüfung vom 02.01.2027), behoben mit Version 1.0.68

**Veröffentlicht am 02.01.2027, nach dem Release 1.0.68.** Der Bericht nennt nur, was in 1.0.68 behoben ist, und keine Nachstellung.

## Fund

| Punkt | Inhalt |
|---|---|
| Bereich | Desktop, Reiter „Ergebnisse“: Hinweis, der beim Zeigen auf eine Zelle erscheint (`desktop_ergebnis.py`) |
| Einstufung | mittel |
| Beobachtung | Qt deutet einen Hinweis als HTML, sobald der Text danach aussieht. Die Notiz zur Disziplin ging ungeschützt hinein. Enthielt sie HTML, wurde es gedeutet statt wörtlich angezeigt, und dabei konnte ein Bild nachgeladen werden, dessen Ort die Notiz vorgab. |
| Voraussetzung | Jemand trägt so eine Notiz ein, zum Beispiel mit einem Zugang zur Web-Version oder in einer weitergegebenen Termin-Datei, und sie kommt auf den PC. Dort muss jemand auf die Zelle zeigen. |
| Betroffen | 1.0.65 bis 1.0.67 (vorher stand die Notiz nicht im Hinweis) |
| Behebung | Die Notiz geht durch `_klartext_tooltip` und erscheint wörtlich. |

Dass die Lücke ausgenutzt wurde, ist nicht bekannt.

## Gleich mit umgestellt

- Hinweis am Web-Knopf der Checkliste (`desktop_checkliste.py`, nur 1.0.67): Er enthält Angaben zum Termin.
- Hinweis an der Statusspalte der Ergebnistabelle: nur zur Sicherheit, die Gründe bei Abbruch und Disqualifikation sind feste Texte.
- Hinweis mit dem Speicherort im Startfenster (`desktop_start.py`): zur Sicherheit, der Pfad stammt vom eigenen PC.

## Statuszeilen (C45)

Am 28.11.2026 blieb als H5/C45 akzeptiert, dass Statuszeilen HTML deuten könnten, weil ein `QLabel` nichts nachlade. Das stimmt nicht,
es lädt Bilder nach. Die Nachprüfung ergab aber auch: Die Statuszeilen waren schon damals auf reinen Text gestellt (nachgesehen in 1.0.64
und 1.0.66) und sind es weiter. Eine Lücke bestand dort also nicht, C45 ist überholt.

## Was ihr tun müsst

Auf allen PCs 1.0.68 installieren. An den Terminen ändert sich nichts.
