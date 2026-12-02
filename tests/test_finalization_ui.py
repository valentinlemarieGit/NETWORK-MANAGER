"""Écrans de la phase 9 : import CSV et paramètres."""

from network_manager.db.migrations import load_migrations
from network_manager.domain.models import EquipmentType as T
from network_manager.services.equipment_service import EquipmentInput
from network_manager.ui.dialogs.csv_import_dialog import EQUIPMENT_COLUMNS, INTERVENTION_COLUMNS, CsvImportDialog
from network_manager.ui.pages.interventions_page import InterventionsPage
from network_manager.ui.pages.settings_page import SettingsPage


def test_csv_import_dialog_imports_valid_rows(qtbot, services, albi, tmp_path):
    path = tmp_path / "import.csv"
    path.write_text("nom;type;site\nPC-1;Ordinateur;ALB\nBAD;?;ALB\n", encoding="utf-8-sig")
    dialog = CsvImportDialog(services.csv.preview(path), EQUIPMENT_COLUMNS, services.csv.apply)
    qtbot.addWidget(dialog)
    assert dialog.import_button.text() == "Importer 1 ligne(s)"

    dialog.submit()
    assert dialog.created == 1
    assert [e.name for e in services.equipment.list()] == ["PC-1"]


def test_intervention_csv_import_from_page(qtbot, services, albi, tmp_path, monkeypatch):
    services.equipment.create(EquipmentInput(name="SW-CORE", type=T.SWITCH, site_id=albi.id))
    path = tmp_path / "interventions.csv"
    path.write_text("equipement;date;type;description\n"
                    "SW-CORE;28/11/2026;Maintenance;Mise à jour IOS\n"
                    "INCONNU;28/11/2026;Maintenance;X\n", encoding="utf-8-sig")
    page = InterventionsPage(services)
    qtbot.addWidget(page)
    page.refresh()

    opened = []

    def fake_exec(dialog):
        opened.append(dialog)
        dialog.submit()  # l'utilisateur clique sur « Importer 1 ligne(s) »

    monkeypatch.setattr("network_manager.ui.pages.interventions_page.QFileDialog.getOpenFileName",
                        lambda *args: (str(path), ""))
    monkeypatch.setattr(CsvImportDialog, "exec", fake_exec)
    page.import_csv()

    assert opened[0].import_button.text() == "Importer 1 ligne(s)"
    assert page.model.rowCount() == 1
    assert len(INTERVENTION_COLUMNS) == 5


def test_settings_page_shows_database_info(qtbot, services):
    page = SettingsPage(services)
    qtbot.addWidget(page)
    page.show()
    assert page.path_label.text().endswith("test.db")
    latest = load_migrations()[-1].version
    assert page.version_label.text().startswith(f"version {latest}")
