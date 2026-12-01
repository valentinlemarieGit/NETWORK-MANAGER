"""Tests de l'interface de l'inventaire (pytest-qt)."""

import pytest

from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.network_service import NetworkInput
from network_manager.services.vlan_service import VlanInput
from network_manager.ui.dialogs.equipment_dialog import EquipmentDialog
from network_manager.ui.dialogs.equipment_sheet import EquipmentSheet
from network_manager.ui.dialogs.interface_dialog import InterfaceDialog
from network_manager.ui.pages.inventory_page import InventoryPage
from network_manager.ui.pages.networks_page import NetworksPage
from network_manager.ui.widgets import combo


@pytest.fixture
def lan(services, albi):
    vlan = services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Admin"))
    return services.networks.create(NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24", vlan_id=vlan.id))


@pytest.fixture
def equipment(services, albi, lan):
    pc = services.equipment.create(
        EquipmentInput(name="PC-01", type=T.COMPUTER, status=S.ACTIVE, site_id=albi.id),
        InterfaceInput(ip_address="192.168.1.12", mac_address="AA:BB:CC:00:11:22"),
    )
    services.equipment.create(EquipmentInput(name="PRN-01", type=T.PRINTER, status=S.MAINTENANCE, site_id=albi.id))
    return pc


def test_inventory_lists_primary_interface(qtbot, services, equipment):
    page = InventoryPage(services)
    qtbot.addWidget(page)
    page.refresh()

    assert page.model.rowCount() == 2
    row = next(r for r in range(page.model.rowCount()) if page.model.row_object(r).name == "PC-01")
    texts = [page.model.index(row, c).data() for c in range(page.model.columnCount())]
    assert texts == ["PC-01", "Ordinateur", "192.168.1.12", "AA:BB:CC:00:11:22", "Site Albi",
                     "192.168.1.0/24", "10", "Actif"]


def test_inventory_type_filter(qtbot, services, equipment):
    page = InventoryPage(services)
    qtbot.addWidget(page)
    page.refresh()
    combo.select(page.type_filter, T.PRINTER)  # déclenche refresh via le signal
    assert [page.model.row_object(r).name for r in range(page.model.rowCount())] == ["PRN-01"]

    page.reset_filters()
    assert page.model.rowCount() == 2


def test_equipment_dialog_creates_equipment_with_interface(qtbot, services, albi, lan):
    dialog = EquipmentDialog(services, default_site_id=albi.id)
    qtbot.addWidget(dialog)
    dialog.name.setText("SRV-01")
    combo.select(dialog.type, T.SERVER)
    dialog.interface.ip.setText("192.168.1.50")
    assert "192.168.1.0/24" in dialog.interface.ip_hint.text()  # réseau détecté en direct

    dialog.submit()
    assert dialog.saved.primary_interface.network_cidr == "192.168.1.0/24"
    assert dialog.saved.primary_interface.vlan_number == 10


def test_equipment_dialog_shows_interface_errors(qtbot, services, albi, equipment):
    dialog = EquipmentDialog(services, default_site_id=albi.id)
    qtbot.addWidget(dialog)
    dialog.name.setText("PC-02")
    dialog.interface.mac.setText("aa-bb-cc-00-11-22")
    dialog.submit()
    assert "PC-01" in dialog.field_error("interface.mac_address")


def test_random_mac_warning(qtbot, services):
    dialog = EquipmentDialog(services)
    qtbot.addWidget(dialog)
    dialog.interface.mac.setText("DA:A1:19:00:00:01")
    assert not dialog.interface.mac_hint.isHidden()


def test_sheet_shows_interfaces_and_adds_one(qtbot, services, equipment):
    sheet = EquipmentSheet(services, equipment.id)
    qtbot.addWidget(sheet)
    assert sheet.title.text() == "PC-01"
    assert sheet.interfaces_model.rowCount() == 1

    dialog = InterfaceDialog(services, sheet.equipment, parent=sheet)
    qtbot.addWidget(dialog)
    assert not dialog.primary.isChecked()  # l'équipement a déjà une interface principale
    dialog.fields.name.setText("Wi-Fi")
    dialog.fields.mac.setText("00:11:22:33:44:55")
    dialog.submit()
    sheet.reload()
    assert sheet.interfaces_model.rowCount() == 2


def test_networks_details_list_equipment(qtbot, services, lan, equipment):
    page = NetworksPage(services)
    qtbot.addWidget(page)
    page.refresh()
    page.select_id(lan.id)
    assert "PC-01" in page.details.values["equipment"].text()
