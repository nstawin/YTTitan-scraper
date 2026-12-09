"""Tests for project version consistency."""

from importlib.metadata import version

from yttitan import __version__


def test_version():
    """Package version must match the module version."""
    assert __version__ == version("yttitan-scraper")
