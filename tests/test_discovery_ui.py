"""Tests de la page Network Discovery avec un réseau simulé (aucun paquet envoyé)."""

from ipaddress import IPv4Address

import pytest

from network_manager.discovery.interfaces import LocalInterface
from network_manager.domain.models import EquipmentType as T
from network_manager.domain.models import MatchStatus as M
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.network_service import NetworkInput
from network_manager.ui.dialogs.import_dialog import ImportDialog
from network_manager.ui.pages.discovery_page import DiscoveryPage
from network_manager.ui.widgets import combo

INTERFACE = LocalInterface("Ethernet", IPv4Address("192.168.1.15"), IPv4Address("255.255.255.0"),
                           "AA:BB:CC:00:00:15", True)
DEVICES = {
    "192.168.1.1": "00:00:0C:00:00:01",   # Cisco, déjà dans l'inventaire
    "192.168.1.20": "3C:52:82:00:00:20",  # nouveau
    "192.168.1.30": "3C:52:82:00:00:30",  # nouveau
}


class FakeProvider:
    name = "Simulation"

    def probe(self, address):
        return DEVICES.get(str(address))


@pytest.fixture
def page(qtbot, services, albi):
    services.networks.create(NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24"))
    services.equipment.create(EquipmentInput(name="RTR-01", type=T.ROUTER, site_id=albi.id),
                              InterfaceInput(ip_address="192.168.1.1", mac_address="00:00:0C:00:00:01"))
    page = DiscoveryPage(services, provider_factory=FakeProvider, interfaces_provider=lambda: [INTERFACE],
                         resolve_names=False, neighbors_provider=lambda: [])  # pas de vraie requête DNS pendant les tests
    qtbot.addWidget(page)
    page.show()
    return page


def _run_scan(qtbot, page):
    with qtbot.waitSignal(page.message, timeout=15000):
        page.scan_button.click()


def test_interface_and_site_are_prefilled(page, albi):
    assert page.range_edit.text() == "192.168.1.0/24"
    assert combo.value(page.site_choice) == albi.id  # site déduit du réseau qui contient l'IP du PC
    assert "254 adresses" in page.range_info.text()


def test_out_of_range_is_refused_before_scanning(page):
    page.range_edit.setText("192.168.5.0/24")
    assert not page.scan_button.isEnabled()
    assert "réseau local" in page.range_info.text()


def test_scan_runs_in_thread_and_shows_reconciled_results(qtbot, page):
    _run_scan(qtbot, page)
    statuses = {page.model.row_object(r).ip_address: page.model.row_object(r).status
                for r in range(page.model.rowCount())}
    assert statuses == {"192.168.1.1": M.KNOWN, "192.168.1.20": M.NEW, "192.168.1.30": M.NEW}
    assert page.current_scan.hosts_found == 3
    assert page.current_scan.addresses_scanned == 254
    vendor = next(page.model.row_object(r).vendor for r in range(page.model.rowCount())
                  if page.model.row_object(r).ip_address == "192.168.1.1")
    assert vendor == "Cisco Systems, Inc"


def test_select_new_and_import(qtbot, page, services, albi):
    _run_scan(qtbot, page)
    page.select_new()
    rows = page.selected_rows()
    assert sorted(r.ip_address for r in rows) == ["192.168.1.20", "192.168.1.30"]

    dialog = ImportDialog(services, rows, albi.id, page)
    qtbot.addWidget(dialog)
    dialog.name_edits[0].setText("PRN-ACCUEIL")
    combo.select(dialog.type_combos[0], T.PRINTER)
    dialog.submit()

    assert dialog.done_count == 2
    names = {e.name for e in services.equipment.list()}
    assert {"PRN-ACCUEIL", "Appareil 192.168.1.30"} <= names
    page._load_rows()
    assert all(page.model.row_object(r).status == M.KNOWN for r in range(page.model.rowCount()))


def test_status_filter(qtbot, page):
    _run_scan(qtbot, page)
    combo.select(page.status_filter, M.NEW)
    assert page.model.rowCount() == 2


class ProviderSeeingItself(FakeProvider):
    """Comme Windows : le PC qui scanne répond à sa propre requête ARP."""

    def probe(self, address):
        return INTERFACE.mac_address if address == INTERFACE.address else super().probe(address)


def test_scanning_pc_is_labelled(qtbot, page):
    page._provider_factory = ProviderSeeingItself
    _run_scan(qtbot, page)
    details = {page.model.row_object(r).ip_address: page.detail(page.model.row_object(r))
               for r in range(page.model.rowCount())}
    assert details["192.168.1.15"] == "Ce PC (appareil qui lance le scan)"
    assert details["192.168.1.20"] == ""
    assert details["192.168.1.1"] == "« RTR-01 »"
