# YTTitan-scraper

Ein kompakter YouTube-Video- und Playlist-Downloader
mit grafischer Desktop-Oberfläche.

## Funktionen

- Einzelne YouTube-Videos herunterladen (mit Prüfung auf konkrete Video-Adressen)
- Vollständige Playlisten herunterladen (inklusive Anzeige von Teilerfolgen)
- Laufende Downloads kontrolliert abbrechen
- Videos im MP4-Format speichern
- Speicherort frei auswählen
- Download-Fortschritt anzeigen
- Nicht verfügbare Playlist-Einträge überspringen

## Voraussetzungen

- Python 3.10 oder neuer
- FFmpeg und FFprobe
- libxcb-cursor0 (für Qt unter X11)
- Node.js (für die JavaScript-Unterstützung)

## Installation unter Linux

    git clone https://github.com/nstawin/YTTitan-scraper.git
    cd YTTitan-scraper
    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -e .

## Anwendung starten

    python -m yttitan

## Entwicklung und Tests

    python -m pip install -e ".[dev]"
    python -m pytest -v
    ruff check .
    ruff format --check .

## Branching

- main: stabiler Produktivstand
- dev: Entwicklungs- und Teststand
- feature/*: Entwicklung einzelner Funktionen

Änderungen werden über Pull Requests übernommen.

## CI-Pipeline

Bei Pull Requests auf dev und main werden automatisch
folgende Prüfungen durchgeführt:

- Pytest: automatisierte Tests
- Ruff: Codequalität und Formatierung
- Gitleaks: Prüfung auf eingecheckte Zugangsdaten

## Rechtlicher Hinweis

Die Anwendung ist ausschließlich für Inhalte vorgesehen,
für deren Download eine entsprechende Berechtigung vorliegt.
