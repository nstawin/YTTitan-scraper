"""Prüft die Versionsnummer des Projekts."""

from importlib.metadata import version

from yttitan import __version__


def test_version():
    """Die Paketversion muss der Projektversion entsprechen."""
    assert __version__ == version("yttitan-scraper")
