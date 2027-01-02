# Software-Stückliste (Übersicht)

Diese Datei wird erzeugt: `python tools/stueckliste.py uebersicht --schreiben`. Nicht von Hand ändern; ein Test
vergleicht sie mit `requirements*.txt`, `Containerfile`, `compose.yaml` und den Build-Abläufen.

Hier stehen die wichtigsten Bausteine. Bei einem Bereich („ab …, unter …“) nimmt der Build die neueste passende Version.
Was in einem Release **genau** steckt, auch alle mitgezogenen Pakete, steht in den Stücklisten (SBOM, Format CycloneDX)
`SHS-Stueckliste-….cdx.json` beim [jeweiligen Release](https://github.com/mbruver-source/SHS/releases/latest).

## Desktop (Windows, macOS, Linux)

| Baustein | Version | Wofür |
|---|---|---|
| Python | 3.14 | Laufzeit, im Programm enthalten |
| pypdf | ab 7.4.2, unter 8 | Einlesen der Anmeldeformulare |
| PySide6 | ab 6.11, unter 7 | Oberfläche (Qt) |
| pyzipper | ab 0.4.0, unter 1 | verschlüsselte Datensicherung |
| reportlab | ab 4.0, unter 6 | PDF-Ausgabe |
| PyInstaller | 6.22.3 | packt das Programm und startet es |
| Inno Setup | 6.7.1 | Setup-Datei für Windows |
| AppImage-Runtime | 20251108 | AppImage für Linux |

## Web-Version (Container)

| Baustein | Version | Wofür |
|---|---|---|
| Python (Image `python:3.14.11-slim`, Debian) | 3.14.11 | Laufzeit der Web-Version |
| Flask | ab 3.1, unter 4 | Web-Oberfläche |
| psycopg2-binary | ab 2.9.11, unter 3 | Zugriff auf PostgreSQL |
| reportlab | ab 4.0, unter 6 | PDF-Ausgabe |
| waitress | ab 3.0, unter 4 | Webserver im Container |
| PostgreSQL (eigenes Image) | 16.16 | Datenbank |
| Caddy (eigenes Image) | 2.11.9 | verschlüsselte Verbindung (HTTPS) |

## Schriften und Symbole

| Baustein | Quelle | Lizenz |
|---|---|---|
| DejaVu-Schriften (PDF-Ausgabe) | im Repo | Bitstream Vera / Arev Fonts License |
| Tabler Icons (Symbole der Oberfläche) | im Repo | MIT |
| Atkinson Hyperlegible Next (Schrift der Oberfläche) | im Repo | SIL Open Font License 1.1 |
