"""Download engine for YouTube videos and playlists."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from urllib.parse import parse_qs, urlparse

import yt_dlp
from yt_dlp.utils import DownloadCancelled

YOUTUBE_HOSTS = (
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
)


class DownloadCancelledError(Exception):
    """Raised when an active download is cancelled gracefully."""


@dataclass
class DownloadResult:
    """Summary of a completed download."""

    successful: int = 0
    skipped: int = 0
    failed: int = 0

    @property
    def partial_success(self) -> bool:
        """Return True if at least one video succeeded and others were skipped or failed."""
        return self.successful > 0 and (self.skipped > 0 or self.failed > 0)

    @property
    def all_failed(self) -> bool:
        """Return True if no video was saved or found."""
        return self.successful == 0


def _parse_url(url: str):
    """Parse a URL safely or return None on invalid syntax."""
    if not isinstance(url, str):
        return None

    cleaned = url.strip()
    if not cleaned:
        return None

    try:
        return urlparse(cleaned)
    except ValueError:
        return None


def is_youtube_url(url: str) -> bool:
    """Check whether the given string is a valid YouTube URL."""
    parsed = _parse_url(url)
    if parsed is None:
        return False

    return parsed.scheme in ("http", "https") and parsed.hostname in YOUTUBE_HOSTS


def is_video_url(url: str) -> bool:
    """Check whether the given URL points to a specific single video."""
    parsed = _parse_url(url)
    if parsed is None or not is_youtube_url(url):
        return False

    path_parts = [part for part in parsed.path.split("/") if part]

    if parsed.hostname == "youtu.be":
        return len(path_parts) == 1

    if path_parts == ["watch"]:
        video_ids = parse_qs(parsed.query).get("v", [])
        return any(video_id.strip() for video_id in video_ids)

    if len(path_parts) == 2 and path_parts[0] in ("shorts", "live"):
        return bool(path_parts[1].strip())

    return False


def is_playlist_url(url: str) -> bool:
    """Check whether the given URL points to a playlist or a video with a list parameter."""
    parsed = _parse_url(url)
    if parsed is None or not is_youtube_url(url):
        return False

    list_ids = parse_qs(parsed.query).get("list", [])
    has_list = any(list_id.strip() for list_id in list_ids)
    if not has_list:
        return False

    path_parts = [part for part in parsed.path.split("/") if part]
    if parsed.hostname != "youtu.be" and path_parts == ["playlist"]:
        return True

    return is_video_url(url)


def _target_file_exists(path: Path) -> bool:
    """Return True if the target file or its remuxed MP4 output exists."""
    if path.is_file():
        return True
    if path.suffix.lower() != ".mp4":
        return path.with_suffix(".mp4").is_file()
    return False


def _entry_exists(entry: dict) -> bool:
    """Check whether a downloaded or already existing target file is present."""
    downloads = entry.get("requested_downloads")
    if isinstance(downloads, list) and downloads:
        paths = [
            item.get("filepath")
            for item in downloads
            if isinstance(item, dict) and item.get("filepath")
        ]
        if paths and all(_target_file_exists(Path(path)) for path in paths):
            return True

    filepath = entry.get("filepath")
    if isinstance(filepath, str) and filepath.strip():
        return _target_file_exists(Path(filepath))

    return False


def _evaluate_result(info: dict | None, status: int, playlist: bool) -> DownloadResult:
    """Convert yt-dlp metadata into a DownloadResult summary."""
    result = DownloadResult()

    if info is None:
        if playlist:
            result.skipped = 1
        else:
            result.failed = 1
        return result

    if "entries" in info and isinstance(info["entries"], list):
        for entry in info["entries"]:
            if entry is None:
                result.skipped += 1
            elif isinstance(entry, dict) and _entry_exists(entry):
                result.successful += 1
            else:
                result.failed += 1
    elif isinstance(info, dict) and _entry_exists(info):
        result.successful = 1
    else:
        result.failed = 1

    if status != 0 and result.skipped == 0 and result.failed == 0:
        result.failed = 1

    return result


def result_message(result: DownloadResult) -> str:
    """Build a user-facing German status message for a download result."""
    if result.all_failed:
        return "Download fehlgeschlagen."

    if not result.partial_success:
        return "Download erfolgreich abgeschlossen."

    def _video_count_text(count: int) -> str:
        return "1 Video" if count == 1 else f"{count} Videos"

    parts = [f"{_video_count_text(result.successful)} verfügbar"]
    if result.skipped > 0:
        parts.append(f"{_video_count_text(result.skipped)} übersprungen")
    if result.failed > 0:
        parts.append(f"{result.failed} fehlgeschlagen")

    return ", ".join(parts) + "."


def download_media(
    url: str,
    destination: Path,
    playlist: bool = False,
    progress: Callable | None = None,
    cancel_event: Event | None = None,
) -> DownloadResult:
    """Download a single video or a playlist.

    Cancellation is handled cooperatively via cancel_event and the yt-dlp
    progress hook. During blocking network calls or active FFmpeg processing,
    cancellation may take effect with a slight delay.
    """
    if not is_youtube_url(url):
        raise ValueError("Ungültige YouTube-Adresse.")

    if not playlist and not is_video_url(url):
        raise ValueError(
            "Im Einzelvideo-Modus werden nur konkrete Video-Adressen unterstützt "
            "(keine Playlist- oder Kanal-Adressen)."
        )

    if playlist and not is_playlist_url(url):
        raise ValueError(
            "Im Playlist-Modus werden nur gültige Playlist-Adressen oder "
            "Video-Adressen mit Playlist-Parameter unterstützt."
        )

    if cancel_event is not None and cancel_event.is_set():
        raise DownloadCancelledError("Download abgebrochen.")

    destination = Path(destination).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)

    filename_template = (
        "%(playlist_index|1)s_%(id)s_%(title)s.%(ext)s" if playlist else "%(id)s_%(title)s.%(ext)s"
    )

    def _progress_hook(data: dict) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelledError("Download abgebrochen.")
        if progress is not None:
            progress(data)

    options = {
        "format": "bv[vcodec^=avc1]+ba[acodec^=mp4a]/b[ext=mp4]/bv+ba/b",
        "merge_output_format": "mp4",
        "postprocessors": [
            {
                "key": "FFmpegVideoRemuxer",
                "preferedformat": "mp4",
            }
        ],
        "outtmpl": str(destination / filename_template),
        "noplaylist": not playlist,
        "js_runtimes": {"node": {}},
        "ignoreerrors": "only_download" if playlist else False,
        "continuedl": True,
        "overwrites": False,
        "progress_hooks": [_progress_hook] if (progress or cancel_event is not None) else [],
    }

    with yt_dlp.YoutubeDL(options) as downloader:
        try:
            info = downloader.extract_info(url.strip(), download=True)
        except DownloadCancelled as exc:
            raise DownloadCancelledError("Download abgebrochen.") from exc

        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelledError("Download abgebrochen.")

        status = getattr(downloader, "_download_retcode", 0)
        result = _evaluate_result(info, status, playlist)

        if result.all_failed:
            raise RuntimeError(
                "Download mit Fehlern beendet. Bereits gespeicherte Videos bleiben erhalten."
            )

        return result
