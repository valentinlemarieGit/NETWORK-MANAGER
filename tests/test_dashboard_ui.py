from PySide6.QtCharts import QChartView

from network_manager.discovery.arp import ArpReply
from network_manager.domain.models import EquipmentType as T
from network_manager.services.discovery_service import ScanRecord
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.ui.main_window import MainWindow
from network_manager.ui.pages.dashboard_page import DashboardPage


def test_empty_dashboard_offers_first_scan(qtbot, services, tmp_path):
    window = MainWindow(tmp_path / "t.db", services)
    qtbot.addWidget(window)
    window.show()
    page = window.pages.currentWidget()
    assert isinstance(page, DashboardPage)
    assert page.tile_values["Dernier scan"] == "Jamais"

    page.navigate.emit("discovery")  # bouton « Lancer un premier scan »
    assert window.page_title.text() == "Network Discovery"


def test_dashboard_with_data(qtbot, services, albi):
    services.equipment.create(EquipmentInput(name="PC", type=T.COMPUTER, site_id=albi.id),
                              InterfaceInput(ip_address="192.168.1.10", mac_address="00:1A:2B:00:00:10"))
    now = "2026-12-01T10:00:00Z"
    services.discovery.record_scan(ScanRecord(
        cidr="192.168.1.0/24", method="Simulation", started_at=now, finished_at=now, addresses_scanned=254,
        replies=[ArpReply("192.168.1.10", "00:1A:2B:00:00:10", now), ArpReply("192.168.1.20", "3C:52:82:00:00:20", now)],
        site_id=albi.id))

    page = DashboardPage(services)
    qtbot.addWidget(page)
    page.show()

    assert page.tile_values["Équipements inventoriés"] == "1"
    assert page.tile_values["Actifs au dernier scan"] == "2"
    assert page.tile_values["Inconnus au dernier scan"] == "1"
    assert len(page.scroll.widget().findChildren(QChartView)) == 5  # 4 répartitions + historique
