"""Prüft die Versionsnummer des Projekts."""

from importlib.metadata import version

from yttitans import __version__


def test_version():
    """Die Paketversion muss der Projektversion entsprechen."""
    assert __version__ == version("yttitans-scraper")
