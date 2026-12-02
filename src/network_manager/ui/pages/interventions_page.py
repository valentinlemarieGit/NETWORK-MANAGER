from __future__ import annotations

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
from network_manager.domain.models import Intervention, InterventionResult, InterventionType
from network_manager.ui import theme
from network_manager.ui.dialogs.csv_import_dialog import INTERVENTION_COLUMNS, CsvImportDialog
from network_manager.repositories.intervention_repository import InterventionFilter
from network_manager.services import Services
from network_manager.ui.dialogs.equipment_sheet import EquipmentSheet
from network_manager.ui.dialogs.intervention_dialog import InterventionDialog
from network_manager.ui.equipment_style import type_icon
from network_manager.ui.widgets import combo
from network_manager.ui.widgets.crud_page import CrudPage
from network_manager.ui.widgets.site_filter import SiteFilter
from network_manager.ui.widgets.table_model import Column

RESULT_ROLES = {
    InterventionResult.SUCCESS: "SUCCESS",
    InterventionResult.PARTIAL: "WARNING",
    InterventionResult.FAILURE: "DANGER",
    InterventionResult.PENDING: "ACCENT",
}


def result_color(result: InterventionResult) -> str:
    return getattr(theme, RESULT_ROLES[result])


def _first_line(text: str) -> str:
    line = text.splitlines()[0] if text else ""
    return line if len(line) <= 90 else line[:89] + "…"


class InterventionsPage(CrudPage):
    """Toutes les interventions, de la plus récente à la plus ancienne."""

    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        self._services = services
        self.site_filter = SiteFilter(services.sites)
        self.type_filter = QComboBox()
        self.result_filter = QComboBox()
        self.sheet_button = QPushButton("Fiche de l'équipement")
        super().__init__(parent)
        combo.fill(self.type_filter, [("Tous les types", None)] + [(t.label, t) for t in InterventionType])
        combo.fill(self.result_filter, [("Tous les résultats", None)] + [(r.label, r) for r in InterventionResult])
        for widget in (self.site_filter, self.type_filter, self.result_filter):
            widget.currentIndexChanged.connect(self.refresh)
        self.sheet_button.clicked.connect(self.open_sheet)

    def columns(self) -> list[Column]:
        return [
            Column("Date", lambda i: f"{i.performed_on[8:10]}/{i.performed_on[5:7]}/{i.performed_on[:4]}",
                   sort_key=lambda i: i.performed_on),
            Column("Équipement", lambda i: i.equipment_name, icon=lambda i: type_icon(i.equipment_type), bold=True),
            Column("Site", lambda i: i.site_name),
            Column("Type", lambda i: i.type.label),
            Column("Technicien", lambda i: i.technician),
            Column("Résultat", lambda i: i.result.label, color=lambda i: result_color(i.result)),
            Column("Description", lambda i: _first_line(i.description)),
        ]

    def add_toolbar_widgets(self, toolbar: QHBoxLayout) -> None:
        """Bouton « CSV » : les interventions ont leur propre fichier, distinct des équipements."""
        button = QToolButton(text="CSV")
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(button)
        menu.addAction("Exporter les interventions affichées…", self.export_csv)
        menu.addAction("Importer des interventions…", self.import_csv)
        menu.addSeparator()
        menu.addAction("Enregistrer le modèle CSV des interventions…", self.save_template)
        button.setMenu(menu)
        toolbar.addWidget(button)

    def _criteria(self) -> InterventionFilter:
        return InterventionFilter(
            site_id=self.site_filter.site_id(),
            type=combo.value(self.type_filter),
            result=combo.value(self.result_filter),
        )

    def export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Exporter les interventions", "interventions.csv",
                                              "Fichiers CSV (*.csv)")
        if path:
            count = self._services.intervention_csv.export(path, self._criteria())
            self.message.emit(f"{count} intervention(s) exportée(s) dans {path}")

    def save_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Modèle CSV des interventions", "modele-interventions.csv",
                                              "Fichiers CSV (*.csv)")
        if path:
            self._services.intervention_csv.write_template(path)
            self.message.emit(f"Modèle enregistré : {path}")

    def import_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importer des interventions", "",
                                              "Fichiers CSV (*.csv);;Tous (*)")
        if not path:
            return
        try:
            preview = self._services.intervention_csv.preview(path)
        except DomainError as exc:
            QMessageBox.warning(self, "Fichier illisible", str(exc))
            return
        dialog = CsvImportDialog(preview, INTERVENTION_COLUMNS, self._services.intervention_csv.apply,
                                 "Importer des interventions (CSV)", self)
        dialog.exec()
        if dialog.created:
            self.message.emit(f"{dialog.created} intervention(s) importée(s) depuis {path}")
            self.refresh()

    def filter_bar(self) -> QWidget:
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Filtres", objectName="muted"))
        for widget in (self.site_filter, self.type_filter, self.result_filter):
            widget.setMinimumWidth(180)
            layout.addWidget(widget)
        layout.addStretch()
        return bar

    def action_buttons(self) -> list[QPushButton]:
        return [self.sheet_button]

    def before_refresh(self) -> None:
        self.site_filter.reload()

    def fetch(self) -> list[Intervention]:
        return self._services.interventions.list(self._criteria())

    def create_dialog(self, obj: Intervention | None) -> InterventionDialog:
        return InterventionDialog(self._services, obj, parent=self)

    def delete_object(self, obj: Intervention) -> None:
        self._services.interventions.delete(obj.id)

    def describe(self, obj: Intervention) -> str:
        return f"l'intervention « {obj.type.label} » du {obj.performed_on} sur {obj.equipment_name}"

    def empty_text(self) -> str:
        return ("Aucune intervention enregistrée.\nCliquez sur « Ajouter », ou ouvrez la fiche d'un équipement "
                "depuis l'inventaire.")

    def open_sheet(self) -> None:
        obj = self.selected()
        if obj is not None:
            EquipmentSheet(self._services, obj.equipment_id, self).exec()
            self.refresh()
