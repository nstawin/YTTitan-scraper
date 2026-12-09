"""Grafische Benutzeroberfläche von YTTitan."""

import shutil
from pathlib import Path
from threading import Event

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
    DownloadAbgebrochenError,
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
    abgebrochen = Signal()
    fehler = Signal(str)

    def __init__(self, url, ziel, playlist):
        super().__init__()
        self.url = url
        self.ziel = ziel
        self.playlist = playlist
        self._abbruch_event = Event()

    def abbrechen(self):
        """Fordert einen kooperativen Abbruch des Downloads an."""
        self._abbruch_event.set()

    def aktualisieren(self, daten):
        """Übermittelt den aktuellen Fortschritt oder bricht bei Bedarf ab."""
        if self._abbruch_event.is_set():
            raise DownloadAbgebrochenError("Download abgebrochen.")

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
                abbrechen=self._abbruch_event,
            )
        except DownloadAbgebrochenError:
            self.abgebrochen.emit()
        except Exception as fehler:
            self.fehler.emit(str(fehler))
        else:
            if self._abbruch_event.is_set():
                self.abgebrochen.emit()
            else:
                self.erfolgreich.emit(ergebnis)


class Hauptfenster(QWidget):
    """Hauptfenster der Anwendung."""

    def __init__(self):
        super().__init__()
        self.thread = None
        self._schliessen_angefordert = False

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

        aktion_layout = QHBoxLayout()

        self.start_button = QPushButton("Download starten")
        self.start_button.setObjectName("start")
        self.start_button.clicked.connect(self.download_starten)

        self.abbrechen_button = QPushButton("Abbrechen")
        self.abbrechen_button.setEnabled(False)
        self.abbrechen_button.clicked.connect(self.download_abbrechen)

        aktion_layout.addWidget(self.start_button, 1)
        aktion_layout.addWidget(self.abbrechen_button)
        layout.addLayout(aktion_layout)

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
        self.thread.abgebrochen.connect(self.download_abgebrochen)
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

        self.abbrechen_button.setEnabled(not aktiv)

    def download_abbrechen(self):
        """Bricht einen laufenden Download kontrolliert ab."""
        if self.thread is not None and self.thread.isRunning():
            self.abbrechen_button.setEnabled(False)
            self.status.setText("Download wird abgebrochen (laufende Schritte werden beendet) ...")
            self.thread.abbrechen()

    def download_erfolgreich(self, ergebnis: DownloadErgebnis):
        self.balken.setValue(100)
        self.status.setText(ergebnis_meldung(ergebnis))

    def download_abgebrochen(self):
        self.status.setText("Download abgebrochen. Bereits gespeicherte Videos bleiben erhalten.")

    def download_fehler(self, meldung):
        self.status.setText("Download fehlgeschlagen.")
        QMessageBox.warning(self, "Downloadfehler", meldung)

    def download_beendet(self):
        self.eingaben_aktivieren(True)
        if self._schliessen_angefordert:
            self._schliessen_angefordert = False
            self.close()

    def closeEvent(self, ereignis):
        """Fragt beim Schließen während eines Downloads nach und wartet auf den Worker."""
        if self.thread is not None and self.thread.isRunning():
            antwort = QMessageBox.question(
                self,
                "Download abbrechen?",
                "Es läuft noch ein Download. Soll er abgebrochen und das Fenster "
                "geschlossen werden?\n"
                "(Während blockierender Netzwerk- oder FFmpeg-Schritte kann der "
                "Abbruch kurz verzögert greifen.)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if antwort == QMessageBox.StandardButton.Yes:
                self._schliessen_angefordert = True
                self.download_abbrechen()
            ereignis.ignore()
        else:
            ereignis.accept()
