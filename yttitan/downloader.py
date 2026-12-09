"""Download-Engine für YouTube-Videos und Playlisten."""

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


class DownloadAbgebrochenError(Exception):
    """Wird ausgelöst, wenn ein laufender Download kontrolliert abgebrochen wurde."""


@dataclass
class DownloadErgebnis:
    """Zusammenfassung eines abgeschlossenen Downloads."""

    erfolgreich: int = 0
    uebersprungen: int = 0
    fehlgeschlagen: int = 0

    @property
    def teilerfolg(self) -> bool:
        """True, wenn mindestens ein Video verfügbar ist und andere fehlten."""
        return self.erfolgreich > 0 and (self.uebersprungen > 0 or self.fehlgeschlagen > 0)

    @property
    def vollstaendig_fehlgeschlagen(self) -> bool:
        """True, wenn kein einziges Video gespeichert oder gefunden wurde."""
        return self.erfolgreich == 0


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


def _eintrag_vorhanden(eintrag: dict) -> bool:
    """Prüft, ob ein heruntergeladener oder bereits vorhandener Eintrag vorliegt."""
    downloads = eintrag.get("requested_downloads")
    if isinstance(downloads, list) and downloads:
        pfade = [
            dl.get("filepath") for dl in downloads if isinstance(dl, dict) and dl.get("filepath")
        ]
        if pfade:
            return all(Path(pfad).exists() for pfad in pfade)
        return True

    filepath = eintrag.get("filepath")
    if filepath:
        return Path(filepath).exists()

    return True


def _ergebnis_auswerten(info: dict | None, status: int, playlist: bool) -> DownloadErgebnis:
    """Wertet die Rückgabe von yt-dlp in eine einfache Ergebnisstruktur aus."""
    ergebnis = DownloadErgebnis()

    if info is None:
        if playlist:
            ergebnis.uebersprungen = 1
        else:
            ergebnis.fehlgeschlagen = 1
        return ergebnis

    if "entries" in info and isinstance(info["entries"], list):
        for eintrag in info["entries"]:
            if eintrag is None:
                ergebnis.uebersprungen += 1
            elif isinstance(eintrag, dict) and _eintrag_vorhanden(eintrag):
                ergebnis.erfolgreich += 1
            else:
                ergebnis.fehlgeschlagen += 1
    elif isinstance(info, dict) and _eintrag_vorhanden(info):
        ergebnis.erfolgreich = 1
    else:
        ergebnis.fehlgeschlagen = 1

    if status != 0 and ergebnis.uebersprungen == 0 and ergebnis.fehlgeschlagen == 0:
        ergebnis.fehlgeschlagen = 1

    return ergebnis


def ergebnis_meldung(ergebnis: DownloadErgebnis) -> str:
    """Erstellt eine verständliche deutsche Statusmeldung für ein Download-Ergebnis."""
    if ergebnis.vollstaendig_fehlgeschlagen:
        return "Download fehlgeschlagen."

    if not ergebnis.teilerfolg:
        return "Download erfolgreich abgeschlossen."

    def _video_text(anzahl: int) -> str:
        return "1 Video" if anzahl == 1 else f"{anzahl} Videos"

    teile = [f"{_video_text(ergebnis.erfolgreich)} verfügbar"]
    if ergebnis.uebersprungen > 0:
        teile.append(f"{_video_text(ergebnis.uebersprungen)} übersprungen")
    if ergebnis.fehlgeschlagen > 0:
        teile.append(f"{ergebnis.fehlgeschlagen} fehlgeschlagen")

    return ", ".join(teile) + "."


def herunterladen(
    url: str,
    ziel: Path,
    playlist: bool = False,
    fortschritt: Callable | None = None,
    abbrechen: Event | None = None,
) -> DownloadErgebnis:
    """Lädt ein Einzelvideo oder eine Playlist herunter.

    Der Abbruch erfolgt kooperativ über das übergebene Event und den
    Fortschritts-Callback von yt-dlp. Während blockierender Netzwerkaufrufe
    oder laufender FFmpeg-Verarbeitung kann der Abbruch leicht verzögert greifen.
    """
    if not url_gueltig(url):
        raise ValueError("Ungültige YouTube-Adresse.")

    if not playlist and not einzelvideo_url_gueltig(url):
        raise ValueError(
            "Im Einzelvideo-Modus werden nur konkrete Video-Adressen unterstützt "
            "(keine Playlist- oder Kanal-Adressen)."
        )

    if abbrechen is not None and abbrechen.is_set():
        raise DownloadAbgebrochenError("Download abgebrochen.")

    ziel = Path(ziel).expanduser().resolve()
    ziel.mkdir(parents=True, exist_ok=True)

    dateiname = (
        "%(playlist_index|1)s_%(id)s_%(title)s.%(ext)s" if playlist else "%(id)s_%(title)s.%(ext)s"
    )

    def _fortschritt_hook(daten: dict) -> None:
        if abbrechen is not None and abbrechen.is_set():
            raise DownloadAbgebrochenError("Download abgebrochen.")
        if fortschritt is not None:
            fortschritt(daten)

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
        "progress_hooks": [_fortschritt_hook] if (fortschritt or abbrechen is not None) else [],
    }

    with yt_dlp.YoutubeDL(optionen) as downloader:
        try:
            info = downloader.extract_info(url.strip(), download=True)
        except DownloadCancelled as fehler:
            raise DownloadAbgebrochenError("Download abgebrochen.") from fehler

        if abbrechen is not None and abbrechen.is_set():
            raise DownloadAbgebrochenError("Download abgebrochen.")

        status = getattr(downloader, "_download_retcode", 0)
        ergebnis = _ergebnis_auswerten(info, status, playlist)

        if ergebnis.vollstaendig_fehlgeschlagen:
            raise RuntimeError(
                "Download mit Fehlern beendet. Bereits gespeicherte Videos bleiben erhalten."
            )

        return ergebnis
