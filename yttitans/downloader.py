"""Download-Engine für YouTube-Videos und Playlisten."""

from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp


def url_gueltig(url: str) -> bool:
    """Prüft, ob eine gültige YouTube-Adresse vorliegt."""
    adresse = urlparse(url.strip())

    return adresse.scheme in ("http", "https") and adresse.hostname in (
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
    )


def herunterladen(
    url: str,
    ziel: Path,
    playlist: bool = False,
    fortschritt: Callable | None = None,
) -> None:
    """Lädt ein Einzelvideo oder eine Playlist herunter."""
    if not url_gueltig(url):
        raise ValueError("Ungültige YouTube-Adresse.")

    ziel = Path(ziel).expanduser().resolve()
    ziel.mkdir(parents=True, exist_ok=True)

    dateiname = (
        "%(playlist_index|1)s_%(id)s_%(title)s.%(ext)s" if playlist else "%(id)s_%(title)s.%(ext)s"
    )

    optionen = {
        "format": "bv[vcodec^=avc1]+ba[acodec^=mp4a]/b[ext=mp4]/bv+ba/b",
        "merge_output_format": "mp4",
        "postprocessors": [
            {
                "key": "FFmpegVideoRemuxer",
                "preferedformat": "mp4",
            }
        ],
        "outtmpl": str(ziel / dateiname),
        "noplaylist": not playlist,
        "js_runtimes": {"node": {}},
        "ignoreerrors": "only_download" if playlist else False,
        "continuedl": True,
        "overwrites": False,
        "progress_hooks": [fortschritt] if fortschritt else [],
    }

    with yt_dlp.YoutubeDL(optionen) as downloader:
        status = downloader.download([url.strip()])

        if status != 0:
            raise RuntimeError(
                "Download mit Fehlern beendet. Bereits gespeicherte Videos bleiben erhalten."
            )
