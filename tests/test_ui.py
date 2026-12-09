"""Tests for graceful download cancellation in the UI."""

import os
from threading import Event

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from yttitan.downloader import DownloadCancelledError
from yttitan.ui import MainWindow


def _app():
    return QApplication.instance() or QApplication([])


def test_ui_cancel_re_enables_controls(tmp_path, monkeypatch):
    """After cancellation, status and controls are cleanly reset."""
    _app()
    started = Event()

    def fake_download_media(url, destination, playlist=False, progress=None, cancel_event=None):
        started.set()
        cancel_event.wait(timeout=2)
        raise DownloadCancelledError("Download abgebrochen.")

    monkeypatch.setattr("yttitan.ui.download_media", fake_download_media)
    monkeypatch.setattr("yttitan.ui.shutil.which", lambda _: "/usr/bin/ffmpeg")
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("No warning dialog expected")),
    )

    window = MainWindow()
    window.url_input.setText("https://youtu.be/123")
    window.destination_input.setText(str(tmp_path))

    window.start_download()
    assert started.wait(timeout=2)
    assert not window.start_button.isEnabled()
    assert window.cancel_button.isEnabled()

    loop = QEventLoop()
    window.thread.finished.connect(loop.quit)
    QTimer.singleShot(2000, loop.quit)

    window.cancel_button.click()
    loop.exec()

    assert not window.thread.isRunning()
    assert window.start_button.isEnabled()
    assert not window.cancel_button.isEnabled()
    assert "abgebrochen" in window.status_label.text().lower()
    window.close()


def test_close_event_waits_for_worker_on_cancel(tmp_path, monkeypatch):
    """Closing the window waits for the worker thread to finish cancelling."""
    _app()
    started = Event()

    def fake_download_media(url, destination, playlist=False, progress=None, cancel_event=None):
        started.set()
        cancel_event.wait(timeout=2)
        raise DownloadCancelledError("Download abgebrochen.")

    monkeypatch.setattr("yttitan.ui.download_media", fake_download_media)
    monkeypatch.setattr("yttitan.ui.shutil.which", lambda _: "/usr/bin/ffmpeg")
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )

    window = MainWindow()
    window.show()
    window.url_input.setText("https://youtu.be/123")
    window.destination_input.setText(str(tmp_path))

    window.start_download()
    assert started.wait(timeout=2)

    loop = QEventLoop()
    window.thread.finished.connect(loop.quit)
    QTimer.singleShot(2000, loop.quit)

    event = QCloseEvent()
    window.closeEvent(event)

    assert not event.isAccepted()
    assert window._close_requested

    loop.exec()
    QApplication.processEvents()

    assert not window.thread.isRunning()
    assert not window.isVisible()


def test_ui_playlist_mode_rejects_channel_url(tmp_path, monkeypatch):
    """Playlist mode in the UI rejects channel URLs with a warning dialog."""
    _app()
    warnings = []

    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda parent, title, text: warnings.append((title, text)),
    )

    window = MainWindow()
    window.playlist_radio.setChecked(True)
    window.url_input.setText("https://www.youtube.com/@examplechannel")
    window.destination_input.setText(str(tmp_path))

    window.start_download()

    assert len(warnings) == 1
    assert "Playlist" in warnings[0][0]
    assert window.thread is None
    window.close()
