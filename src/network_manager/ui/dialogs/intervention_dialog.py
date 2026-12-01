from __future__ import annotations

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import QComboBox, QCompleter, QDateEdit, QLineEdit, QPlainTextEdit, QWidget

from network_manager.domain.models import Intervention, InterventionResult, InterventionType
from network_manager.services import Services
from network_manager.services.intervention_service import InterventionInput
from network_manager.ui.equipment_style import type_icon
from network_manager.ui.widgets import combo
from network_manager.ui.widgets.form_dialog import FormDialog


class InterventionDialog(FormDialog):
    """Création ou modification d'une intervention.

    Ouvert depuis la fiche d'un équipement, l'équipement est imposé (liste verrouillée).
    """

    def __init__(self, services: Services, intervention: Intervention | None = None,
                 equipment_id: int | None = None, parent: QWidget | None = None) -> None:
        super().__init__("Modifier l'intervention" if intervention else "Nouvelle intervention", parent)
        self._services = services
        self._intervention = intervention
        self.saved: Intervention | None = None

        self.equipment = self.add_field("equipment_id", "Équipement", QComboBox(), required=True)
        self.equipment.addItem("Choisir un équipement…", None)
        for e in services.equipment.list():
            self.equipment.addItem(type_icon(e.type), f"{e.name}" + (f"  ({e.site_name})" if e.site_name else ""), e.id)
        # Liste « recherchable » : on tape quelques lettres pour filtrer les équipements.
        self.equipment.setEditable(True)
        self.equipment.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.equipment.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.equipment.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)

        self.date = self.add_field("performed_on", "Date", QDateEdit(calendarPopup=True), required=True)
        self.date.setDisplayFormat("dd/MM/yyyy")
        self.date.setDate(QDate.currentDate())

        self.type = self.add_field("type", "Type", QComboBox(), required=True)
        combo.fill(self.type, [(t.label, t) for t in InterventionType])
        self.description = self.add_field("description", "Description", QPlainTextEdit(), required=True)
        self.description.setFixedHeight(90)
        self.description.setPlaceholderText("Ce qui a été fait, et pourquoi.")

        self.technician = self.add_field("technician", "Technicien", QLineEdit())
        # Autocomplétion avec les noms déjà saisis : évite « Valentin » / « valentin » / « V. Lemarié ».
        completer = QCompleter(services.interventions.technicians(), self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.technician.setCompleter(completer)

        self.result = self.add_field("result", "Résultat", QComboBox(), required=True)
        combo.fill(self.result, [(r.label, r) for r in InterventionResult], selected=InterventionResult.SUCCESS)
        self.comments = self.add_field("comments", "Commentaires", QPlainTextEdit())
        self.comments.setFixedHeight(64)

        selected_equipment = intervention.equipment_id if intervention else equipment_id
        combo.select(self.equipment, selected_equipment)
        if equipment_id is not None and intervention is None:
            self.equipment.setEnabled(False)  # ouvert depuis la fiche : l'équipement est imposé
        if intervention:
            self.date.setDate(QDate.fromString(intervention.performed_on, "yyyy-MM-dd"))
            combo.select(self.type, intervention.type)
            combo.select(self.result, intervention.result)
            self.description.setPlainText(intervention.description)
            self.technician.setText(intervention.technician or "")
            self.comments.setPlainText(intervention.comments or "")

    def save(self) -> None:
        # Une saisie libre qui ne correspond à aucun équipement donne une valeur nulle.
        index = self.equipment.findText(self.equipment.currentText())
        equipment_id = self.equipment.itemData(index) if index >= 0 else None
        data = InterventionInput(
            equipment_id=equipment_id,
            performed_on=self.date.date().toString("yyyy-MM-dd"),
            type=combo.value(self.type),
            description=self.description.toPlainText(),
            result=combo.value(self.result),
            technician=self.technician.text(),
            comments=self.comments.toPlainText(),
        )
        if self._intervention:
            self.saved = self._services.interventions.update(self._intervention.id, data)
        else:
            self.saved = self._services.interventions.create(data)
