# YTTitan-scraper

Eine kompakte Python-Desktop-Anwendung zum Herunterladen einzelner YouTube-Videos und Playlists mit PySide6, yt-dlp und FFmpeg.

## Ansichten

| Hauptfenster | Laufender Download (simuliert) |
| --- | --- |
| ![Hauptfenster im Ausgangszustand](docs/screenshots/main-window.png) | ![Laufender Download mit Fortschrittsanzeige](docs/screenshots/download-progress.png) |

| Schließen während eines Downloads (simuliert) |
| --- |
| ![Bestätigungsdialog beim Schließen während eines laufenden Downloads](docs/screenshots/cancel-confirmation.png) |

*Hinweis: Die Aufnahmen des laufenden Downloads und des Bestätigungsdialogs wurden direkt aus der Anwendung heraus mit einem simulierten Download-Zustand erstellt.*

## Funktionen

- Einzelne YouTube-Videos herunterladen (mit Prüfung auf konkrete Video-Adressen)
- Playlists herunterladen (nur reine Playlist-Adressen oder Video-Adressen mit gültigem `list`-Parameter, inklusive Anzeige von Teilerfolgen)
- Laufende Downloads kontrolliert abbrechen und bereits gespeicherte Dateien erhalten
- Videos im MP4-Format speichern (inklusive Remuxing über FFmpeg)
- Download-Erfolg anhand tatsächlich vorhandener Zieldateien prüfen
- Speicherort frei auswählen und Download-Fortschritt anzeigen
- Nicht verfügbare Playlist-Einträge überspringen

## Technische Besonderheiten

- **Klare Trennung von Oberfläche und Engine:** Die grafische Oberfläche (`yttitan/ui.py`) ist sauber von der Download-Logik (`yttitan/downloader.py`) getrennt.
- **Reaktionsfähige Oberfläche durch Hintergrundthreads:** Downloads laufen in einem separaten `QThread` (`DownloadThread`), sodass das Hauptfenster während des gesamten Vorgangs bedienbar bleibt.
- **Kontrollierter, kooperativer Download-Abbruch:** Eine threadsichere Steuerung über `threading.Event` bricht laufende Downloads über den Fortschritts-Hook von `yt-dlp` kooperativ ab, ohne den Worker-Thread gewaltsam zu beenden. Bereits vollständig heruntergeladene Dateien bleiben dabei erhalten.
- **Graceful Shutdown beim Schließen:** Wird das Fenster während eines aktiven Downloads geschlossen, fragt ein Bestätigungsdialog nach, leitet bei Bestätigung den kooperativen Abbruch ein und wartet auf das `finished`-Signal des Threads, bevor sich die Anwendung beendet.
- **Automatisierte Qualitätssicherung:** Das Projekt verfügt über automatisierte Unit- und UI-Regressionstests mit `pytest` (inklusive Offscreen-Tests für die PySide6-Oberfläche) sowie eine CI-Pipeline mit `pytest`, `ruff` und `gitleaks`.

## Voraussetzungen

- Python 3.10 oder neuer
- FFmpeg und FFprobe
- libxcb-cursor0 (für Qt unter X11)
- Node.js (für die JavaScript-Unterstützung von yt-dlp)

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

- `main`: stabiler Produktivstand
- `dev`: Entwicklungs- und Teststand
- `feature/*`: Entwicklung einzelner Funktionen

Änderungen werden über Pull Requests übernommen.

## CI-Pipeline

Bei Pull Requests auf `dev` und `main` werden automatisch folgende Prüfungen durchgeführt:

- **Pytest:** automatisierte Tests
- **Ruff:** Codequalität und Formatierung
- **Gitleaks:** Prüfung auf eingecheckte Zugangsdaten

## Rechtlicher Hinweis

Die Anwendung ist ausschließlich für Inhalte vorgesehen, für deren Download eine entsprechende Berechtigung vorliegt.
