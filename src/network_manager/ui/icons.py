"""Chargement des icônes SVG (jeu Lucide, licence ISC) avec la couleur voulue.

Les fichiers Lucide dessinent avec stroke="currentColor" : dans un navigateur, l'icône
prend la couleur du texte. Le moteur SVG de Qt ne connaît pas cette notion, on remplace
donc « currentColor » par une vraie couleur avant de dessiner l'icône.
"""

from functools import cache
from importlib.resources import files

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from network_manager.ui import theme

_ICONS = files("network_manager").joinpath("resources", "icons")


@cache
def _svg_source(name: str) -> str:
    return _ICONS.joinpath(f"{name}.svg").read_text(encoding="utf-8")


def pixmap(name: str, color: str, size: int = 18) -> QPixmap:
    """Dessine l'icône « name » dans la couleur « color » (ex. "#2563eb")."""
    svg = _svg_source(name).replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))

    # Sur un écran haute densité (ex. zoom Windows 150 %), on dessine plus de pixels
    # pour que l'icône reste nette.
    ratio = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
    result = QPixmap(int(size * ratio), int(size * ratio))
    result.setDevicePixelRatio(ratio)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return result


def icon(name: str, color: str | None = None, selected_color: str | None = None, size: int = 18) -> QIcon:
    """Icône avec deux variantes : couleur normale et couleur quand l'élément est sélectionné.

    Les couleurs par défaut sont lues AU MOMENT DE L'APPEL (et non écrites dans la signature,
    qui est évaluée une seule fois au chargement du module) : elles suivent ainsi le thème choisi.
    """
    color = color or theme.TEXT_MUTED
    selected_color = selected_color or theme.ACCENT
    result = QIcon()
    result.addPixmap(pixmap(name, color, size), QIcon.Mode.Normal)
    result.addPixmap(pixmap(name, selected_color, size), QIcon.Mode.Selected)
    return result
