"""Graphical user interface for YTTitan."""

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
    DownloadCancelledError,
    DownloadResult,
    download_media,
    is_playlist_url,
    is_video_url,
    is_youtube_url,
    result_message,
)


class DownloadThread(QThread):
    """Execute a download in a background thread."""

    progress = Signal(int)
    status = Signal(str)
    succeeded = Signal(object)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, url, destination, playlist):
        super().__init__()
        self.url = url
        self.destination = destination
        self.playlist = playlist
        self._cancel_event = Event()

    def cancel(self):
        """Request cooperative cancellation of the active download."""
        self._cancel_event.set()

    def update_progress(self, data):
        """Emit progress updates or raise if cancellation was requested."""
        if self._cancel_event.is_set():
            raise DownloadCancelledError("Download abgebrochen.")

        if data.get("status") == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            downloaded = data.get("downloaded_bytes", 0)

            if total:
                self.progress.emit(min(100, int(downloaded / total * 100)))

            self.status.emit("Video wird heruntergeladen ...")

        elif data.get("status") == "finished":
            self.status.emit("Datei wird verarbeitet ...")

    def run(self):
        try:
            result = download_media(
                self.url,
                self.destination,
                self.playlist,
                self.update_progress,
                cancel_event=self._cancel_event,
            )
        except DownloadCancelledError:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))
        else:
            if self._cancel_event.is_set():
                self.cancelled.emit()
            else:
                self.succeeded.emit(result)


class MainWindow(QWidget):
    """Main application window."""

    def __init__(self):
        super().__init__()
        self.thread = None
        self._close_requested = False

        self.setWindowTitle(f"YTTitan – v{__version__}")
        self.setMinimumSize(550, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(14)

        title_label = QLabel("YTTitan")
        title_label.setObjectName("title")
        layout.addWidget(title_label)

        subtitle_label = QLabel("Video- und Playlist-Downloader")
        subtitle_label.setObjectName("subtitle")
        layout.addWidget(subtitle_label)

        layout.addSpacing(12)
        layout.addWidget(QLabel("YouTube-Adresse"))

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://www.youtube.com/...")
        layout.addWidget(self.url_input)

        mode_layout = QHBoxLayout()

        self.single_video_radio = QRadioButton("Einzelvideo")
        self.single_video_radio.setChecked(True)

        self.playlist_radio = QRadioButton("Playlist")

        mode_layout.addWidget(self.single_video_radio)
        mode_layout.addWidget(self.playlist_radio)
        layout.addLayout(mode_layout)

        layout.addWidget(QLabel("Speicherort"))

        folder_layout = QHBoxLayout()

        self.destination_input = QLineEdit(str(Path.home() / "Downloads" / "YTTitan"))

        self.browse_button = QPushButton("Auswählen")
        self.browse_button.clicked.connect(self.select_directory)

        folder_layout.addWidget(self.destination_input)
        folder_layout.addWidget(self.browse_button)

        layout.addLayout(folder_layout)

        action_layout = QHBoxLayout()

        self.start_button = QPushButton("Download starten")
        self.start_button.setObjectName("start")
        self.start_button.clicked.connect(self.start_download)

        self.cancel_button = QPushButton("Abbrechen")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_download)

        action_layout.addWidget(self.start_button, 1)
        action_layout.addWidget(self.cancel_button)
        layout.addLayout(action_layout)

        layout.addSpacing(12)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("Bereit zum Download")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        layout.addStretch()

        version_label = QLabel(f"MP4 | Version {__version__}")
        version_label.setObjectName("subtitle")
        layout.addWidget(version_label)

        self.setStyleSheet("""
            QWidget {
                background-color: #111827;
                color: #e5e7eb;
                font-size: 14px;
            }
            QLabel#title {
                font-size: 32px;
                font-weight: bold;
                color: white;
            }
            QLabel#subtitle {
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

    def select_directory(self):
        """Open a directory chooser dialog."""
        directory = QFileDialog.getExistingDirectory(
            self,
            "Speicherort auswählen",
            str(Path.home()),
        )

        if directory:
            self.destination_input.setText(directory)

    def start_download(self):
        """Validate user input and start the background download."""
        url = self.url_input.text().strip()

        if not is_youtube_url(url):
            QMessageBox.warning(
                self,
                "Ungültige Adresse",
                "Bitte eine gültige YouTube-Adresse eingeben.",
            )
            return

        if not self.playlist_radio.isChecked() and not is_video_url(url):
            QMessageBox.warning(
                self,
                "Ungültige Einzelvideo-Adresse",
                "Im Einzelvideo-Modus bitte eine konkrete Video-Adresse eingeben "
                "(keine Playlist- oder Kanal-Adresse).",
            )
            return

        if self.playlist_radio.isChecked() and not is_playlist_url(url):
            QMessageBox.warning(
                self,
                "Ungültige Playlist-Adresse",
                "Im Playlist-Modus bitte eine gültige Playlist-Adresse oder eine "
                "Video-Adresse mit Playlist-Parameter eingeben (keine Kanal- oder "
                "reine Einzelvideo-Adresse).",
            )
            return

        if not self.destination_input.text().strip():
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

        self.progress_bar.setValue(0)
        self.status_label.setText("Download wird vorbereitet ...")
        self.set_inputs_enabled(False)

        self.thread = DownloadThread(
            url,
            Path(self.destination_input.text().strip()),
            self.playlist_radio.isChecked(),
        )

        self.thread.progress.connect(self.progress_bar.setValue)
        self.thread.status.connect(self.status_label.setText)
        self.thread.succeeded.connect(self.on_download_succeeded)
        self.thread.cancelled.connect(self.on_download_cancelled)
        self.thread.failed.connect(self.on_download_failed)
        self.thread.finished.connect(self.on_download_finished)
        self.thread.start()

    def set_inputs_enabled(self, enabled: bool):
        """Enable or disable input controls depending on download state."""
        for widget in (
            self.url_input,
            self.destination_input,
            self.single_video_radio,
            self.playlist_radio,
            self.browse_button,
            self.start_button,
        ):
            widget.setEnabled(enabled)

        self.cancel_button.setEnabled(not enabled)

    def cancel_download(self):
        """Cancel an active download gracefully."""
        if self.thread is not None and self.thread.isRunning():
            self.cancel_button.setEnabled(False)
            self.status_label.setText(
                "Download wird abgebrochen (laufende Schritte werden beendet) ..."
            )
            self.thread.cancel()

    def on_download_succeeded(self, result: DownloadResult):
        self.progress_bar.setValue(100)
        self.status_label.setText(result_message(result))

    def on_download_cancelled(self):
        self.status_label.setText(
            "Download abgebrochen. Bereits gespeicherte Videos bleiben erhalten."
        )

    def on_download_failed(self, message: str):
        self.status_label.setText("Download fehlgeschlagen.")
        QMessageBox.warning(self, "Downloadfehler", message)

    def on_download_finished(self):
        self.set_inputs_enabled(True)
        if self._close_requested:
            self._close_requested = False
            self.close()

    def closeEvent(self, event):
        """Prompt before closing during an active download and wait for the worker."""
        if self.thread is not None and self.thread.isRunning():
            reply = QMessageBox.question(
                self,
                "Download abbrechen?",
                "Es läuft noch ein Download. Soll er abgebrochen und das Fenster "
                "geschlossen werden?\n"
                "(Während blockierender Netzwerk- oder FFmpeg-Schritte kann der "
                "Abbruch kurz verzögert greifen.)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._close_requested = True
                self.cancel_download()
            event.ignore()
        else:
            event.accept()
