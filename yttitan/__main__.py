"""Entry point for the YTTitan desktop application."""

import sys

from PySide6.QtWidgets import QApplication

from yttitan.ui import MainWindow


def main():
    """Initialize and run the GUI application."""
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
