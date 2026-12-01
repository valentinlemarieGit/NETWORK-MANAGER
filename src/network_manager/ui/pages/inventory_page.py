from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QToolButton,
    QWidget,
)

from network_manager.domain.errors import DomainError
from network_manager.domain.models import Equipment, EquipmentStatus, EquipmentType
from network_manager.ui.dialogs.csv_import_dialog import EQUIPMENT_COLUMNS, CsvImportDialog
from network_manager.repositories.equipment_repository import EquipmentFilter
from network_manager.services import Services
from network_manager.ui.dialogs.equipment_dialog import EquipmentDialog
from network_manager.ui.dialogs.equipment_sheet import EquipmentSheet
from network_manager.ui.equipment_style import status_color, type_icon
from network_manager.ui.widgets import combo
from network_manager.ui.widgets.crud_page import CrudPage
from network_manager.ui.widgets.site_filter import SiteFilter
from network_manager.ui.widgets.table_model import Column


def _primary_ip_num(e: Equipment) -> int:
    interface = e.primary_interface
    return interface.ip_num if interface and interface.ip_address else -1


class InventoryPage(CrudPage):
    """Inventaire : un équipement par ligne, avec son interface principale.

    Double-clic ou « Ouvrir la fiche » : fiche détaillée avec toutes les interfaces.
    """

    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        self._services = services
        self.site_filter = SiteFilter(services.sites)
        self.network_filter = QComboBox()
        self.vlan_filter = QComboBox()
        self.type_filter = QComboBox()
        self.status_filter = QComboBox()
        self.sheet_button = QPushButton("Ouvrir la fiche")
        super().__init__(parent)

        combo.fill(self.type_filter, [("Tous les types", None)] + [(t.label, t) for t in EquipmentType])
        combo.fill(self.status_filter, [("Tous les statuts", None)] + [(s.label, s) for s in EquipmentStatus])
        for widget in (self.site_filter, self.network_filter, self.vlan_filter, self.type_filter, self.status_filter):
            widget.currentIndexChanged.connect(self.refresh)
        self.sheet_button.clicked.connect(lambda: self.open_sheet(self.selected()))

    def columns(self) -> list[Column]:
        def interface_value(attribute):
            return lambda e: getattr(e.primary_interface, attribute) if e.primary_interface else None

        return [
            Column("Nom", lambda e: e.name, icon=lambda e: type_icon(e.type), bold=True,
                   sort_key=lambda e: e.name.lower()),
            Column("Type", lambda e: e.type.label),
            Column("Adresse IP", interface_value("ip_address"), monospace=True, sort_key=_primary_ip_num),
            Column("Adresse MAC", interface_value("mac_address"), monospace=True),
            Column("Site", lambda e: e.site_name),
            Column("Réseau", interface_value("network_cidr"), monospace=True),
            Column("VLAN", interface_value("vlan_number"), sort_key=lambda e: (
                e.primary_interface.vlan_number if e.primary_interface and e.primary_interface.vlan_number else -1)),
            Column("Statut", lambda e: e.status.label, color=lambda e: status_color(e.status)),
        ]

    # ------------------------------------------------------------------ filtres

    def filter_bar(self) -> QWidget:
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Filtres", objectName="muted"))
        for widget in (self.site_filter, self.network_filter, self.vlan_filter, self.type_filter, self.status_filter):
            widget.setMinimumWidth(150)
            layout.addWidget(widget)
        layout.addStretch()
        reset = QPushButton("Réinitialiser")
        reset.clicked.connect(self.reset_filters)
        layout.addWidget(reset)
        return bar

    def reset_filters(self) -> None:
        for widget in (self.site_filter, self.network_filter, self.vlan_filter, self.type_filter, self.status_filter):
            widget.blockSignals(True)
            widget.setCurrentIndex(0)
            widget.blockSignals(False)
        self.search.clear()
        self.refresh()

    def before_refresh(self) -> None:
        # Les réseaux et VLAN proposés dépendent du site choisi.
        self.site_filter.reload()
        site_id = self.site_filter.site_id()
        show_site = site_id is None
        combo.fill(
            self.network_filter,
            [("Tous les réseaux", None)] + [
                (f"{n.cidr} ({n.site_name})" if show_site else n.label, n.id)
                for n in self._services.networks.list(site_id)],
            selected=combo.value(self.network_filter),
        )
        combo.fill(
            self.vlan_filter,
            [("Tous les VLAN", None)] + [
                (f"VLAN {v.vlan_number} ({v.site_name})" if show_site else v.label, v.id)
                for v in self._services.vlans.list(site_id)],
            selected=combo.value(self.vlan_filter),
        )

    def fetch(self) -> list[Equipment]:
        return self._services.equipment.list(EquipmentFilter(
            site_id=self.site_filter.site_id(),
            network_id=combo.value(self.network_filter),
            vlan_id=combo.value(self.vlan_filter),
            type=combo.value(self.type_filter),
            status=combo.value(self.status_filter),
        ))

    # ------------------------------------------------------------------ actions

    def action_buttons(self) -> list[QPushButton]:
        return [self.sheet_button]

    def add_toolbar_widgets(self, toolbar: QHBoxLayout) -> None:
        """Bouton « CSV » avec un menu : export, import, modèle."""
        button = QToolButton(text="CSV")
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(button)
        menu.addAction("Exporter les équipements…", self.export_csv)
        menu.addAction("Importer des équipements…", self.import_csv)
        menu.addSeparator()
        menu.addAction("Enregistrer le modèle CSV des équipements…", self.save_template)
        button.setMenu(menu)
        toolbar.addWidget(button)

    # ------------------------------------------------------------------ CSV

    def export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Exporter les équipements", "equipements.csv",
                                              "Fichiers CSV (*.csv)")
        if path:
            count = self._services.csv.export(path)
            self.message.emit(f"{count} équipement(s) exporté(s) dans {path}")

    def save_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Modèle CSV des équipements", "modele-equipements.csv",
                                              "Fichiers CSV (*.csv)")
        if path:
            self._services.csv.write_template(path)
            self.message.emit(f"Modèle enregistré : {path}")

    def import_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importer un fichier CSV", "", "Fichiers CSV (*.csv);;Tous (*)")
        if not path:
            return
        try:
            preview = self._services.csv.preview(path)
        except DomainError as exc:
            QMessageBox.warning(self, "Fichier illisible", str(exc))
            return
        dialog = CsvImportDialog(preview, EQUIPMENT_COLUMNS, self._services.csv.apply,
                                 "Importer des équipements (CSV)", self)
        dialog.exec()
        if dialog.created:
            self.message.emit(f"{dialog.created} équipement(s) importé(s) depuis {path}")
            self.refresh()

    def activate(self, obj: Equipment) -> None:
        self.open_sheet(obj)

    def open_sheet(self, obj: Equipment | None) -> None:
        if obj is None:
            return
        sheet = EquipmentSheet(self._services, obj.id, self)
        sheet.exec()
        if sheet.changed:
            self.refresh()

    def create_dialog(self, obj: Equipment | None) -> EquipmentDialog:
        return EquipmentDialog(self._services, obj, default_site_id=self.site_filter.site_id(), parent=self)

    def delete_object(self, obj: Equipment) -> None:
        self._services.equipment.delete(obj.id)

    def delete_warning(self, obj: Equipment) -> str:
        if obj.interface_count:
            return f"Ses {obj.interface_count} interface(s) réseau seront également supprimées."
        return ""

    def describe(self, obj: Equipment) -> str:
        return f"l'équipement {obj.name}"

    def empty_text(self) -> str:
        return ("Aucun équipement ne correspond à ces critères.\n"
                "Cliquez sur « Ajouter » pour inventorier un équipement.")
