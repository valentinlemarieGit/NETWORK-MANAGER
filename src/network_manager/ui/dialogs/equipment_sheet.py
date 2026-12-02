"""Fiche détaillée d'un équipement : informations, interfaces réseau, notes.

C'est une fenêtre de consultation : les modifications passent par des formulaires
dédiés (équipement, interface), puis la fiche se recharge depuis la base.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from network_manager.domain.errors import DomainError
from network_manager.domain.models import Equipment, NetworkInterface
from network_manager.services import Services
from network_manager.ui import icons, theme
from network_manager.ui.dialogs.equipment_dialog import EquipmentDialog
from network_manager.services.intervention_service import TimelineEntry
from network_manager.ui.dialogs.interface_dialog import InterfaceDialog
from network_manager.ui.dialogs.intervention_dialog import InterventionDialog
from network_manager.ui.equipment_style import TYPE_ICONS, status_color
from network_manager.ui.formatting import format_datetime
from network_manager.ui.pdf_export import export_equipment, safe_filename
from network_manager.ui.widgets.table_model import Column, ObjectTableModel


def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame(objectName="card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(8)
    layout.addWidget(QLabel(title, objectName="sectionTitle"))
    return card, layout


class EquipmentSheet(QDialog):
    def __init__(self, services: Services, equipment_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self._equipment_id = equipment_id
        self.equipment: Equipment | None = None
        self.changed = False
        self.setMinimumSize(960, 660)

        # ---- en-tête : icône, nom, type et site, statut, bouton Modifier
        self.type_icon = QLabel()
        self.title = QLabel(objectName="sheetTitle")
        self.subtitle = QLabel(objectName="muted")
        self.status = QLabel(objectName="statusBadge")
        edit_button = QPushButton("Modifier l'équipement")
        edit_button.clicked.connect(self.edit_equipment)
        pdf_button = QPushButton("Exporter en PDF")
        pdf_button.setToolTip("Enregistrer la fiche complète (interfaces, historique) dans un fichier PDF")
        pdf_button.clicked.connect(lambda: self.export_pdf())

        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(self.type_icon)
        header.addLayout(titles, stretch=1)
        header.addWidget(self.status)
        header.addWidget(pdf_button)
        header.addWidget(edit_button)

        # ---- deux cartes d'informations côte à côte
        self.values: dict[str, QLabel] = {}
        identification, identification_layout = _card("Identification")
        identification_layout.addLayout(self._info_form(
            [("type", "Type"), ("manufacturer", "Constructeur"), ("model", "Modèle"), ("serial", "N° de série")]))
        identification_layout.addStretch()  # contenu calé en haut de la carte
        location, location_layout = _card("Localisation et suivi")
        location_layout.addLayout(self._info_form(
            [("site", "Site"), ("location", "Emplacement"), ("created", "Ajouté le"),
             ("updated", "Modifié le"), ("last_seen", "Dernière détection")]))
        location_layout.addStretch()
        info_row = QHBoxLayout()
        info_row.setSpacing(12)
        info_row.addWidget(identification)
        info_row.addWidget(location)

        # ---- interfaces réseau
        self.interfaces_model = ObjectTableModel([
            Column("", lambda i: "★" if i.is_primary else "", sort_key=lambda i: int(i.is_primary), empty=""),
            Column("Nom", lambda i: i.name),
            Column("Adresse IP", lambda i: i.ip_address, monospace=True),
            Column("Adresse MAC", lambda i: i.mac_address, monospace=True),
            Column("Adresses IPv6", lambda i: "\n".join(i.ipv6_addresses), monospace=True, empty=""),
            Column("Réseau", lambda i: i.network_cidr, monospace=True),
            Column("VLAN", lambda i: i.vlan_label),
        ], self)
        self.interfaces_table = QTableView()
        self.interfaces_table.setModel(self.interfaces_model)
        self.interfaces_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.interfaces_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.interfaces_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.interfaces_table.setShowGrid(False)
        self.interfaces_table.verticalHeader().hide()
        self.interfaces_table.horizontalHeader().setStretchLastSection(True)
        self.interfaces_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.interfaces_table.setMinimumHeight(150)
        self.interfaces_table.doubleClicked.connect(self.edit_interface)
        self.interfaces_table.selectionModel().selectionChanged.connect(self._update_interface_buttons)

        self.add_interface_button = QPushButton("Ajouter")
        self.edit_interface_button = QPushButton("Modifier")
        self.primary_button = QPushButton("Définir comme principale")
        self.delete_interface_button = QPushButton("Supprimer", objectName="dangerButton")
        self.add_interface_button.clicked.connect(self.add_interface)
        self.edit_interface_button.clicked.connect(self.edit_interface)
        self.primary_button.clicked.connect(self.make_primary)
        self.delete_interface_button.clicked.connect(self.delete_interface)

        interfaces = QWidget()
        interfaces_layout = QVBoxLayout(interfaces)
        interfaces_layout.setContentsMargins(12, 12, 12, 12)
        interface_buttons = QHBoxLayout()
        interface_buttons.addStretch()
        for button in (self.primary_button, self.add_interface_button, self.edit_interface_button,
                       self.delete_interface_button):
            interface_buttons.addWidget(button)
        interfaces_layout.addLayout(interface_buttons)
        interfaces_layout.addWidget(self.interfaces_table)
        self.cables = QLabel(objectName="muted")
        self.cables.setWordWrap(True)
        self.cables.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        interfaces_layout.addWidget(self.cables)

        # ---- historique : interventions (humaines) + modifications (automatiques)
        self.timeline_model = ObjectTableModel([
            Column("Date", lambda t: format_datetime(t.moment) if "T" in t.moment else
                   f"{t.moment[8:10]}/{t.moment[5:7]}/{t.moment[:4]}", sort_key=lambda t: t.moment),
            Column("", lambda t: "Intervention" if t.kind == "intervention" else "Modification", bold=True,
                   color=lambda t: theme.ACCENT if t.kind == "intervention" else theme.TEXT_MUTED),
            Column("Événement", lambda t: t.title),
            Column("Détail", lambda t: t.detail.replace("\n", " · ")),
            Column("Origine", lambda t: t.origin),
        ], self)
        self.timeline_table = QTableView()
        self.timeline_table.setModel(self.timeline_model)
        self.timeline_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.timeline_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.timeline_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.timeline_table.setShowGrid(False)
        self.timeline_table.verticalHeader().hide()
        self.timeline_table.horizontalHeader().setStretchLastSection(True)
        self.timeline_table.doubleClicked.connect(self.edit_intervention)
        self.timeline_table.selectionModel().selectionChanged.connect(self._update_timeline_buttons)

        self.add_intervention_button = QPushButton("Nouvelle intervention", objectName="primaryButton")
        self.edit_intervention_button = QPushButton("Modifier")
        self.delete_intervention_button = QPushButton("Supprimer", objectName="dangerButton")
        self.add_intervention_button.clicked.connect(self.add_intervention)
        self.edit_intervention_button.clicked.connect(self.edit_intervention)
        self.delete_intervention_button.clicked.connect(self.delete_intervention)

        history = QWidget()
        history_layout = QVBoxLayout(history)
        history_layout.setContentsMargins(12, 12, 12, 12)
        history_buttons = QHBoxLayout()
        history_buttons.addWidget(QLabel("Interventions saisies et modifications enregistrées automatiquement.",
                                         objectName="muted"))
        history_buttons.addStretch()
        for button in (self.add_intervention_button, self.edit_intervention_button, self.delete_intervention_button):
            history_buttons.addWidget(button)
        history_layout.addLayout(history_buttons)
        history_layout.addWidget(self.timeline_table)

        self.tabs = QTabWidget()
        self.tabs.addTab(interfaces, "Interfaces réseau")
        self.tabs.addTab(history, "Historique")

        # ---- description et commentaires
        notes, notes_layout = _card("Description et commentaires")
        self.notes = QLabel(objectName="notes")
        self.notes.setWordWrap(True)
        self.notes.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        notes_layout.addWidget(self.notes)

        close_button = QPushButton("Fermer")
        close_button.clicked.connect(self.accept)
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        layout.addLayout(header)
        layout.addLayout(info_row)
        layout.addWidget(self.tabs, stretch=1)
        layout.addWidget(notes)
        layout.addLayout(footer)

        self.reload()

    # ------------------------------------------------------------------ affichage

    def _info_form(self, fields: list[tuple[str, str]]) -> QFormLayout:
        form = QFormLayout()
        form.setVerticalSpacing(6)
        for key, label in fields:
            value = QLabel()
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.values[key] = value
            form.addRow(QLabel(label, objectName="muted"), value)
        return form

    def reload(self) -> None:
        e = self._services.equipment.get(self._equipment_id)
        self.equipment = e
        self.setWindowTitle(f"Fiche équipement – {e.name}")
        self.type_icon.setPixmap(icons.pixmap(TYPE_ICONS[e.type], theme.ACCENT, 30))
        self.title.setText(e.name)
        self.subtitle.setText(" · ".join(part for part in (e.type.label, e.site_name) if part))
        self.status.setText(e.status.label)
        self.status.setStyleSheet(f"color: {status_color(e.status)}; border-color: {status_color(e.status)};")

        values = {
            "type": e.type.label,
            "manufacturer": e.manufacturer,
            "model": e.model,
            "serial": e.serial_number,
            "site": e.site_name,
            "location": e.location,
            "created": format_datetime(e.created_at),
            "updated": format_datetime(e.updated_at),
            "last_seen": format_datetime(e.last_seen_at) if e.last_seen_at else "Jamais détecté",
        }
        for key, value in values.items():
            self.values[key].setText(value or "—")

        self.interfaces_model.set_rows(e.interfaces)
        cables = [link.other_end(e.id) for link in self._services.topology.links_for_equipment(e.id)]
        self.cables.setText(
            "Câbles détectés (LLDP) : " + " · ".join(f"{port} ⇄ {name} ({remote})"
                                                      for _id, port, remote, name in sorted(cables, key=lambda c: c[1]))
            if cables else "Aucun câble détecté par LLDP (Cartographie → « Câbles (LLDP)… »).")
        self.interfaces_table.resizeColumnsToContents()
        self.interfaces_table.resizeRowsToContents()  # une adresse IPv6 par ligne dans la cellule
        timeline = self._services.interventions.timeline(e.id)
        self.timeline_model.set_rows(timeline)
        self.timeline_table.resizeColumnsToContents()
        interventions = sum(1 for t in timeline if t.kind == "intervention")
        self.tabs.setTabText(0, f"Interfaces réseau ({len(e.interfaces)})")
        self.tabs.setTabText(1, f"Historique ({interventions} intervention(s), "
                                f"{len(timeline) - interventions} modification(s))")
        self._update_timeline_buttons()
        notes = [text for text in (e.description, e.comments) if text]
        self.notes.setText("\n\n".join(notes) if notes else "Aucune description ni commentaire.")
        self._update_interface_buttons()

    def selected_interface(self) -> NetworkInterface | None:
        rows = self.interfaces_table.selectionModel().selectedRows()
        return self.interfaces_model.row_object(rows[0].row()) if rows else None

    def _update_interface_buttons(self, *args) -> None:
        interface = self.selected_interface()
        self.edit_interface_button.setEnabled(interface is not None)
        self.delete_interface_button.setEnabled(interface is not None)
        self.primary_button.setEnabled(interface is not None and not interface.is_primary)

    # ------------------------------------------------------------------ actions

    def export_pdf(self, path: str | None = None) -> None:
        if path is None:
            default = safe_filename(f"fiche-{self.equipment.name}") + ".pdf"
            path, _ = QFileDialog.getSaveFileName(self, "Exporter la fiche", default, "Document PDF (*.pdf)")
            if not path:
                return
        export_equipment(self._services, self._equipment_id, path)

    def edit_equipment(self) -> None:
        dialog = EquipmentDialog(self._services, self.equipment, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.changed = True
            self.reload()

    def add_interface(self) -> None:
        dialog = InterfaceDialog(self._services, self.equipment, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.changed = True
            self.reload()

    def edit_interface(self, *args) -> None:
        interface = self.selected_interface()
        if interface is None:
            return
        dialog = InterfaceDialog(self._services, self.equipment, interface, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.changed = True
            self.reload()

    def make_primary(self) -> None:
        interface = self.selected_interface()
        if interface is None:
            return
        self._services.equipment.set_primary_interface(interface.id)
        self.changed = True
        self.reload()

    def delete_interface(self) -> None:
        interface = self.selected_interface()
        if interface is None or not self.confirm(f"Supprimer l'interface « {interface.name} » ?"):
            return
        try:
            self._services.equipment.delete_interface(interface.id)
        except DomainError as exc:
            QMessageBox.warning(self, "Suppression impossible", str(exc))
            return
        self.changed = True
        self.reload()

    def selected_timeline_entry(self) -> TimelineEntry | None:
        rows = self.timeline_table.selectionModel().selectedRows()
        return self.timeline_model.row_object(rows[0].row()) if rows else None

    def _update_timeline_buttons(self, *args) -> None:
        entry = self.selected_timeline_entry()
        is_intervention = entry is not None and entry.intervention_id is not None
        self.edit_intervention_button.setEnabled(is_intervention)
        self.delete_intervention_button.setEnabled(is_intervention)

    def add_intervention(self) -> None:
        dialog = InterventionDialog(self._services, equipment_id=self._equipment_id, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.reload()

    def edit_intervention(self, *args) -> None:
        entry = self.selected_timeline_entry()
        if entry is None or entry.intervention_id is None:
            return  # les modifications automatiques ne se modifient pas : c'est un journal
        intervention = self._services.interventions.get(entry.intervention_id)
        if InterventionDialog(self._services, intervention, parent=self).exec() == QDialog.DialogCode.Accepted:
            self.reload()

    def delete_intervention(self) -> None:
        entry = self.selected_timeline_entry()
        if entry is None or entry.intervention_id is None:
            return
        if self.confirm(f"Supprimer l'intervention « {entry.title} » ?"):
            self._services.interventions.delete(entry.intervention_id)
            self.reload()

    def confirm(self, text: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Confirmer la suppression")
        box.setText(text)
        delete_button = box.addButton("Supprimer", QMessageBox.ButtonRole.DestructiveRole)
        cancel_button = box.addButton("Annuler", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel_button)
        box.exec()
        return box.clickedButton() is delete_button
