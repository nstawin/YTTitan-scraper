"""Tests für die Download-Engine."""

from threading import Event

import pytest

from yttitan.downloader import (
    DownloadAbgebrochenError,
    DownloadErgebnis,
    einzelvideo_url_gueltig,
    ergebnis_meldung,
    herunterladen,
    url_gueltig,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=123",
        "https://youtu.be/123",
        "https://www.youtube.com/playlist?list=123",
    ],
)
def test_gueltige_url(url):
    """YouTube-Adressen werden akzeptiert."""
    assert url_gueltig(url)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://example.com",
        "https://youtube.com.example.com",
        "ftp://youtube.com",
        "http://[::1",
    ],
)
def test_ungueltige_url(url):
    """Fremde und ungültige Adressen werden abgelehnt."""
    assert not url_gueltig(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=123",
        "https://www.youtube.com/watch?v=123&list=PL456",
        "https://m.youtube.com/watch?v=123",
        "https://youtu.be/123",
        "https://youtu.be/123?list=PL456",
        "https://www.youtube.com/shorts/abc123",
        "https://www.youtube.com/live/xyz789",
    ],
)
def test_gueltige_einzelvideo_url(url):
    """Konkrete Einzelvideo-Adressen werden im Einzelvideo-Modus akzeptiert."""
    assert einzelvideo_url_gueltig(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/watch?list=PL123",
        "https://www.youtube.com/@beispielkanal",
        "https://www.youtube.com/@beispielkanal/live",
        "https://www.youtube.com/channel/UC123456",
        "https://www.youtube.com/c/beispielkanal",
        "https://www.youtube.com/user/beispielkanal",
        "https://www.youtube.com/",
        "https://youtu.be/",
        "http://[::1",
    ],
)
def test_ungueltige_einzelvideo_url(url):
    """Playlist-, Kanal- und unvollständige Adressen werden im Einzelvideo-Modus abgelehnt."""
    assert not einzelvideo_url_gueltig(url)


def test_download_ungueltige_url(tmp_path):
    """Ein Download mit ungültiger Adresse wird verhindert."""
    with pytest.raises(ValueError):
        herunterladen("https://example.com", tmp_path)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/@beispielkanal",
    ],
)
def test_einzelvideo_download_lehnt_playlist_und_kanal_ab(tmp_path, url):
    """Im Einzelvideo-Modus werden Playlist- und Kanal-Adressen abgelehnt."""
    with pytest.raises(ValueError, match="Einzelvideo-Modus"):
        herunterladen(url, tmp_path, playlist=False)


def test_download_optionen(tmp_path, monkeypatch):
    """Einzelvideos und Playlisten erhalten die passenden Optionen."""
    optionen = []

    class TestDownloader:
        def __init__(self, einstellungen):
            optionen.append(einstellungen)
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"id": "123"}

    monkeypatch.setattr(
        "yttitan.downloader.yt_dlp.YoutubeDL",
        TestDownloader,
    )

    url = "https://youtu.be/123"

    herunterladen(url, tmp_path)
    herunterladen(url, tmp_path, playlist=True)

    assert optionen[0]["noplaylist"] is True
    assert optionen[1]["noplaylist"] is False
    assert optionen[0]["merge_output_format"] == "mp4"


def test_playlist_fehlerbehandlung(tmp_path, monkeypatch):
    """Playlist-Downloads sollen bei einzelnen Fehlern fortfahren und Totalausfall melden."""
    optionen = []

    class TestDownloader:
        def __init__(self, einstellungen):
            optionen.append(einstellungen)
            self._download_retcode = 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"entries": [None, None]}

    monkeypatch.setattr(
        "yttitan.downloader.yt_dlp.YoutubeDL",
        TestDownloader,
    )

    with pytest.raises(RuntimeError):
        herunterladen(
            "https://www.youtube.com/playlist?list=123",
            tmp_path,
            playlist=True,
        )

    assert optionen[0]["ignoreerrors"] == "only_download"


def test_playlist_teilerfolg_mit_uebersprungenem_video(tmp_path, monkeypatch):
    """Teilerfolg bei Playlist-Download liefert Ergebnis statt Fehler."""
    vorhandene_datei = tmp_path / "1_vid1.mp4"
    vorhandene_datei.write_text("ok", encoding="utf-8")

    eintraege = [{"requested_downloads": [{"filepath": str(vorhandene_datei)}]} for _ in range(6)]
    eintraege.append(None)

    class TestDownloader:
        def __init__(self, einstellungen):
            self._download_retcode = 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"entries": eintraege}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", TestDownloader)

    ergebnis = herunterladen(
        "https://www.youtube.com/playlist?list=123",
        tmp_path,
        playlist=True,
    )

    assert ergebnis == DownloadErgebnis(erfolgreich=6, uebersprungen=1, fehlgeschlagen=0)
    assert ergebnis.teilerfolg
    assert not ergebnis.vollstaendig_fehlgeschlagen
    assert ergebnis_meldung(ergebnis) == "6 Videos verfügbar, 1 Video übersprungen."


def test_playlist_teilerfolg_mit_fehlgeschlagenem_video(tmp_path, monkeypatch):
    """Fehlgeschlagene Einträge ohne Zieldatei werden separat erfasst."""
    vorhandene_datei = tmp_path / "1_vid1.mp4"
    vorhandene_datei.write_text("ok", encoding="utf-8")
    fehlende_datei = tmp_path / "2_vid2.mp4"

    class TestDownloader:
        def __init__(self, einstellungen):
            self._download_retcode = 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {
                "entries": [
                    {"requested_downloads": [{"filepath": str(vorhandene_datei)}]},
                    {"requested_downloads": [{"filepath": str(vorhandene_datei)}]},
                    {"requested_downloads": [{"filepath": str(fehlende_datei)}]},
                ]
            }

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", TestDownloader)

    ergebnis = herunterladen(
        "https://www.youtube.com/playlist?list=123",
        tmp_path,
        playlist=True,
    )

    assert ergebnis == DownloadErgebnis(erfolgreich=2, uebersprungen=0, fehlgeschlagen=1)
    assert ergebnis.teilerfolg
    assert ergebnis_meldung(ergebnis) == "2 Videos verfügbar, 1 fehlgeschlagen."


def test_playlist_vollstaendiger_erfolg(tmp_path, monkeypatch):
    """Ein vollständiger Playlist-Download meldet keinen Teilerfolg."""

    class TestDownloader:
        def __init__(self, einstellungen):
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"entries": [{"id": "a"}, {"id": "b"}]}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", TestDownloader)

    ergebnis = herunterladen(
        "https://www.youtube.com/playlist?list=123",
        tmp_path,
        playlist=True,
    )

    assert ergebnis == DownloadErgebnis(erfolgreich=2, uebersprungen=0, fehlgeschlagen=0)
    assert not ergebnis.teilerfolg
    assert ergebnis_meldung(ergebnis) == "Download erfolgreich abgeschlossen."


def test_ergebnis_meldung_vollstaendiger_fehlschlag():
    """Ein vollständiger Fehlschlag gibt keine Erfolgsmeldung aus."""
    ergebnis = DownloadErgebnis(erfolgreich=0, uebersprungen=2, fehlgeschlagen=0)
    assert ergebnis.vollstaendig_fehlgeschlagen
    assert ergebnis_meldung(ergebnis) == "Download fehlgeschlagen."


def test_download_abbruch_vor_start(tmp_path):
    """Ein gesetztes Abbruch-Event beendet den Download sofort vor dem Start."""
    abbruch = Event()
    abbruch.set()

    with pytest.raises(DownloadAbgebrochenError):
        herunterladen(
            "https://youtu.be/123",
            tmp_path,
            abbrechen=abbruch,
        )


def test_download_abbruch_im_fortschritt(tmp_path, monkeypatch):
    """Ein Abbruch im Fortschritts-Hook bricht kooperativ ab und erhält fertige Dateien."""
    abbruch = Event()
    fertige_datei = tmp_path / "1_vid1.mp4"
    fertige_datei.write_text("fertig", encoding="utf-8")

    class TestDownloader:
        def __init__(self, einstellungen):
            self.hooks = einstellungen["progress_hooks"]
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            abbruch.set()
            for hook in self.hooks:
                hook({"status": "downloading", "downloaded_bytes": 10, "total_bytes": 100})
            return {"entries": []}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", TestDownloader)

    with pytest.raises(DownloadAbgebrochenError):
        herunterladen(
            "https://www.youtube.com/playlist?list=123",
            tmp_path,
            playlist=True,
            abbrechen=abbruch,
        )

    assert fertige_datei.exists()
