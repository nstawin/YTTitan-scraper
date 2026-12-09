"""Tests für den kontrollierten Download-Abbruch in der Oberfläche."""

import os
from threading import Event

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from yttitan.downloader import DownloadAbgebrochenError
from yttitan.ui import Hauptfenster


def _app():
    return QApplication.instance() or QApplication([])


def test_ui_abbruch_aktiviert_bedienelemente(tmp_path, monkeypatch):
    """Nach einem Abbruch werden Status und Bedienelemente sauber zurückgesetzt."""
    _app()
    gestartet = Event()

    def fake_herunterladen(url, ziel, playlist=False, fortschritt=None, abbrechen=None):
        gestartet.set()
        abbrechen.wait(timeout=2)
        raise DownloadAbgebrochenError("Download abgebrochen.")

    monkeypatch.setattr("yttitan.ui.herunterladen", fake_herunterladen)
    monkeypatch.setattr("yttitan.ui.shutil.which", lambda _: "/usr/bin/ffmpeg")
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("Kein Fehlerdialog erwartet")),
    )

    fenster = Hauptfenster()
    fenster.url.setText("https://youtu.be/123")
    fenster.ziel.setText(str(tmp_path))

    fenster.download_starten()
    assert gestartet.wait(timeout=2)
    assert not fenster.start_button.isEnabled()
    assert fenster.abbrechen_button.isEnabled()

    schleife = QEventLoop()
    fenster.thread.finished.connect(schleife.quit)
    QTimer.singleShot(2000, schleife.quit)

    fenster.abbrechen_button.click()
    schleife.exec()

    assert not fenster.thread.isRunning()
    assert fenster.start_button.isEnabled()
    assert not fenster.abbrechen_button.isEnabled()
    assert "abgebrochen" in fenster.status.text().lower()
    fenster.close()


def test_close_event_wartet_auf_worker_beim_abbruch(tmp_path, monkeypatch):
    """Das Fenster schließt erst nach dem kontrollierten Ende des Workers."""
    _app()
    gestartet = Event()

    def fake_herunterladen(url, ziel, playlist=False, fortschritt=None, abbrechen=None):
        gestartet.set()
        abbrechen.wait(timeout=2)
        raise DownloadAbgebrochenError("Download abgebrochen.")

    monkeypatch.setattr("yttitan.ui.herunterladen", fake_herunterladen)
    monkeypatch.setattr("yttitan.ui.shutil.which", lambda _: "/usr/bin/ffmpeg")
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )

    fenster = Hauptfenster()
    fenster.show()
    fenster.url.setText("https://youtu.be/123")
    fenster.ziel.setText(str(tmp_path))

    fenster.download_starten()
    assert gestartet.wait(timeout=2)

    schleife = QEventLoop()
    fenster.thread.finished.connect(schleife.quit)
    QTimer.singleShot(2000, schleife.quit)

    ereignis = QCloseEvent()
    fenster.closeEvent(ereignis)

    assert not ereignis.isAccepted()
    assert fenster._schliessen_angefordert

    schleife.exec()
    QApplication.processEvents()

    assert not fenster.thread.isRunning()
    assert not fenster.isVisible()
