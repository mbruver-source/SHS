# Symbole der Oberfläche

Die SVG-Dateien in diesem Ordner (außer `menue-*.svg`) sind unveränderte Outline-Symbole aus **Tabler Icons**:

- Quelle: <https://tabler.io/icons>
- Paket: `@tabler/icons` in Version 3.49.0 (Ordner `icons/outline/`)
- Lizenz: MIT, Text in `LICENSE-Tabler.txt` (Copyright (c) 2020-2026 Paweł Kuna)

Ausnahme: Die Dateien `menue-*.svg` (Seitenleiste, seit 23.12.2026) sind für dieses Programm
gezeichnet und stammen nicht aus Tabler Icons. Sie verwenden dasselbe Raster (24 × 24).

Das Programm färbt alle Symbole erst beim Zeichnen ein (`currentColor` wird ersetzt, siehe
`desktop_gemeinsam.symbol`). Welche Symbole die Oberfläche verwendet, steht in
`desktop_gemeinsam.SYMBOL_NAMEN`; der Selbsttest der gebauten Fassung prüft sie.
Eingeführt mit dem Erscheinungsbild „Beagle“ (Marco 01.11.2026).
