"""Thème visuel : palette de couleurs et feuille de style Qt (QSS, l'équivalent du CSS)."""

from importlib.resources import files

from PySide6.QtWidgets import QApplication

# Palette sobre : une seule couleur d'accent, les couleurs vives sont réservées aux statuts.
BACKGROUND = "#f8fafc"
SURFACE = "#ffffff"
BORDER = "#e2e8f0"
TEXT = "#0f172a"
TEXT_MUTED = "#64748b"
ACCENT = "#2563eb"
ACCENT_SOFT = "#eff6ff"


def apply(app: QApplication) -> None:
    """Applique le style « Fusion » (identique sur tous les systèmes) puis notre feuille QSS."""
    app.setStyle("Fusion")
    resources = files("network_manager").joinpath("resources")
    qss = resources.joinpath("theme.qss").read_text(encoding="utf-8")
    # Les images d'une feuille QSS se désignent par un chemin de fichier (barres obliques « / »).
    qss = qss.replace("@ICONS_DIR", str(resources.joinpath("icons")).replace("\\", "/"))
    # Les couleurs sont écrites une seule fois (ci-dessus) et injectées dans le QSS.
    for name, value in {
        "BACKGROUND": BACKGROUND,
        "SURFACE": SURFACE,
        "BORDER": BORDER,
        "TEXT_MUTED": TEXT_MUTED,
        "TEXT": TEXT,
        "ACCENT_SOFT": ACCENT_SOFT,
        "ACCENT": ACCENT,
    }.items():
        qss = qss.replace(f"@{name}", value)
    app.setStyleSheet(qss)
