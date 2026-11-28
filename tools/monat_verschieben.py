"""Verschiebt den laufenden Monat aus Fortschritt.md nach historie/<JJJJ-MM>.md (Regel aus CLAUDE.md).

Aufruf:  python monat_verschieben.py <Projektordner> <JJJJ-MM> "<Monatsname Jahr>" <neuer Monat TT.MM.JJJJ> ["Inhalt für historie/README.md"]
Beispiel: python monat_verschieben.py . 2026-11 "November 2026" 01.12.2026
Schreibt nur in <Projektordner>. Stellt Verweise der Form `Fortschritt.md` „Titel“ in allen .md-Dateien
(außer historie/) auf das Archiv um, wenn der Titel eine Überschrift des verschobenen Monats ist. Kein Commit.
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")  # Umlaute auch bei Umleitung unter Windows (cp1252)

wurzel, monat, monatsname, neu_ab = sys.argv[1:5]
readme_inhalt = sys.argv[5] if len(sys.argv) > 5 else monatsname
if not re.fullmatch(r"\d{4}-\d{2}", monat) or not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", neu_ab):
    sys.exit("Der Monat muss JJJJ-MM heißen und das Datum TT.MM.JJJJ.")
neu_monat = f"{neu_ab[3:5]}.{neu_ab[6:]}"
ziel_datei = f"historie/{monat}.md"

LAUFEND = ("**Laufende Historie (ab {m}).** Ältere Monate stehen unverändert in `historie/` (Übersicht: "
           "`historie/README.md`). Zum Nachlesen eines früheren Beschlusses dort suchen (`git grep -i \"Stichwort\" "
           "-- historie`); den aktuellen Stand liefern `OFFEN.md`, `Architektur.md` und `entscheidungen/`.")

QUOTE_AUF, QUOTE_ZU = "„", "“"
MUSTER_TITEL = re.compile("(Fortschritt\\.md)(`?)((?:,\\s*Abschnitte?)?[  ])(" + QUOTE_AUF + "[^" + QUOTE_ZU + "\\n]+" + QUOTE_ZU + ")")
MUSTER_DATUM = re.compile("Fortschritt\\.md \\((\\d\\d\\.\\d\\d\\.\\d{4}), ([^)\\n]*)\\)")


def lies(p):
    with open(os.path.join(wurzel, p), encoding="utf-8", newline="") as f:
        return f.read()


def schreibe(p, text):
    with open(os.path.join(wurzel, p), "w", encoding="utf-8", newline="") as f:
        f.write(text)


if os.path.exists(os.path.join(wurzel, ziel_datei)):
    sys.exit(f"{ziel_datei} gibt es schon - nichts geändert (das Archiv würde überschrieben).")
alt = lies("Fortschritt.md")
if not re.search(r"\| `Fortschritt.md` \(Wurzel\) \|[^\n]*\n", lies("historie/README.md").replace("\r\n", "\n")):
    sys.exit("Zeile Fortschritt.md (Wurzel) fehlt in historie/README.md - nichts geändert.")
nl = "\r\n" if "\r\n" in alt else "\n"
alt_lf = alt.replace("\r\n", "\n")
kopf, trenner, rumpf = alt_lf.partition("\n## ")
assert trenner, "keine Abschnitte gefunden"
rumpf = "## " + rumpf
ueberschriften = [z[3:].strip() for z in rumpf.split("\n") if z.startswith("## ")]

archiv = (f"# Fortschritt-Archiv {monat}\n\nAuszug aus `Fortschritt.md` ({monatsname}, am {neu_ab} unverändert hierher "
          "verschoben). Die laufende Historie steht in `Fortschritt.md`, die Übersicht in `historie/README.md`.\n\n" + rumpf)
schreibe(ziel_datei, archiv.replace("\n", nl))

neu_kopf = "# Fortschritt: SHS-Prüfungsprogramm-Ablösung\n\n" + LAUFEND.format(m=neu_monat) + "\n\n"
neu_abschnitt = (f"## {neu_ab}: {monatsname} nach `{ziel_datei}` verschoben\n\n"
                 f"Der Monat {monatsname} steht unverändert in `{ziel_datei}`; Verweise der Form „Fortschritt.md „Titel““ in "
                 "`OFFEN.md` und `entscheidungen/` zeigen jetzt dorthin.\n")
schreibe("Fortschritt.md", (neu_kopf + neu_abschnitt).replace("\n", nl))

readme = lies("historie/README.md")
rnl = "\r\n" if "\r\n" in readme else "\n"
r_lf = readme.replace("\r\n", "\n")
zeile_alt = re.search(r"\| `Fortschritt.md` \(Wurzel\) \|[^\n]*\n", r_lf)
assert zeile_alt, "Zeile Fortschritt.md (Wurzel) fehlt in historie/README.md"
r_lf = r_lf.replace(zeile_alt.group(0),
                    f"| `{monat}.md` | {readme_inhalt} |\n"
                    f"| `Fortschritt.md` (Wurzel) | laufender Monat (ab {neu_monat}) |\n")
schreibe("historie/README.md", r_lf.replace("\n", rnl))


def passt_titel(titel):
    t = titel.strip(QUOTE_AUF + QUOTE_ZU).rstrip("… ").strip()
    return bool(t) and any(h.startswith(t) for h in ueberschriften)


geaendert, ohne_treffer = [], []
for ordner, dirs, dateien in os.walk(wurzel):
    dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "_unveroeffentlicht", ".hypothesis", ".pytest_cache", ".ruff_cache", "historie")]
    for name in dateien:
        if not name.endswith(".md") or name == "Fortschritt.md":
            continue
        pfad = os.path.join(ordner, name)
        rel = os.path.relpath(pfad, wurzel)
        try:
            with open(pfad, encoding="utf-8", newline="") as f:
                text = f.read()
        except UnicodeDecodeError:
            print("übersprungen (kein UTF-8):", rel)
            continue
        zaehler = [0]

        def ersetze_titel(m):
            if passt_titel(m.group(4)):
                zaehler[0] += 1
                return ziel_datei + m.group(2) + m.group(3) + m.group(4)
            ohne_treffer.append((rel, m.group(4)))
            return m.group(0)

        def ersetze_datum(m):
            erstes = m.group(2).split()[0].rstrip(",)").lower() if m.group(2).split() else ""
            if erstes and any(h.startswith(m.group(1) + ":") and erstes in h.lower() for h in ueberschriften):
                zaehler[0] += 1
                return f"{ziel_datei} ({m.group(1)}, {m.group(2)})"
            ohne_treffer.append((rel, m.group(0)))
            return m.group(0)

        neu = MUSTER_DATUM.sub(ersetze_datum, MUSTER_TITEL.sub(ersetze_titel, text))
        if neu != text:
            with open(pfad, "w", encoding="utf-8", newline="") as f:
                f.write(neu)
            geaendert.append((rel, zaehler[0]))

print("Archiv:", ziel_datei, f"({len(ueberschriften)} Abschnitte)")
print("Verweise umgestellt in", len(geaendert), "Dateien, zusammen", sum(a for _, a in geaendert))
for rel, a in geaendert:
    print("  ", rel, a)
print("Verweise ohne Treffer im verschobenen Monat (bleiben unverändert):", len(ohne_treffer))
for rel, t in ohne_treffer:
    print("  ", rel, t)
rest = []
for rel in ["OFFEN.md"] + [os.path.join("entscheidungen", n) for n in sorted(os.listdir(os.path.join(wurzel, "entscheidungen")))]:
    for nr, zeile in enumerate(lies(rel).split("\n"), 1):
        if "Fortschritt.md" in zeile and "historie/" not in zeile:
            rest.append(f"{rel}:{nr}: {zeile.strip()[:110]}")
print("Verbleibende Erwähnungen von Fortschritt.md in OFFEN.md/entscheidungen (von Hand ansehen):", len(rest))
for z in rest:
    print("  ", z)
