"""Objets dessinés sur la carte : équipement, groupe (réseau / VLAN), cadre de site, carte de site,
câble découvert par LLDP."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
)
from PySide6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem, QWidget

from network_manager.domain.models import Network, PhysicalLink
from network_manager.services.mapping_service import MapGroup, MapNode, SiteOverview
from network_manager.ui import icons, theme
from network_manager.ui.equipment_style import TYPE_ICONS, status_color

NODE_WIDTH = 176
NODE_HEIGHT = 54


def _font(point_size: float, bold: bool = False, mono: bool = False) -> QFont:
    font = QFont()
    if mono:
        font.setFamilies(["Cascadia Mono", "Consolas", "DejaVu Sans Mono"])
    font.setPointSizeF(point_size)
    font.setBold(bold)
    return font


def _draw_text(painter: QPainter, rect: QRectF, text: str, font: QFont, color: str,
               align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter) -> None:
    """Texte tronqué avec « … » s'il dépasse la largeur disponible."""
    painter.setFont(font)
    painter.setPen(QColor(color))
    elided = QFontMetrics(font).elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width()))
    painter.drawText(rect, align, elided)


class EquipmentNode(QGraphicsItem):
    """Un équipement : icône du type, nom, adresse IP, liseré coloré selon le statut."""

    def __init__(self, node: MapNode, on_open: Callable[[int], None]) -> None:
        super().__init__()
        self.node = node
        self._on_open = on_open
        self._hovered = False
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        tooltip = [node.name, node.type.label, f"Statut : {node.status.label}"]
        if node.ip_address:
            tooltip.append(f"IP dans ce groupe : {node.ip_address}")
        if node.interface_count > 1:
            tooltip.append(f"{node.interface_count} interfaces : présent dans plusieurs groupes")
        tooltip.append("Double-clic : ouvrir la fiche")
        self.setToolTip("\n".join(tooltip))

    def boundingRect(self) -> QRectF:  # noqa: N802 (nom imposé par Qt)
        return QRectF(0, 0, NODE_WIDTH, NODE_HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.boundingRect().adjusted(0.5, 0.5, -0.5, -0.5)

        painter.setPen(QPen(QColor(theme.ACCENT if self._hovered else theme.BORDER), 1.2))
        painter.setBrush(QBrush(QColor(theme.SURFACE)))
        painter.drawRoundedRect(rect, 8, 8)

        # Liseré de statut à gauche
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(status_color(self.node.status)))
        painter.drawRoundedRect(QRectF(rect.left(), rect.top() + 8, 3.5, rect.height() - 16), 1.5, 1.5)

        painter.drawPixmap(14, 17, icons.pixmap(TYPE_ICONS[self.node.type], theme.TEXT_MUTED, 20))

        name = self.node.name + ("  ⇄" if self.node.interface_count > 1 else "")
        _draw_text(painter, QRectF(44, 8, NODE_WIDTH - 52, 20), name, _font(9, bold=True), theme.TEXT)
        _draw_text(painter, QRectF(44, 28, NODE_WIDTH - 52, 18), self.node.ip_address or self.node.type.label,
                   _font(8.5, mono=bool(self.node.ip_address)), theme.TEXT_MUTED)

    def hoverEnterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        # Accepter l'appui : l'item reçoit ensuite le double-clic (sinon la vue l'utiliserait
        # pour faire glisser la carte).
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self._on_open(self.node.equipment_id)


class GroupFrame(QGraphicsItem):
    """Cadre d'un réseau ou d'un VLAN, avec son titre ; les équipements sont posés dedans."""

    HEADER = 52

    def __init__(self, group: MapGroup, width: float, height: float) -> None:
        super().__init__()
        self.group = group
        self._rect = QRectF(0, 0, width, height)

    def boundingRect(self) -> QRectF:  # noqa: N802
        return self._rect

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self._rect.adjusted(0.5, 0.5, -0.5, -0.5)
        pen = QPen(QColor(theme.UNASSIGNED_BORDER if self.group.unassigned else theme.GROUP_BORDER), 1.2)
        if self.group.unassigned:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(QColor(theme.UNASSIGNED_FILL if self.group.unassigned else theme.GROUP_FILL))
        painter.drawRoundedRect(rect, 10, 10)

        tag_width = 0
        if self.group.tag:
            tag_font = _font(8, bold=True)
            tag_width = QFontMetrics(tag_font).horizontalAdvance(self.group.tag) + 16
            tag_rect = QRectF(rect.right() - tag_width - 12, 12, tag_width, 20)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.ACCENT_SOFT))
            painter.drawRoundedRect(tag_rect, 10, 10)
            _draw_text(painter, tag_rect, self.group.tag, tag_font, theme.ACCENT, Qt.AlignmentFlag.AlignCenter)

        _draw_text(painter, QRectF(16, 10, rect.width() - tag_width - 40, 22), self.group.title,
                   _font(9.5, bold=True, mono=self.group.title[:1].isdigit()), theme.TEXT)
        _draw_text(painter, QRectF(16, 30, rect.width() - 32, 16), self.group.subtitle,
                   _font(8.5), theme.TEXT_MUTED)

        if not self.group.nodes:
            _draw_text(painter, QRectF(16, self.HEADER, rect.width() - 32, NODE_HEIGHT),
                       "Aucun équipement", _font(8.5), theme.PLACEHOLDER, Qt.AlignmentFlag.AlignCenter)


class SiteFrame(QGraphicsItem):
    """Grand cadre englobant tous les groupes d'un site."""

    HEADER = 64

    def __init__(self, title: str, subtitle: str, width: float, height: float) -> None:
        super().__init__()
        self._title = title
        self._subtitle = subtitle
        self._rect = QRectF(0, 0, width, height)
        self.setZValue(-1)  # dessiné sous les groupes

    def boundingRect(self) -> QRectF:  # noqa: N802
        return self._rect

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(theme.BORDER), 1.2))
        painter.setBrush(QColor(theme.SURFACE))
        painter.drawRoundedRect(self._rect.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        painter.drawPixmap(22, 20, icons.pixmap("building-2", theme.ACCENT, 24))
        _draw_text(painter, QRectF(56, 14, self._rect.width() - 80, 22), self._title, _font(12, bold=True), theme.TEXT)
        _draw_text(painter, QRectF(56, 36, self._rect.width() - 80, 18), self._subtitle, _font(9), theme.TEXT_MUTED)


class SiteCard(QGraphicsItem):
    """Vue globale : carte résumant un site (réseaux, VLAN, équipements). Clic : ouvrir le site."""

    WIDTH = 340
    ROW = 24
    MAX_ROWS = 8

    def __init__(self, overview: SiteOverview, on_open: Callable[[int], None]) -> None:
        super().__init__()
        self.overview = overview
        self._on_open = on_open
        self._hovered = False
        shown = min(len(overview.networks), self.MAX_ROWS) + (1 if len(overview.networks) > self.MAX_ROWS else 0)
        self._height = 112 + max(shown, 1) * self.ROW + 16
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{overview.site.label}\nClic : afficher la carte du site")

    def boundingRect(self) -> QRectF:  # noqa: N802
        return QRectF(0, 0, self.WIDTH, self._height)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        site = self.overview.site
        rect = self.boundingRect().adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(theme.ACCENT if self._hovered else theme.BORDER), 1.4 if self._hovered else 1.2))
        painter.setBrush(QColor(theme.SURFACE))
        painter.drawRoundedRect(rect, 12, 12)

        painter.drawPixmap(18, 18, icons.pixmap("building-2", theme.ACCENT, 22))
        _draw_text(painter, QRectF(50, 12, self.WIDTH - 70, 20), site.name, _font(11, bold=True), theme.TEXT)
        _draw_text(painter, QRectF(50, 32, self.WIDTH - 70, 16), site.code + (f" · {site.address}" if site.address else ""),
                   _font(8.5), theme.TEXT_MUTED)

        stats = (f"{site.network_count} réseau(x)", f"{site.vlan_count} VLAN", f"{site.equipment_count} équipement(s)")
        x = 18
        for text in stats:
            width = QFontMetrics(_font(8.5, bold=True)).horizontalAdvance(text) + 18
            chip = QRectF(x, 60, width, 22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.BACKGROUND))
            painter.drawRoundedRect(chip, 11, 11)
            _draw_text(painter, chip, text, _font(8.5, bold=True), theme.TEXT, Qt.AlignmentFlag.AlignCenter)
            x += width + 8

        painter.setPen(QPen(QColor(theme.BORDER), 1))
        painter.drawLine(18, 96, self.WIDTH - 18, 96)

        y = 104
        networks = self.overview.networks
        if not networks:
            _draw_text(painter, QRectF(18, y, self.WIDTH - 36, self.ROW), "Aucun réseau déclaré",
                       _font(8.5), theme.PLACEHOLDER)
        for network in networks[:self.MAX_ROWS]:
            self._draw_network_row(painter, network, y)
            y += self.ROW
        if len(networks) > self.MAX_ROWS:
            _draw_text(painter, QRectF(18, y, self.WIDTH - 36, self.ROW),
                       f"… et {len(networks) - self.MAX_ROWS} autre(s)", _font(8.5), theme.TEXT_MUTED)

    def _draw_network_row(self, painter: QPainter, network: Network, y: float) -> None:
        indent = 14 if network.parent_id else 0
        _draw_text(painter, QRectF(18 + indent, y, 130, self.ROW), network.cidr, _font(8.5, mono=True), theme.TEXT)
        _draw_text(painter, QRectF(150 + indent, y, 100 - indent, self.ROW), network.name, _font(8.5), theme.TEXT_MUTED)
        right = f"{network.interface_count} éq."
        if network.vlan_number is not None:
            right = f"VLAN {network.vlan_number} · " + right
        _draw_text(painter, QRectF(self.WIDTH - 118, y, 100, self.ROW), right, _font(8), theme.TEXT_MUTED,
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def hoverEnterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._on_open(self.overview.site.id)


class LinkItem(QGraphicsItem):
    """Câble entre deux équipements.

    Il part du bas ou du haut d'une carte d'équipement et arrive en haut ou en bas de l'autre
    (courbe en « S »). Deux équipements de la même rangée sont reliés par un arc passant sous
    la rangée : un trait horizontal serait caché par les cartes situées entre eux.
    Les noms de ports sont des étiquettes séparées (PortLabel), posées au-dessus des cartes.
    """

    def __init__(self, link: PhysicalLink, start: QPointF, end: QPointF, same_row: bool) -> None:
        super().__init__()
        self.link = link
        self._hovered = False
        self.setAcceptHoverEvents(True)
        self.setZValue(1)  # au-dessus des cadres, sous les équipements (z = 2)
        self.setToolTip(link_tooltip(link))
        path = QPainterPath(start)
        if same_row:
            depth = min(60.0, 24 + abs(end.x() - start.x()) * 0.06)
            path.cubicTo(start + QPointF(0, depth), end + QPointF(0, depth), end)
        else:
            bend = (end.y() - start.y()) / 2
            path.cubicTo(start + QPointF(0, bend), end - QPointF(0, bend), end)
        self._path = path
        stroker = QPainterPathStroker()
        stroker.setWidth(10)
        self._shape = stroker.createStroke(path)

    def boundingRect(self) -> QRectF:  # noqa: N802
        return self._path.boundingRect().adjusted(-4, -4, 4, 4)

    def shape(self) -> QPainterPath:
        return self._shape

    def hoverEnterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(theme.ACCENT), 3 if self._hovered else 2, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self._path)


def link_tooltip(link: PhysicalLink) -> str:
    seen = (link.last_seen_at or "")[:10]
    seen = f"{seen[8:10]}/{seen[5:7]}/{seen[:4]}" if seen else "?"
    return (f"Câble détecté par LLDP\n{link.equipment_a_name} · {link.port_a}\n"
            f"{link.equipment_b_name} · {link.port_b}\nDernière observation : {seen}")


class PortLabel(QGraphicsItem):
    """Nom du port, posé à cheval sur le bord de la carte, là où le câble se branche."""

    FONT = 7.5
    HEIGHT = 16

    def __init__(self, text: str, anchor: QPointF, tooltip: str) -> None:
        super().__init__()
        self.text = text
        self._width = min(96.0, QFontMetrics(_font(self.FONT)).horizontalAdvance(text) + 12)
        self.setPos(anchor.x() - self._width / 2, anchor.y() - self.HEIGHT / 2)
        self.setZValue(3)  # au-dessus des équipements
        self.setToolTip(tooltip)

    def boundingRect(self) -> QRectF:  # noqa: N802
        return QRectF(0, 0, self._width, self.HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.boundingRect().adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(theme.ACCENT), 1))
        painter.setBrush(QColor(theme.SURFACE))
        painter.drawRoundedRect(rect, 8, 8)
        _draw_text(painter, rect.adjusted(5, 0, -5, 0), self.text, _font(self.FONT), theme.TEXT,
                   Qt.AlignmentFlag.AlignCenter)
