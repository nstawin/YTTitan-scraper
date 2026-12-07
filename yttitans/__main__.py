"""Startet die YTTitans-Desktop-Anwendung."""

import sys

from PySide6.QtWidgets import QApplication

from yttitans.ui import Hauptfenster


def main():
    """Initialisiert die grafische Anwendung."""
    app = QApplication(sys.argv)
    fenster = Hauptfenster()
    fenster.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
