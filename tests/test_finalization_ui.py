"""Écrans de la phase 9 : import CSV et paramètres."""

from network_manager.ui.dialogs.csv_import_dialog import CsvImportDialog
from network_manager.ui.pages.settings_page import SettingsPage


def test_csv_import_dialog_imports_valid_rows(qtbot, services, albi, tmp_path):
    path = tmp_path / "import.csv"
    path.write_text("nom;type;site\nPC-1;Ordinateur;ALB\nBAD;?;ALB\n", encoding="utf-8-sig")
    dialog = CsvImportDialog(services, services.csv.preview(path))
    qtbot.addWidget(dialog)
    assert dialog.import_button.text() == "Importer 1 ligne(s)"

    dialog.submit()
    assert dialog.created == 1
    assert [e.name for e in services.equipment.list()] == ["PC-1"]


def test_settings_page_shows_database_info(qtbot, services):
    page = SettingsPage(services)
    qtbot.addWidget(page)
    page.show()
    assert page.path_label.text().endswith("test.db")
    assert page.version_label.text().startswith("version 5")
