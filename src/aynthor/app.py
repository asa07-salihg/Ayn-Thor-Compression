"""Start the Qt application.

This isn't in `__main__` because the `--nsz-cli` process never needs Qt, and importing
PySide6 there would cost about a second and 100 MB for every Switch file.
"""

from __future__ import annotations

import sys


def run() -> int:
    from aynthor.core.runtime import is_frozen

    if is_frozen():
        # Copy the bundled converters out before anything looks for them.
        from aynthor.core.runtime import ensure_tools_extracted

        ensure_tools_extracted()

    from PySide6.QtWidgets import QApplication

    from aynthor import __version__
    from aynthor.ui import state
    from aynthor.ui.main_window import MainWindow
    from aynthor.ui.theme import app_icon, apply_theme

    app = QApplication(sys.argv)
    app.setApplicationName("Ayn Thor Compression")
    app.setOrganizationName(state.ORGANISATION)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    apply_theme(app, state.load_mode())

    window = MainWindow()
    window.show()
    window.maybe_show_welcome()
    return app.exec()
