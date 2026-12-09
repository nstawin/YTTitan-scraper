"""Tests for the download engine."""

from threading import Event

import pytest

from yttitan.downloader import (
    DownloadCancelledError,
    DownloadResult,
    download_media,
    is_playlist_url,
    is_video_url,
    is_youtube_url,
    result_message,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=123",
        "https://youtu.be/123",
        "https://www.youtube.com/playlist?list=123",
    ],
)
def test_valid_youtube_url(url):
    """YouTube URLs are accepted."""
    assert is_youtube_url(url)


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
def test_invalid_youtube_url(url):
    """Non-YouTube and malformed URLs are rejected."""
    assert not is_youtube_url(url)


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
def test_valid_video_url(url):
    """Specific single-video URLs are accepted in single-video mode."""
    assert is_video_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/watch?list=PL123",
        "https://www.youtube.com/@examplechannel",
        "https://www.youtube.com/@examplechannel/live",
        "https://www.youtube.com/channel/UC123456",
        "https://www.youtube.com/c/examplechannel",
        "https://www.youtube.com/user/examplechannel",
        "https://www.youtube.com/",
        "https://youtu.be/",
        "http://[::1",
    ],
)
def test_invalid_video_url(url):
    """Playlist, channel, and incomplete URLs are rejected in single-video mode."""
    assert not is_video_url(url)


def test_download_rejects_invalid_url(tmp_path):
    """Downloading an invalid URL raises a ValueError."""
    with pytest.raises(ValueError):
        download_media("https://example.com", tmp_path)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/@examplechannel",
    ],
)
def test_single_video_mode_rejects_playlist_and_channel(tmp_path, url):
    """Single-video mode rejects playlist and channel URLs."""
    with pytest.raises(ValueError, match="Einzelvideo-Modus"):
        download_media(url, tmp_path, playlist=False)


def test_download_options(tmp_path, monkeypatch):
    """Single-video and playlist modes pass the expected yt-dlp options."""
    captured_options = []

    class FakeDownloader:
        def __init__(self, settings):
            captured_options.append(settings)
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            target_file = tmp_path / "123_test.mp4"
            target_file.write_text("ok", encoding="utf-8")
            return {"id": "123", "filepath": str(target_file)}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    download_media("https://youtu.be/123", tmp_path)
    download_media("https://youtu.be/123?list=PL123", tmp_path, playlist=True)

    assert captured_options[0]["noplaylist"] is True
    assert captured_options[1]["noplaylist"] is False
    assert captured_options[0]["merge_output_format"] == "mp4"


def test_playlist_error_handling(tmp_path, monkeypatch):
    """Playlist downloads continue on single errors and raise on total failure."""
    captured_options = []

    class FakeDownloader:
        def __init__(self, settings):
            captured_options.append(settings)
            self._download_retcode = 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"entries": [None, None]}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    with pytest.raises(RuntimeError):
        download_media(
            "https://www.youtube.com/playlist?list=123",
            tmp_path,
            playlist=True,
        )

    assert captured_options[0]["ignoreerrors"] == "only_download"


def test_playlist_partial_success_with_skipped_video(tmp_path, monkeypatch):
    """Partial success in a playlist returns a result instead of raising."""
    existing_file = tmp_path / "1_vid1.mp4"
    existing_file.write_text("ok", encoding="utf-8")

    entries = [{"requested_downloads": [{"filepath": str(existing_file)}]} for _ in range(6)]
    entries.append(None)

    class FakeDownloader:
        def __init__(self, settings):
            self._download_retcode = 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"entries": entries}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    result = download_media(
        "https://www.youtube.com/playlist?list=123",
        tmp_path,
        playlist=True,
    )

    assert result == DownloadResult(successful=6, skipped=1, failed=0)
    assert result.partial_success
    assert not result.all_failed
    assert result_message(result) == "6 Videos verfügbar, 1 Video übersprungen."


def test_playlist_partial_success_with_failed_video(tmp_path, monkeypatch):
    """Failed entries without an existing target file are counted separately."""
    existing_file = tmp_path / "1_vid1.mp4"
    existing_file.write_text("ok", encoding="utf-8")
    missing_file = tmp_path / "2_vid2.mp4"

    class FakeDownloader:
        def __init__(self, settings):
            self._download_retcode = 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {
                "entries": [
                    {"requested_downloads": [{"filepath": str(existing_file)}]},
                    {"requested_downloads": [{"filepath": str(existing_file)}]},
                    {"requested_downloads": [{"filepath": str(missing_file)}]},
                ]
            }

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    result = download_media(
        "https://www.youtube.com/playlist?list=123",
        tmp_path,
        playlist=True,
    )

    assert result == DownloadResult(successful=2, skipped=0, failed=1)
    assert result.partial_success
    assert result_message(result) == "2 Videos verfügbar, 1 fehlgeschlagen."


def test_playlist_complete_success(tmp_path, monkeypatch):
    """A fully successful playlist download does not report partial success."""
    first_file = tmp_path / "1_a.mp4"
    second_file = tmp_path / "2_b.mp4"
    first_file.write_text("ok", encoding="utf-8")
    second_file.write_text("ok", encoding="utf-8")

    class FakeDownloader:
        def __init__(self, settings):
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {
                "entries": [
                    {"id": "a", "filepath": str(first_file)},
                    {"id": "b", "filepath": str(second_file)},
                ]
            }

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    result = download_media(
        "https://www.youtube.com/playlist?list=123",
        tmp_path,
        playlist=True,
    )

    assert result == DownloadResult(successful=2, skipped=0, failed=0)
    assert not result.partial_success
    assert result_message(result) == "Download erfolgreich abgeschlossen."


def test_result_message_all_failed():
    """Complete failure produces a failure message."""
    result = DownloadResult(successful=0, skipped=2, failed=0)
    assert result.all_failed
    assert result_message(result) == "Download fehlgeschlagen."


def test_download_cancelled_before_start(tmp_path):
    """A pre-set cancel event aborts immediately before starting."""
    cancel_event = Event()
    cancel_event.set()

    with pytest.raises(DownloadCancelledError):
        download_media(
            "https://youtu.be/123",
            tmp_path,
            cancel_event=cancel_event,
        )


def test_download_cancelled_in_progress_hook(tmp_path, monkeypatch):
    """Cancellation in the progress hook aborts cooperatively and preserves finished files."""
    cancel_event = Event()
    finished_file = tmp_path / "1_vid1.mp4"
    finished_file.write_text("done", encoding="utf-8")

    class FakeDownloader:
        def __init__(self, settings):
            self.hooks = settings["progress_hooks"]
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            cancel_event.set()
            for hook in self.hooks:
                hook({"status": "downloading", "downloaded_bytes": 10, "total_bytes": 100})
            return {"entries": []}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    with pytest.raises(DownloadCancelledError):
        download_media(
            "https://www.youtube.com/playlist?list=123",
            tmp_path,
            playlist=True,
            cancel_event=cancel_event,
        )

    assert finished_file.exists()


def test_single_video_existing_mp4_file_succeeds(tmp_path, monkeypatch):
    """An existing final MP4 file is counted as a confirmed download success."""
    target_file = tmp_path / "123_video.mp4"
    target_file.write_text("mp4-data", encoding="utf-8")

    class FakeDownloader:
        def __init__(self, settings):
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"id": "123", "requested_downloads": [{"filepath": str(target_file)}]}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    result = download_media("https://youtu.be/123", tmp_path)
    assert result == DownloadResult(successful=1, skipped=0, failed=0)


def test_single_video_missing_target_file_fails(tmp_path, monkeypatch):
    """A missing target file must not be counted as a successful download."""
    missing_file = tmp_path / "123_missing.mp4"

    class FakeDownloader:
        def __init__(self, settings):
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"id": "123", "requested_downloads": [{"filepath": str(missing_file)}]}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    with pytest.raises(RuntimeError):
        download_media("https://youtu.be/123", tmp_path)


@pytest.mark.parametrize(
    "entry",
    [
        {"id": "123"},
        {"id": "123", "requested_downloads": [{}]},
        {"id": "123", "filepath": ""},
    ],
)
def test_entry_without_filepath_fails(tmp_path, monkeypatch, entry):
    """Entries containing only an ID or lacking file paths must fail."""

    class FakeDownloader:
        def __init__(self, settings):
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return entry

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    with pytest.raises(RuntimeError):
        download_media("https://youtu.be/123", tmp_path)


def test_already_existing_video_counted_as_successful(tmp_path, monkeypatch):
    """An already existing video file on disk is recognized via its filepath."""
    existing_file = tmp_path / "123_already_there.mp4"
    existing_file.write_text("existing-mp4", encoding="utf-8")

    class FakeDownloader:
        def __init__(self, settings):
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"id": "123", "filepath": str(existing_file)}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    result = download_media("https://youtu.be/123", tmp_path)
    assert result == DownloadResult(successful=1, skipped=0, failed=0)


def test_remuxed_mp4_after_removed_temp_webm_succeeds(tmp_path, monkeypatch):
    """Removed temporary WebM files do not cause failure when the final MP4 exists."""
    temp_webm = tmp_path / "123_video.webm"
    final_mp4 = tmp_path / "123_video.mp4"
    final_mp4.write_text("remuxed-mp4", encoding="utf-8")

    class FakeDownloader:
        def __init__(self, settings):
            self._download_retcode = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"id": "123", "requested_downloads": [{"filepath": str(temp_webm)}]}

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    result = download_media("https://youtu.be/123", tmp_path)
    assert result == DownloadResult(successful=1, skipped=0, failed=0)


def test_playlist_partial_success_mixed_outcomes(tmp_path, monkeypatch):
    """Playlist with existing MP4, remuxed MP4, missing file, ID-only entry, and None."""
    existing_mp4 = tmp_path / "1_first.mp4"
    existing_mp4.write_text("ok", encoding="utf-8")
    remuxed_mp4 = tmp_path / "2_second.mp4"
    remuxed_mp4.write_text("ok", encoding="utf-8")
    temp_webm = tmp_path / "2_second.webm"
    missing_mp4 = tmp_path / "3_third.mp4"

    class FakeDownloader:
        def __init__(self, settings):
            self._download_retcode = 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {
                "entries": [
                    {"id": "first", "filepath": str(existing_mp4)},
                    {"id": "second", "requested_downloads": [{"filepath": str(temp_webm)}]},
                    {"id": "third", "requested_downloads": [{"filepath": str(missing_mp4)}]},
                    {"id": "fourth"},
                    None,
                ]
            }

    monkeypatch.setattr("yttitan.downloader.yt_dlp.YoutubeDL", FakeDownloader)

    result = download_media(
        "https://www.youtube.com/playlist?list=123",
        tmp_path,
        playlist=True,
    )

    assert result == DownloadResult(successful=2, skipped=1, failed=2)
    assert result.partial_success
    assert result_message(result) == "2 Videos verfügbar, 1 Video übersprungen, 2 fehlgeschlagen."


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/playlist?list=PL123",
        "https://m.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/watch?v=123&list=PL456",
        "https://youtu.be/123?list=PL456",
        "https://www.youtube.com/shorts/abc123?list=PL456",
    ],
)
def test_valid_playlist_url(url):
    """Pure playlist URLs and video URLs with a list parameter are accepted."""
    assert is_playlist_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/@examplechannel",
        "https://www.youtube.com/@examplechannel/playlists",
        "https://www.youtube.com/@examplechannel?list=PL123",
        "https://www.youtube.com/channel/UC123456",
        "https://www.youtube.com/c/examplechannel",
        "https://www.youtube.com/user/examplechannel",
        "https://www.youtube.com/",
        "https://youtu.be/",
        "https://www.youtube.com/watch?v=123",
        "https://youtu.be/123",
        "https://www.youtube.com/playlist",
        "https://www.youtube.com/playlist?list=",
        "http://[::1",
        "https://example.com/playlist?list=PL123",
    ],
)
def test_invalid_playlist_url(url):
    """Channel, homepage, single-video, and malformed URLs are rejected in playlist mode."""
    assert not is_playlist_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/@examplechannel",
        "https://www.youtube.com/channel/UC123456",
        "https://www.youtube.com/",
        "https://www.youtube.com/watch?v=123",
    ],
)
def test_playlist_mode_rejects_disallowed_urls(tmp_path, url):
    """Playlist mode rejects channel, homepage, and plain single-video URLs."""
    with pytest.raises(ValueError, match="Playlist-Modus"):
        download_media(url, tmp_path, playlist=True)
