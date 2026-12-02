"""Page Import / Export : tous les échanges de fichiers au même endroit.

- Équipements (CSV) et interventions (CSV) : deux fichiers DISTINCTS, deux cartes distinctes.
  Ce sont les mêmes actions que le menu « CSV » des pages Inventaire et Interventions.
- Cartographie (PDF) : vue générale de tous les sites, ou un site au choix.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from network_manager.services import Services
from network_manager.services.mapping_service import GroupBy
from network_manager.ui import csv_actions
from network_manager.ui.pdf_export import export_map, map_title, safe_filename
from network_manager.ui.widgets import combo


def _card(title: str, text: str) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame(objectName="card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    layout.addWidget(QLabel(title, objectName="sectionTitle"))
    description = QLabel(text, objectName="muted")
    description.setWordWrap(True)
    layout.addWidget(description)
    return card, layout


class ImportExportPage(QWidget):
    message = Signal(str)

    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services

        equipment = self._csv_card(
            csv_actions.EQUIPMENT, "Équipements (inventaire) — CSV",
            "Une ligne = un équipement et son interface principale : nom, type, statut, site, "
            "emplacement, adresse IP, adresse MAC… Chaque ligne est vérifiée avant l'import.")
        interventions = self._csv_card(
            csv_actions.INTERVENTIONS, "Interventions — CSV",
            "Fichier distinct de l'inventaire. Une ligne = une intervention, rattachée à son équipement "
            "par son nom (le site et le numéro de série lèvent les ambiguïtés). L'export contient "
            "toutes les interventions ; pour un export filtré, utilisez la page Interventions.")

        # ---- cartographie en PDF
        mapping, mapping_layout = _card(
            "Cartographie — PDF",
            "Une page A4 paysage : la vue générale de tous les sites, ou un site avec ses réseaux "
            "(ou VLAN), ses équipements et les câbles détectés par LLDP.")
        self.map_choice = QComboBox()
        self.map_choice.setMinimumWidth(280)
        self.map_choice.setMaximumWidth(380)
        self.group_choice = QComboBox()
        self.group_choice.setMaximumWidth(380)
        combo.fill(self.group_choice, [("Par réseau", GroupBy.NETWORK), ("Par VLAN", GroupBy.VLAN)])
        self.map_choice.currentIndexChanged.connect(self._on_map_changed)
        form = QFormLayout()
        form.addRow("Carte", self.map_choice)
        form.addRow("Regroupement", self.group_choice)
        mapping_layout.addLayout(form)
        self.map_button = QPushButton("Exporter en PDF…", objectName="primaryButton")
        self.map_button.clicked.connect(lambda: self.export_map())
        row = QHBoxLayout()
        row.addWidget(self.map_button)
        row.addStretch()
        mapping_layout.addLayout(row)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        for card in (equipment, interventions, mapping):
            layout.addWidget(card)
        layout.addStretch()

    def _csv_card(self, kind: csv_actions.CsvKind, title: str, text: str) -> QFrame:
        card, layout = _card(title, text)
        export = QPushButton(f"Exporter les {kind.plural}…", objectName="primaryButton")
        load = QPushButton(f"Importer des {kind.plural}…")
        template = QPushButton("Modèle vide…")
        template.setToolTip("Fichier CSV avec seulement la ligne d'en-tête, à remplir dans Excel")
        export.clicked.connect(lambda: self._notify(csv_actions.export(self, self._services, kind)))
        load.clicked.connect(lambda: self._notify(csv_actions.import_file(self, self._services, kind)))
        template.clicked.connect(lambda: self._notify(csv_actions.save_template(self, self._services, kind)))
        row = QHBoxLayout()
        for button in (export, load, template):
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        return card

    def _notify(self, text: str | None) -> None:
        if text:
            self.message.emit(text)

    def showEvent(self, event) -> None:  # noqa: N802
        """Les sites ont pu changer ailleurs : la liste est rechargée à chaque affichage."""
        super().showEvent(event)
        self.reload()

    def reload(self) -> None:
        items = [("Vue générale (tous les sites)", None)] + [(s.label, s.id) for s in self._services.sites.list()]
        combo.fill(self.map_choice, items, selected=combo.value(self.map_choice))
        self._on_map_changed()

    def _on_map_changed(self, *args) -> None:
        self.group_choice.setEnabled(combo.value(self.map_choice) is not None)  # sans objet en vue générale

    def export_map(self, path: str | None = None) -> None:
        site_id = combo.value(self.map_choice)
        group_by = GroupBy(combo.value(self.group_choice))
        if path is None:
            title, _subtitle = map_title(self._services, site_id, group_by)
            path, _ = QFileDialog.getSaveFileName(self, "Exporter la cartographie", safe_filename(title) + ".pdf",
                                                  "Document PDF (*.pdf)")
            if not path:
                return
        export_map(self._services, path, site_id, group_by)
        self.message.emit(f"Cartographie exportée : {path}")
