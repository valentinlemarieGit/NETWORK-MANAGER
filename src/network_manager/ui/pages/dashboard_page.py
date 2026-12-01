"""Tableau de bord : indicateurs clés et graphiques, recalculés à chaque affichage."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from network_manager.services import Services
from network_manager.services.stats_service import Dashboard
from network_manager.ui import charts
from network_manager.ui.formatting import format_datetime


def _tile(caption: str, value: str, detail: str = "") -> QFrame:
    """Tuile d'indicateur : libellé, grand chiffre, précision."""
    tile = QFrame(objectName="card")
    layout = QVBoxLayout(tile)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(2)
    layout.addWidget(QLabel(caption, objectName="muted"))
    layout.addWidget(QLabel(value, objectName="kpiValue"))
    detail_label = QLabel(detail or " ", objectName="kpiDetail")
    detail_label.setWordWrap(True)
    layout.addWidget(detail_label)
    return tile


def _chart_card(title: str, chart: QWidget, note: str = "") -> QFrame:
    card = QFrame(objectName="card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 12)
    layout.setSpacing(8)
    layout.addWidget(QLabel(title, objectName="sectionTitle"))
    layout.addWidget(chart)
    if note:
        label = QLabel(note, objectName="kpiDetail")
        label.setWordWrap(True)
        layout.addWidget(label)
    layout.addStretch()  # si la carte voisine est plus haute, l'espace libre va en bas
    return card


class DashboardPage(QWidget):
    navigate = Signal(str)
    """Demande à la fenêtre principale d'afficher une autre page (clé de navigation)."""

    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self.dashboard: Dashboard | None = None
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scroll)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        """Reconstruit la page avec des chiffres frais (les données changent sur les autres pages)."""
        self.dashboard = d = self._services.stats.dashboard()
        content = QWidget(objectName="content")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(16)

        # ---- indicateurs
        tiles = QGridLayout()
        tiles.setSpacing(12)
        scan = d.last_scan
        values = [
            ("Sites", str(d.sites), ""),
            ("Réseaux", str(d.networks), ""),
            ("VLAN", str(d.vlans), ""),
            ("Équipements inventoriés", str(d.equipment),
             f"dont {d.to_identify} à identifier" if d.to_identify else "tous identifiés" if d.equipment else ""),
            ("Actifs au dernier scan", str(scan.detected) if scan else "—",
             f"dont {scan.known} déjà dans l'inventaire" if scan else "aucun scan"),
            ("Inconnus au dernier scan", str(scan.unknown) if scan else "—",
             (f"à examiner dans Network Discovery" if scan.unknown else "aucun appareil inconnu") if scan else ""),
            ("Dernier scan", format_datetime(scan.scan.started_at) if scan else "Jamais",
             f"{scan.scan.cidr}" + (f" · {scan.scan.site_name}" if scan.scan.site_name else "") if scan else ""),
        ]
        self.tile_values: dict[str, str] = {}
        for index, (caption, value, detail) in enumerate(values):
            tiles.addWidget(_tile(caption, value, detail), index // 4, index % 4)
            self.tile_values[caption] = value
        if scan is None:
            discover = QPushButton("Lancer un premier scan", objectName="primaryButton")
            discover.clicked.connect(lambda: self.navigate.emit("discovery"))
            tiles.addWidget(discover, 1, 3, Qt.AlignmentFlag.AlignCenter)
        for column in range(4):
            tiles.setColumnStretch(column, 1)
        layout.addLayout(tiles)

        # ---- répartitions (2 x 2)
        note = "Selon l'interface principale de chaque équipement."
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.addWidget(_chart_card("Équipements par site", charts.bar_chart(d.by_site)), 0, 0)
        grid.addWidget(_chart_card("Équipements par type", charts.bar_chart(d.by_type)), 0, 1)
        grid.addWidget(_chart_card("Équipements par VLAN", charts.bar_chart(d.by_vlan), note), 1, 0)
        grid.addWidget(_chart_card("Équipements par réseau", charts.bar_chart(d.by_network), note), 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        # ---- évolution
        layout.addWidget(_chart_card(
            "Appareils détectés à chaque scan", charts.scan_history_chart(d.scan_history),
            "Scans terminés uniquement (les scans interrompus ne sont pas comparables). "
            "« Déjà inventoriés » : appareils reconnus dans l'inventaire au moment du scan."))
        layout.addStretch()

        self.scroll.setWidget(content)  # remplace (et libère) l'ancien contenu
