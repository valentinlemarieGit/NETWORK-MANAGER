"""Vue zoomable de la carte : molette pour zoomer, glisser pour se déplacer."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QGraphicsScene, QGraphicsView, QWidget

from network_manager.ui import theme

MIN_ZOOM = 0.25
MAX_ZOOM = 2.5


class MapView(QGraphicsView):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                            | QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)  # glisser = déplacer la carte
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)  # zoom vers la souris
        self.setBackgroundBrush(QColor(theme.BACKGROUND))
        self.setFrameShape(QFrame.Shape.NoFrame)

    def zoom_level(self) -> float:
        return self.transform().m11()

    def zoom_by(self, factor: float) -> None:
        target = self.zoom_level() * factor
        if MIN_ZOOM <= target <= MAX_ZOOM:
            self.scale(factor, factor)

    def fit(self) -> None:
        """Ajuste le zoom pour que toute la carte soit visible (sans dépasser 100 %)."""
        rect = self.scene().itemsBoundingRect().adjusted(-24, -24, 24, 24)
        if rect.isEmpty():
            return
        self.setSceneRect(rect)
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        if self.zoom_level() > 1.0:
            self.resetTransform()
        self.centerOn(rect.center())

    def wheelEvent(self, event) -> None:  # noqa: N802 (nom imposé par Qt)
        self.zoom_by(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)
