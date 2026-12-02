"""Page Cartographie : représentation graphique logique des sites.

- Vue globale (« Tous les sites ») : une carte par site avec ses réseaux et compteurs.
  Un clic sur une carte ouvre la vue du site.
- Vue d'un site : les réseaux (ou les VLAN) sous forme de cadres contenant leurs équipements,
  et les câbles découverts par LLDP (bouton « Câbles (LLDP)… »).
  Double-clic sur un équipement : ouverture de sa fiche.
"""

from __future__ import annotations

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from network_manager.domain.models import EquipmentStatus, EquipmentType
from network_manager.services import Services
from network_manager.services.mapping_service import GroupBy
from network_manager.ui.dialogs.equipment_sheet import EquipmentSheet
from network_manager.ui.dialogs.lldp_dialog import LldpDialog
from network_manager.ui import theme
from network_manager.ui.equipment_style import status_color
from network_manager.ui.mapping.layout import build_overview_scene, build_site_scene
from network_manager.ui.mapping.map_view import MapView
from network_manager.ui.pdf_export import export_scene, safe_filename
from network_manager.ui.widgets import combo


class MappingPage(QWidget):
    message = Signal(str)

    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services

        self.site_choice = QComboBox()
        self.site_choice.setMinimumWidth(220)
        self.type_choice = QComboBox()
        self.type_choice.setMinimumWidth(180)
        combo.fill(self.type_choice, [("Tous les types", None)] + [(t.label, t) for t in EquipmentType])

        # Boutons « Réseaux / VLAN » : un seul actif à la fois (QButtonGroup exclusif).
        self.by_network = QPushButton("Par réseau", objectName="segment", checkable=True, checked=True)
        self.by_vlan = QPushButton("Par VLAN", objectName="segment", checkable=True)
        self.group_buttons = QButtonGroup(self)
        self.group_buttons.addButton(self.by_network)
        self.group_buttons.addButton(self.by_vlan)

        self.back_button = QPushButton("← Vue globale")
        self.lldp_button = QPushButton("Câbles (LLDP)…")
        self.lldp_button.setToolTip("Interroger les switchs et routeurs du site (SNMP) pour dessiner les câbles")
        self.lldp_button.clicked.connect(lambda: self.discover_links())
        zoom_out = QPushButton("−", objectName="iconButton")
        zoom_in = QPushButton("+", objectName="iconButton")
        fit = QPushButton("Ajuster")
        zoom_out.setToolTip("Dézoomer (ou molette)")
        zoom_in.setToolTip("Zoomer (ou molette)")
        fit.setToolTip("Afficher toute la carte")

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.back_button)
        toolbar.addWidget(self.site_choice)
        toolbar.addSpacing(12)
        toolbar.addWidget(self.by_network)
        toolbar.addWidget(self.by_vlan)
        toolbar.addWidget(self.type_choice)
        toolbar.addWidget(self.lldp_button)
        toolbar.addStretch()
        toolbar.addWidget(zoom_out)
        toolbar.addWidget(zoom_in)
        toolbar.addWidget(fit)
        export = QPushButton("Exporter en PDF")
        export.setToolTip("Enregistrer la carte affichée dans un fichier PDF (A4 paysage)")
        export.clicked.connect(lambda: self.export_pdf())
        toolbar.addWidget(export)

        self.view = MapView()
        self.info = QLabel(objectName="muted")
        self.info.setWordWrap(True)

        card = QFrame(objectName="card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 12)
        card_layout.setSpacing(10)
        card_layout.addLayout(toolbar)
        card_layout.addWidget(self.view, stretch=1)
        card_layout.addLayout(self._legend())
        card_layout.addWidget(self.info)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.addWidget(card)

        self.site_choice.currentIndexChanged.connect(self.redraw)
        self.type_choice.currentIndexChanged.connect(self.redraw)
        self.group_buttons.buttonClicked.connect(self.redraw)
        self.back_button.clicked.connect(lambda: self.show_site(None))
        zoom_in.clicked.connect(lambda: self.view.zoom_by(1.2))
        zoom_out.clicked.connect(lambda: self.view.zoom_by(1 / 1.2))
        fit.clicked.connect(self.view.fit)

    # ------------------------------------------------------------------ affichage

    def _legend(self) -> QHBoxLayout:
        legend = QHBoxLayout()
        legend.setSpacing(16)
        for status in EquipmentStatus:
            legend.addWidget(QLabel(f'<span style="color:{status_color(status)}">●</span> {status.label}',
                                    objectName="muted"))
        legend.addWidget(QLabel("⇄ présent dans plusieurs réseaux", objectName="muted"))
        legend.addWidget(QLabel(f'<span style="color:{theme.ACCENT}">━</span> câble détecté (LLDP)',
                                objectName="muted"))
        legend.addStretch()
        return legend

    def showEvent(self, event) -> None:  # noqa: N802
        """Les données ont pu changer ailleurs : on recharge à chaque affichage de la page."""
        super().showEvent(event)
        self._reload_sites()
        self.redraw()

    def _reload_sites(self) -> None:
        items = [("Tous les sites (vue globale)", None)] + [(s.label, s.id) for s in self._services.sites.list()]
        combo.fill(self.site_choice, items, selected=combo.value(self.site_choice))

    def show_site(self, site_id: int | None) -> None:
        """Change de vue. Appelé depuis le clic sur une carte de site : redessiner tout de suite
        supprimerait la carte pendant qu'elle traite son propre clic (plantage possible).
        QTimer.singleShot(0, …) reporte l'action juste après la fin de l'événement en cours."""
        QTimer.singleShot(0, lambda: combo.select(self.site_choice, site_id))  # le signal redessine

    def redraw(self, *args) -> None:
        scene = self.view.scene()
        scene.clear()
        self.view.resetTransform()
        site_id = combo.value(self.site_choice)
        global_view = site_id is None
        available_width = self.view.viewport().width() - 48  # marge de l'ajustement (fit)

        for widget in (self.by_network, self.by_vlan, self.type_choice, self.lldp_button):
            widget.setEnabled(not global_view)
        self.back_button.setVisible(not global_view)

        if global_view:
            overviews = self._services.mapping.overview()
            build_overview_scene(scene, overviews, self.show_site, available_width)
            without_site = self._services.mapping.equipment_without_site()
            self.info.setText(
                "Cliquez sur un site pour afficher ses réseaux et ses équipements."
                + (f"  {without_site} équipement(s) ne sont rattachés à aucun site." if without_site else "")
                if overviews else "Aucun site enregistré : créez d'abord un site dans la page Sites."
            )
        else:
            group_by = GroupBy.VLAN if self.by_vlan.isChecked() else GroupBy.NETWORK
            selected_type = combo.value(self.type_choice)
            types = {EquipmentType(selected_type)} if selected_type else None
            site_map = self._services.mapping.site_map(site_id, group_by, types)
            build_site_scene(scene, site_map, self.open_equipment, available_width)
            cables = (f"Les traits bleus sont les {len(site_map.links)} câble(s) détecté(s) par LLDP."
                      if site_map.links else
                      "Aucun câble connu : le bouton « Câbles (LLDP)… » interroge les switchs du site.")
            self.info.setText(
                "Les cadres indiquent l'appartenance aux réseaux ou VLAN. " + cables
                + " Double-cliquez sur un équipement pour ouvrir sa fiche."
            )
        self.view.fit()

    def export_pdf(self, path: str | None = None) -> None:
        """Exporte la carte affichée (vue globale ou site, avec les filtres en cours)."""
        site_id = combo.value(self.site_choice)
        if site_id is None:
            title, subtitle = "Cartographie – vue globale", "Tous les sites"
        else:
            title = f"Cartographie – {self._services.sites.get(site_id).name}"
            subtitle = "Regroupement par " + ("VLAN" if self.by_vlan.isChecked() else "réseau")
            if combo.value(self.type_choice):
                subtitle += f" · {self.type_choice.currentText()}"
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Exporter la carte", safe_filename(title) + ".pdf",
                                                  "Document PDF (*.pdf)")
            if not path:
                return
        export_scene(self.view.scene(), path, title, subtitle)
        self.message.emit(f"Carte exportée : {path}")

    def discover_links(self, client_factory=None) -> LldpDialog:
        """Ouvre la fenêtre de découverte LLDP pour le site affiché ; redessine si des câbles ont changé."""
        kwargs = {"client_factory": client_factory} if client_factory else {}
        dialog = LldpDialog(self._services, combo.value(self.site_choice), parent=self, **kwargs)
        dialog.exec()
        if dialog.changed:
            self.redraw()
            self.message.emit(f"Câbles mis à jour : {dialog.linked} câble(s) observé(s)")
        return dialog

    def open_equipment(self, equipment_id: int) -> None:
        sheet = EquipmentSheet(self._services, equipment_id, self)
        sheet.exec()
        if sheet.changed:
            QTimer.singleShot(0, self.redraw)  # même précaution : on est dans le double-clic de l'item
