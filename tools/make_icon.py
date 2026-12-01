"""Génère l'icône de l'application (app.png et app.ico) à partir de l'icône SVG « network ».

    uv run python tools/make_icon.py

Pictogramme blanc sur un carré arrondi de la couleur d'accent de l'application.
"""

from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

RESOURCES = Path(__file__).resolve().parent.parent / "src" / "network_manager" / "resources"
ACCENT = "#2563eb"
SIZE = 256


def render() -> QImage:
    svg = (RESOURCES / "icons" / "network.svg").read_text(encoding="utf-8").replace("currentColor", "#ffffff")
    image = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(ACCENT))
    painter.drawRoundedRect(QRectF(8, 8, SIZE - 16, SIZE - 16), 52, 52)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(52, 52, SIZE - 104, SIZE - 104))
    painter.end()
    return image


if __name__ == "__main__":
    app = QGuiApplication([])
    icon = render()
    for name in ("app.png", "app.ico"):
        if not icon.save(str(RESOURCES / name)):
            raise SystemExit(f"Échec de l'écriture de {name}")
        print(f"{RESOURCES / name} : {(RESOURCES / name).stat().st_size // 1024} Ko")
