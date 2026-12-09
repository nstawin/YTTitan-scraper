"""Grafische Benutzeroberfläche von YTTitan."""

import shutil
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from yttitan import __version__
from yttitan.downloader import (
    DownloadErgebnis,
    einzelvideo_url_gueltig,
    ergebnis_meldung,
    herunterladen,
    url_gueltig,
)


class DownloadThread(QThread):
    """Führt den Download im Hintergrund aus."""

    fortschritt = Signal(int)
    status = Signal(str)
    erfolgreich = Signal(object)
    fehler = Signal(str)

    def __init__(self, url, ziel, playlist):
        super().__init__()
        self.url = url
        self.ziel = ziel
        self.playlist = playlist

    def aktualisieren(self, daten):
        """Übermittelt den aktuellen Fortschritt."""
        if daten.get("status") == "downloading":
            gesamt = daten.get("total_bytes") or daten.get("total_bytes_estimate")
            geladen = daten.get("downloaded_bytes", 0)

            if gesamt:
                self.fortschritt.emit(min(100, int(geladen / gesamt * 100)))

            self.status.emit("Video wird heruntergeladen ...")

        elif daten.get("status") == "finished":
            self.status.emit("Datei wird verarbeitet ...")

    def run(self):
        try:
            ergebnis = herunterladen(
                self.url,
                self.ziel,
                self.playlist,
                self.aktualisieren,
            )
        except Exception as fehler:
            self.fehler.emit(str(fehler))
        else:
            self.erfolgreich.emit(ergebnis)


class Hauptfenster(QWidget):
    """Hauptfenster der Anwendung."""

    def __init__(self):
        super().__init__()
        self.thread = None

        self.setWindowTitle(f"YTTitan – v{__version__}")
        self.setMinimumSize(550, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(14)

        titel = QLabel("YTTitan")
        titel.setObjectName("titel")
        layout.addWidget(titel)

        untertitel = QLabel("Video- und Playlist-Downloader")
        untertitel.setObjectName("untertitel")
        layout.addWidget(untertitel)

        layout.addSpacing(12)
        layout.addWidget(QLabel("YouTube-Adresse"))

        self.url = QLineEdit()
        self.url.setPlaceholderText("https://www.youtube.com/...")
        layout.addWidget(self.url)

        modus = QHBoxLayout()

        self.einzelvideo = QRadioButton("Einzelvideo")
        self.einzelvideo.setChecked(True)

        self.playlist = QRadioButton("Playlist")

        modus.addWidget(self.einzelvideo)
        modus.addWidget(self.playlist)
        layout.addLayout(modus)

        layout.addWidget(QLabel("Speicherort"))

        ordner_layout = QHBoxLayout()

        self.ziel = QLineEdit(str(Path.home() / "Downloads" / "YTTitan"))

        self.ordner_button = QPushButton("Auswählen")
        self.ordner_button.clicked.connect(self.ordner_auswaehlen)

        ordner_layout.addWidget(self.ziel)
        ordner_layout.addWidget(self.ordner_button)

        layout.addLayout(ordner_layout)

        self.start_button = QPushButton("Download starten")
        self.start_button.setObjectName("start")
        self.start_button.clicked.connect(self.download_starten)
        layout.addWidget(self.start_button)

        layout.addSpacing(12)

        self.balken = QProgressBar()
        self.balken.setValue(0)
        layout.addWidget(self.balken)

        self.status = QLabel("Bereit zum Download")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        layout.addStretch()

        version = QLabel(f"MP4 | Version {__version__}")
        version.setObjectName("untertitel")
        layout.addWidget(version)

        self.setStyleSheet("""
            QWidget {
                background-color: #111827;
                color: #e5e7eb;
                font-size: 14px;
            }
            QLabel#titel {
                font-size: 32px;
                font-weight: bold;
                color: white;
            }
            QLabel#untertitel {
                color: #9ca3af;
                font-size: 12px;
            }
            QLineEdit {
                background-color: #1f2937;
                border: 1px solid #374151;
                border-radius: 8px;
                padding: 8px;
                min-height: 24px;
            }
            QLineEdit:focus {
                border-color: #ef4444;
            }
            QPushButton {
                background-color: #374151;
                border: none;
                border-radius: 8px;
                padding: 8px;
                min-height: 24px;
            }
            QPushButton:hover {
                background-color: #4b5563;
            }
            QPushButton#start {
                background-color: #dc2626;
                color: white;
                font-weight: bold;
            }
            QPushButton#start:hover {
                background-color: #ef4444;
            }
            QPushButton:disabled,
            QPushButton#start:disabled {
                background-color: #374151;
                color: #9ca3af;
            }
            QProgressBar {
                background-color: #374151;
                border: none;
                border-radius: 7px;
                text-align: center;
                min-height: 24px;
            }
            QProgressBar::chunk {
                background-color: #dc2626;
                border-radius: 7px;
            }
            QRadioButton {
                padding: 8px;
                spacing: 10px;
            }
            QRadioButton::indicator {
                width: 16px;
                height: 16px;
                border: 2px solid #6b7280;
                border-radius: 9px;
                background-color: #1f2937;
            }
            QRadioButton::indicator:checked {
                background-color: #dc2626;
                border-color: #ef4444;
            }
        """)

    def ordner_auswaehlen(self):
        """Öffnet die Verzeichnisauswahl."""
        ordner = QFileDialog.getExistingDirectory(
            self,
            "Speicherort auswählen",
            str(Path.home()),
        )

        if ordner:
            self.ziel.setText(ordner)

    def download_starten(self):
        """Prüft die Eingaben und startet den Download."""
        url = self.url.text().strip()

        if not url_gueltig(url):
            QMessageBox.warning(
                self,
                "Ungültige Adresse",
                "Bitte eine gültige YouTube-Adresse eingeben.",
            )
            return

        if not self.playlist.isChecked() and not einzelvideo_url_gueltig(url):
            QMessageBox.warning(
                self,
                "Ungültige Einzelvideo-Adresse",
                "Im Einzelvideo-Modus bitte eine konkrete Video-Adresse eingeben "
                "(keine Playlist- oder Kanal-Adresse).",
            )
            return

        if not self.ziel.text().strip():
            QMessageBox.warning(
                self,
                "Speicherort fehlt",
                "Bitte einen Speicherort auswählen.",
            )
            return

        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            QMessageBox.warning(
                self,
                "FFmpeg fehlt",
                "Bitte FFmpeg und FFprobe installieren.",
            )
            return

        self.balken.setValue(0)
        self.status.setText("Download wird vorbereitet ...")
        self.eingaben_aktivieren(False)

        self.thread = DownloadThread(
            url,
            Path(self.ziel.text().strip()),
            self.playlist.isChecked(),
        )

        self.thread.fortschritt.connect(self.balken.setValue)
        self.thread.status.connect(self.status.setText)
        self.thread.erfolgreich.connect(self.download_erfolgreich)
        self.thread.fehler.connect(self.download_fehler)
        self.thread.finished.connect(self.download_beendet)
        self.thread.start()

    def eingaben_aktivieren(self, aktiv):
        """Aktiviert oder deaktiviert die Bedienelemente."""
        for element in (
            self.url,
            self.ziel,
            self.einzelvideo,
            self.playlist,
            self.ordner_button,
            self.start_button,
        ):
            element.setEnabled(aktiv)

    def download_erfolgreich(self, ergebnis: DownloadErgebnis):
        self.balken.setValue(100)
        self.status.setText(ergebnis_meldung(ergebnis))

    def download_fehler(self, meldung):
        self.status.setText("Download fehlgeschlagen.")
        QMessageBox.warning(self, "Downloadfehler", meldung)

    def download_beendet(self):
        self.eingaben_aktivieren(True)

    def closeEvent(self, ereignis):
        """Verhindert das Schließen während eines Downloads."""
        if self.thread is not None and self.thread.isRunning():
            QMessageBox.information(
                self,
                "Download läuft",
                "Bitte den laufenden Download abschließen lassen.",
            )
            ereignis.ignore()
        else:
            ereignis.accept()
