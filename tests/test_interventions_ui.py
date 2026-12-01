from PySide6.QtCore import QDate

from network_manager.domain.models import EquipmentType as T
from network_manager.domain.models import InterventionResult as R
from network_manager.domain.models import InterventionType as IT
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.intervention_service import InterventionInput
from network_manager.ui.dialogs.equipment_sheet import EquipmentSheet
from network_manager.ui.dialogs.intervention_dialog import InterventionDialog
from network_manager.ui.pages.interventions_page import InterventionsPage
from network_manager.ui.widgets import combo


def _equipment(services, site):
    return services.equipment.create(EquipmentInput(name="SW-CORE", type=T.SWITCH, site_id=site.id),
                                     InterfaceInput(name="mgmt", ip_address="10.0.0.2"))


def test_dialog_from_sheet_locks_equipment(qtbot, services, albi):
    switch = _equipment(services, albi)
    dialog = InterventionDialog(services, equipment_id=switch.id)
    qtbot.addWidget(dialog)
    assert not dialog.equipment.isEnabled()

    dialog.date.setDate(QDate(2026, 11, 28))
    combo.select(dialog.type, IT.REPLACEMENT)
    dialog.description.setPlainText("Remplacement du bloc d'alimentation")
    dialog.technician.setText("Camille")
    dialog.submit()

    assert dialog.saved.performed_on == "2026-11-28"
    assert dialog.saved.type == IT.REPLACEMENT


def test_dialog_requires_description(qtbot, services, albi):
    switch = _equipment(services, albi)
    dialog = InterventionDialog(services, equipment_id=switch.id)
    qtbot.addWidget(dialog)
    dialog.submit()
    assert dialog.field_error("description") == "Décrivez l'intervention"


def test_sheet_history_tab(qtbot, services, albi):
    switch = _equipment(services, albi)
    services.interventions.create(InterventionInput(switch.id, "2026-11-28", IT.INCIDENT, "Port 12 hors service"))
    sheet = EquipmentSheet(services, switch.id)
    qtbot.addWidget(sheet)

    kinds = [sheet.timeline_model.row_object(r).kind for r in range(sheet.timeline_model.rowCount())]
    assert kinds.count("intervention") == 1
    assert kinds.count("modification") == 2  # création de l'équipement + ajout de l'interface
    assert sheet.tabs.tabText(1).startswith("Historique (1 intervention")

    sheet.timeline_table.selectRow(kinds.index("modification"))
    assert not sheet.edit_intervention_button.isEnabled()  # le journal automatique n'est pas modifiable
    sheet.timeline_table.selectRow(kinds.index("intervention"))
    assert sheet.edit_intervention_button.isEnabled()


def test_interventions_page_filters(qtbot, services, albi):
    switch = _equipment(services, albi)
    services.interventions.create(InterventionInput(switch.id, "2026-11-01", IT.MAINTENANCE, "Mise à jour IOS"))
    services.interventions.create(InterventionInput(switch.id, "2026-11-20", IT.INCIDENT, "Boucle réseau",
                                                    result=R.PENDING))
    page = InterventionsPage(services)
    qtbot.addWidget(page)
    page.refresh()
    assert page.model.rowCount() == 2
    assert page.model.index(0, 0).data() == "20/11/2026"  # la plus récente en premier

    combo.select(page.result_filter, R.PENDING)
    assert [page.model.row_object(r).description for r in range(page.model.rowCount())] == ["Boucle réseau"]
