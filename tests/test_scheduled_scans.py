"""Scans automatiques : paramètres enregistrés, déclenchement, garde-fous, alerte du menu."""

from ipaddress import IPv4Address

import pytest

from network_manager.discovery.interfaces import LocalInterface
from network_manager.domain.errors import ValidationError
from network_manager.domain.models import EquipmentType as T
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.settings_service import ScanSchedule
from network_manager.ui.main_window import MainWindow
from network_manager.ui.pages.discovery_page import DiscoveryPage
from network_manager.ui.widgets import combo

ETHERNET = LocalInterface("Ethernet", IPv4Address("192.168.1.15"), IPv4Address("255.255.255.0"), None, True)
WIFI_ELSEWHERE = LocalInterface("Wi-Fi", IPv4Address("10.20.0.7"), IPv4Address("255.255.255.0"), None, True)


class FakeProvider:
    name = "Simulation"

    def probe(self, address):
        return {"192.168.1.1": "00:00:0C:00:00:01", "192.168.1.50": "3C:52:82:00:00:50"}.get(str(address))


# ---------------------------------------------------------------- paramètres

def test_schedule_is_saved_in_the_database(services, albi):
    assert not services.settings.schedule().enabled
    services.settings.save_schedule(ScanSchedule(30, "192.168.1.0/24", albi.id))
    assert services.settings.schedule() == ScanSchedule(30, "192.168.1.0/24", albi.id)

    services.settings.save_schedule(ScanSchedule())
    assert services.settings.schedule() == ScanSchedule()


def test_unknown_interval_is_refused(services):
    with pytest.raises(ValidationError):
        services.settings.save_schedule(ScanSchedule(7, "192.168.1.0/24"))


def test_generic_settings(services):
    services.settings.set("ui.theme", "dark")
    assert services.settings.get("ui.theme") == "dark"
    services.settings.set("ui.theme", None)
    assert services.settings.get("ui.theme", "light") == "light"


# ---------------------------------------------------------------- page de découverte

def _page(qtbot, services, interfaces):
    page = DiscoveryPage(services, provider_factory=FakeProvider, interfaces_provider=lambda: interfaces,
                         resolve_names=False)
    qtbot.addWidget(page)
    page.show()
    return page


def test_choosing_an_interval_starts_the_timer(qtbot, services, albi):
    page = _page(qtbot, services, [ETHERNET])
    combo.select(page.schedule_choice, 60)

    assert page._schedule_timer.isActive()
    assert page._schedule_timer.interval() == 60 * 60_000
    assert services.settings.schedule().cidr == "192.168.1.0/24"
    assert "prochain scan vers" in page.schedule_info.text()

    # À la réouverture de l'application, la planification reprend toute seule.
    reopened = _page(qtbot, services, [ETHERNET])
    assert reopened._schedule_timer.isActive()
    assert combo.value(reopened.schedule_choice) == 60


def test_scheduled_scan_records_origin_and_reports_new_devices(qtbot, services, albi):
    services.equipment.create(EquipmentInput(name="RTR", type=T.ROUTER, site_id=albi.id),
                              InterfaceInput(ip_address="192.168.1.1", mac_address="00:00:0C:00:00:01"))
    services.settings.save_schedule(ScanSchedule(15, "192.168.1.0/24", albi.id))
    page = _page(qtbot, services, [ETHERNET])

    with qtbot.waitSignal(page.new_devices, timeout=15000) as signal:
        page.run_scheduled_scan()
    assert signal.args == [1]  # 192.168.1.50 n'est pas dans l'inventaire
    assert page.current_scan.origin == "SCHEDULED"
    assert page.current_scan.site_id == albi.id
    assert "(automatique)" in page.status_label.text()


def test_scheduled_scan_is_skipped_when_the_pc_changed_network(qtbot, services, albi):
    services.settings.save_schedule(ScanSchedule(15, "192.168.1.0/24", albi.id))
    page = _page(qtbot, services, [WIFI_ELSEWHERE])

    with qtbot.waitSignal(page.message, timeout=5000) as signal:
        page.run_scheduled_scan()
    assert signal.args[0].startswith("Scan automatique ignoré")
    assert services.discovery.latest_scan() is None  # aucun paquet envoyé


def test_menu_badge_until_the_page_is_viewed(qtbot, services, tmp_path):
    window = MainWindow(tmp_path / "t.db", services)
    qtbot.addWidget(window)
    window.flag_page("discovery", 3)
    discovery_row = window.navigation.item(2)
    assert discovery_row.text() == "Network Discovery (3)"

    window.show_page("discovery")
    assert discovery_row.text() == "Network Discovery"
