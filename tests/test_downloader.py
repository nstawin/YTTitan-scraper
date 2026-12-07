"""Tests für die Download-Engine."""

import pytest

from yttitans.downloader import herunterladen, url_gueltig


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
    ],
)
def test_ungueltige_url(url):
    """Fremde und ungültige Adressen werden abgelehnt."""
    assert not url_gueltig(url)


def test_download_ungueltige_url(tmp_path):
    """Ein Download mit ungültiger Adresse wird verhindert."""
    with pytest.raises(ValueError):
        herunterladen("https://example.com", tmp_path)


def test_download_optionen(tmp_path, monkeypatch):
    """Einzelvideos und Playlisten erhalten die passenden Optionen."""
    optionen = []

    class TestDownloader:
        def __init__(self, einstellungen):
            optionen.append(einstellungen)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def download(self, urls):
            return 0

    monkeypatch.setattr(
        "yttitans.downloader.yt_dlp.YoutubeDL",
        TestDownloader,
    )

    url = "https://youtu.be/123"

    herunterladen(url, tmp_path)
    herunterladen(url, tmp_path, playlist=True)

    assert optionen[0]["noplaylist"] is True
    assert optionen[1]["noplaylist"] is False
    assert optionen[0]["merge_output_format"] == "mp4"


def test_playlist_fehlerbehandlung(tmp_path, monkeypatch):
    """Playlist-Downloads sollen bei einzelnen Fehlern fortfahren."""
    optionen = []

    class TestDownloader:
        def __init__(self, einstellungen):
            optionen.append(einstellungen)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def download(self, urls):
            return 1

    monkeypatch.setattr(
        "yttitans.downloader.yt_dlp.YoutubeDL",
        TestDownloader,
    )

    with pytest.raises(RuntimeError):
        herunterladen(
            "https://www.youtube.com/playlist?list=123",
            tmp_path,
            playlist=True,
        )

    assert optionen[0]["ignoreerrors"] == "only_download"
