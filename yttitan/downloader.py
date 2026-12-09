"""Download-Engine für YouTube-Videos und Playlisten."""

from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yt_dlp

YOUTUBE_HOSTS = (
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
)


def _adresse_parsen(url: str):
    """Zerlegt eine URL sicher oder gibt bei ungültiger Syntax None zurück."""
    if not isinstance(url, str):
        return None

    bereinigt = url.strip()
    if not bereinigt:
        return None

    try:
        return urlparse(bereinigt)
    except ValueError:
        return None


def url_gueltig(url: str) -> bool:
    """Prüft, ob eine gültige YouTube-Adresse vorliegt."""
    adresse = _adresse_parsen(url)
    if adresse is None:
        return False

    return adresse.scheme in ("http", "https") and adresse.hostname in YOUTUBE_HOSTS


def einzelvideo_url_gueltig(url: str) -> bool:
    """Prüft, ob eine konkrete Einzelvideo-Adresse vorliegt."""
    adresse = _adresse_parsen(url)
    if adresse is None or not url_gueltig(url):
        return False

    pfad_teile = [teil for teil in adresse.path.split("/") if teil]

    if adresse.hostname == "youtu.be":
        return len(pfad_teile) == 1

    if pfad_teile == ["watch"]:
        video_ids = parse_qs(adresse.query).get("v", [])
        return any(video_id.strip() for video_id in video_ids)

    if len(pfad_teile) == 2 and pfad_teile[0] in ("shorts", "live"):
        return bool(pfad_teile[1].strip())

    return False


def herunterladen(
    url: str,
    ziel: Path,
    playlist: bool = False,
    fortschritt: Callable | None = None,
) -> None:
    """Lädt ein Einzelvideo oder eine Playlist herunter."""
    if not url_gueltig(url):
        raise ValueError("Ungültige YouTube-Adresse.")

    if not playlist and not einzelvideo_url_gueltig(url):
        raise ValueError(
            "Im Einzelvideo-Modus werden nur konkrete Video-Adressen unterstützt "
            "(keine Playlist- oder Kanal-Adressen)."
        )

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
