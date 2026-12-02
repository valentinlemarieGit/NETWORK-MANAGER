"""Thème visuel : palettes claire et sombre, feuille de style Qt (QSS, l'équivalent du CSS).

Chaque couleur a un NOM DE RÔLE (fond, texte secondaire, succès, danger…) plutôt qu'une
valeur fixée dans le code. Les deux palettes définissent les mêmes noms : passer du clair au
sombre revient à changer de palette, sans toucher au reste de l'interface.

Le thème est choisi au démarrage (set_mode), AVANT la création des fenêtres. Le code lit
ensuite les couleurs au moment où il dessine (theme.ACCENT, theme.SURFACE…).
"""

from __future__ import annotations

from contextlib import contextmanager
from importlib.resources import files

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

LIGHT = {
    # Surfaces et texte. Une seule couleur d'accent ; les couleurs vives sont réservées aux statuts.
    "BACKGROUND": "#f8fafc", "SURFACE": "#ffffff", "BORDER": "#e2e8f0", "ROW_DIVIDER": "#f1f5f9",
    "TEXT": "#0f172a", "TEXT_MUTED": "#64748b", "PLACEHOLDER": "#94a3b8", "DISABLED_TEXT": "#cbd5e1",
    "ACCENT": "#2563eb", "ACCENT_SOFT": "#eff6ff", "ACCENT_HOVER": "#1d4ed8", "ACCENT_DISABLED": "#bfdbfe",
    "ON_ACCENT": "#ffffff", "CHECK_ICON": "check-light.svg",
    # Statuts
    "SUCCESS": "#15803d", "WARNING": "#b45309", "DANGER": "#b91c1c", "NEUTRAL": "#64748b", "VIOLET": "#7c3aed",
    "DANGER_BG": "#fef2f2", "DANGER_BORDER": "#fecaca", "DANGER_STRONG": "#991b1b", "DANGER_DISABLED": "#fca5a5",
    # Cartographie
    "GROUP_FILL": "#f5f9ff", "GROUP_BORDER": "#bfdbfe", "UNASSIGNED_FILL": "#f8fafc", "UNASSIGNED_BORDER": "#cbd5e1",
    # Graphiques (palette de référence validée : contraste et lisibilité pour les daltoniens)
    "CHART_1": "#2a78d6", "CHART_2": "#eb6834", "CHART_INK": "#52514e", "CHART_MUTED": "#898781",
    "CHART_GRID": "#e1e0d9", "CHART_AXIS": "#c3c2b7",
}

DARK = {
    "BACKGROUND": "#0f1623", "SURFACE": "#172133", "BORDER": "#2a3648", "ROW_DIVIDER": "#1f2a3c",
    "TEXT": "#e2e8f0", "TEXT_MUTED": "#94a3b8", "PLACEHOLDER": "#64748b", "DISABLED_TEXT": "#475569",
    "ACCENT": "#60a5fa", "ACCENT_SOFT": "#1e3a5f", "ACCENT_HOVER": "#93c5fd", "ACCENT_DISABLED": "#1e3a5f",
    "ON_ACCENT": "#0b1220", "CHECK_ICON": "check-dark.svg",
    "SUCCESS": "#4ade80", "WARNING": "#fbbf24", "DANGER": "#f87171", "NEUTRAL": "#94a3b8", "VIOLET": "#a78bfa",
    "DANGER_BG": "#3b1a1f", "DANGER_BORDER": "#7f1d1d", "DANGER_STRONG": "#fecaca", "DANGER_DISABLED": "#7f1d1d",
    "GROUP_FILL": "#13213a", "GROUP_BORDER": "#1e3a8a", "UNASSIGNED_FILL": "#141c2a", "UNASSIGNED_BORDER": "#334155",
    # Variantes « fond sombre » de la même palette de graphiques (validées sur la surface #172133)
    "CHART_1": "#3987e5", "CHART_2": "#d95926", "CHART_INK": "#c3c2b7", "CHART_MUTED": "#898781",
    "CHART_GRID": "#2a3648", "CHART_AXIS": "#3b4a60",
}

MODES = {"light": "Clair", "dark": "Sombre", "system": "Selon Windows"}
SETTING_KEY = "ui.theme"
"""Clé du paramètre (table app_setting) qui mémorise le thème choisi."""

# Valeurs par défaut au chargement du module : thème clair.
BACKGROUND = SURFACE = BORDER = ROW_DIVIDER = TEXT = TEXT_MUTED = PLACEHOLDER = DISABLED_TEXT = ""
ACCENT = ACCENT_SOFT = ACCENT_HOVER = ACCENT_DISABLED = ON_ACCENT = CHECK_ICON = ""
SUCCESS = WARNING = DANGER = NEUTRAL = VIOLET = DANGER_BG = DANGER_BORDER = DANGER_STRONG = DANGER_DISABLED = ""
GROUP_FILL = GROUP_BORDER = UNASSIGNED_FILL = UNASSIGNED_BORDER = ""
CHART_1 = CHART_2 = CHART_INK = CHART_MUTED = CHART_GRID = CHART_AXIS = ""
globals().update(LIGHT)
_dark = False


def system_prefers_dark() -> bool:
    """Le mode sombre de Windows est-il activé ? (Qt 6.5+ expose le réglage du système.)"""
    app = QGuiApplication.instance()
    return bool(app) and app.styleHints().colorScheme() == Qt.ColorScheme.Dark


def set_mode(mode: str) -> None:
    """Choisit la palette : « light », « dark » ou « system » (selon le réglage de Windows)."""
    global _dark
    _dark = mode == "dark" or (mode == "system" and system_prefers_dark())
    globals().update(DARK if _dark else LIGHT)


def is_dark() -> bool:
    return _dark


@contextmanager
def light_palette():
    """Bascule TEMPORAIREMENT sur la palette claire (exports PDF : on imprime sur fond blanc),
    puis revient à la palette d'origine, même en cas d'erreur.

        with theme.light_palette():
            scene.render(painter)
    """
    was_dark = _dark
    set_mode("light")
    try:
        yield
    finally:
        set_mode("dark" if was_dark else "light")


def apply(app: QApplication) -> None:
    """Applique le style « Fusion », une palette Qt assortie, puis notre feuille QSS."""
    app.setStyle("Fusion")
    app.setPalette(_qt_palette())
    resources = files("network_manager").joinpath("resources")
    qss = resources.joinpath("theme.qss").read_text(encoding="utf-8")
    # Les images d'une feuille QSS se désignent par un chemin de fichier (barres obliques « / »).
    qss = qss.replace("@ICONS_DIR", str(resources.joinpath("icons")).replace("\\", "/"))
    # Remplacement des noms par les couleurs, les plus longs d'abord : « @ACCENT_SOFT » doit être
    # traité avant « @ACCENT », sinon il deviendrait « #2563eb_SOFT ».
    palette = DARK if _dark else LIGHT
    for name in sorted(palette, key=len, reverse=True):
        qss = qss.replace(f"@{name}", palette[name])
    app.setStyleSheet(qss)


def _qt_palette() -> QPalette:
    """Palette des éléments que la feuille QSS ne décrit pas (infobulles, calendrier, barres de défilement…)."""
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: BACKGROUND, QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.Base: SURFACE, QPalette.ColorRole.AlternateBase: BACKGROUND,
        QPalette.ColorRole.Text: TEXT, QPalette.ColorRole.Button: SURFACE, QPalette.ColorRole.ButtonText: TEXT,
        QPalette.ColorRole.ToolTipBase: SURFACE, QPalette.ColorRole.ToolTipText: TEXT,
        QPalette.ColorRole.Highlight: ACCENT, QPalette.ColorRole.HighlightedText: ON_ACCENT,
        QPalette.ColorRole.PlaceholderText: PLACEHOLDER, QPalette.ColorRole.Link: ACCENT,
        QPalette.ColorRole.Mid: BORDER, QPalette.ColorRole.Dark: BORDER,
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(DISABLED_TEXT))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(DISABLED_TEXT))
    return palette
