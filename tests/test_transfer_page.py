"""Page Import / Export : CSV équipements et interventions séparés, cartographie en PDF."""

import pytest

from network_manager.domain.models import EquipmentType as T
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.mapping_service import GroupBy
from network_manager.ui.dialogs.csv_import_dialog import CsvImportDialog
from network_manager.ui.main_window import MainWindow
from network_manager.ui.pages.transfer_page import ImportExportPage
from network_manager.ui.widgets import combo


@pytest.fixture
def page(qtbot, services, albi):
    services.equipment.create(EquipmentInput(name="RTR-01", type=T.ROUTER, site_id=albi.id),
                              InterfaceInput(ip_address="192.168.1.1", mac_address="00:1A:2B:00:00:01"))
    page = ImportExportPage(services)
    qtbot.addWidget(page)
    page.show()
    return page


def _save_as(monkeypatch, path):
    monkeypatch.setattr("network_manager.ui.csv_actions.QFileDialog.getSaveFileName",
                        lambda *args, **kwargs: (str(path), ""))


def test_page_is_in_the_menu_before_settings(qtbot, tmp_path, services):
    window = MainWindow(tmp_path / "test.db", services)
    qtbot.addWidget(window)
    labels = [window.navigation.item(i).text() for i in range(window.navigation.count())]
    assert labels[-2:] == ["Import / Export", "Paramètres"]


def test_equipment_and_interventions_are_two_separate_files(page, monkeypatch, tmp_path):
    messages = []
    page.message.connect(messages.append)
    buttons = {b.text(): b for b in page.findChildren(type(page.map_button))}

    _save_as(monkeypatch, tmp_path / "equipements.csv")
    buttons["Exporter les équipements…"].click()
    _save_as(monkeypatch, tmp_path / "interventions.csv")
    buttons["Exporter les interventions…"].click()

    equipment = (tmp_path / "equipements.csv").read_text(encoding="utf-8-sig")
    interventions = (tmp_path / "interventions.csv").read_text(encoding="utf-8-sig")
    assert equipment.startswith("nom;type;statut") and "RTR-01" in equipment
    assert interventions.startswith("equipement;site;numero_serie") and "RTR-01" not in interventions
    assert messages[0].startswith("1 équipement(s) exporté(s)")
    assert messages[1].startswith("0 intervention(s) exportée(s)")


def test_import_uses_the_preview_of_the_right_file(page, services, monkeypatch, tmp_path):
    source = tmp_path / "nouveaux.csv"
    source.write_text("nom;type;site;adresse_ip\nSW-02;Switch;ALB;192.168.1.2\n", encoding="utf-8")
    monkeypatch.setattr("network_manager.ui.csv_actions.QFileDialog.getOpenFileName",
                        lambda *args, **kwargs: (str(source), ""))
    seen = []

    def fake_exec(dialog):
        seen.append(dialog.windowTitle())
        dialog.submit()

    monkeypatch.setattr(CsvImportDialog, "exec", fake_exec)
    buttons = {b.text(): b for b in page.findChildren(type(page.map_button))}
    buttons["Importer des équipements…"].click()
    assert seen == ["Importer des équipements (CSV)"]
    assert {e.name for e in services.equipment.list()} == {"RTR-01", "SW-02"}


def test_map_pdf_general_view_or_selected_site(page, albi, tmp_path):
    assert [page.map_choice.itemText(i) for i in range(page.map_choice.count())] == [
        "Vue générale (tous les sites)", albi.label]
    assert not page.group_choice.isEnabled()  # le regroupement n'a pas de sens en vue générale

    page.export_map(str(tmp_path / "generale.pdf"))
    combo.select(page.map_choice, albi.id)
    assert page.group_choice.isEnabled()
    combo.select(page.group_choice, GroupBy.VLAN)
    page.export_map(str(tmp_path / "albi.pdf"))

    for name in ("generale.pdf", "albi.pdf"):
        data = (tmp_path / name).read_bytes()
        assert data.startswith(b"%PDF") and len(data) > 1000
