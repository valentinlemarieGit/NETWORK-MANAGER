"""Mode démonstration : base fictive séparée, recréée à chaque lancement, signalée à l'écran."""

import sys

from network_manager import demo
from network_manager.services import Services
from network_manager.ui.main_window import MainWindow
from network_manager.ui.pages.settings_page import SettingsPage


def test_demo_database_is_separate_and_recreated(tmp_path, monkeypatch):
    monkeypatch.setenv("NETWORK_MANAGER_DATA_DIR", str(tmp_path))
    path = demo.database_path()
    assert path == tmp_path / "demo" / "network-manager.db"  # jamais la vraie base

    connection = demo.open_demo_database()
    services = Services.create(connection)
    assert demo.is_demo(services)
    first = len(services.equipment.list())
    services.equipment.delete(services.equipment.list()[0].id)  # le testeur modifie la démo…
    connection.close()

    connection = demo.open_demo_database()  # … et la retrouve intacte au lancement suivant
    assert len(Services.create(connection).equipment.list()) == first
    connection.close()
    assert not (tmp_path / "network-manager.db").exists()


def test_demo_contains_ipv6_cables_scans_and_interventions(services):
    demo.seed(services)
    router = next(e for e in services.equipment.list() if e.name == "RTR-ALB-01")
    assert "2001:db8:a1b:10::1" in router.primary_interface.ipv6_addresses
    albi = next(s for s in services.sites.list() if s.code == "ALB")
    assert len(services.topology.links_for_site(albi.id)) == 5
    latest = services.discovery.latest_scan()
    rows = services.discovery.rows(latest.id)
    assert any(row.ipv6 for row in rows)
    assert services.interventions.list()


def test_window_shows_demo_banner(qtbot, tmp_path, services):
    demo.seed(services)
    window = MainWindow(tmp_path / "demo.db", services)
    qtbot.addWidget(window)
    assert window.demo_mode
    assert "DÉMONSTRATION" in window.windowTitle()


def test_real_database_has_no_demo_banner(qtbot, tmp_path, services):
    window = MainWindow(tmp_path / "test.db", services)
    qtbot.addWidget(window)
    assert not window.demo_mode and "DÉMONSTRATION" not in window.windowTitle()


def test_settings_launch_demo_in_a_new_window(qtbot, services, monkeypatch):
    launched = []
    monkeypatch.setattr("network_manager.ui.pages.settings_page.QProcess.startDetached",
                        lambda program, arguments: launched.append(arguments) or (True, 1234))
    page = SettingsPage(services)
    qtbot.addWidget(page)
    assert not page.demo_button.isHidden()
    page.demo_button.click()
    assert launched and launched[0][-1] == "--demo"
    if not getattr(sys, "frozen", False):
        assert launched[0][:2] == ["-m", "network_manager"]


def test_demo_button_hidden_inside_the_demo(qtbot, services):
    demo.seed(services)
    page = SettingsPage(services)
    qtbot.addWidget(page)
    page.show()
    assert not page.demo_button.isVisible()


def test_settings_scroll_instead_of_crushing_the_cards(qtbot, tmp_path, services):
    window = MainWindow(tmp_path / "test.db", services)
    qtbot.addWidget(window)
    window.resize(1024, 640)  # taille minimale de la fenêtre
    window.show()
    window.show_page("settings")
    page = window.pages.currentWidget()
    qtbot.waitUntil(lambda: page.scroll.verticalScrollBar().maximum() > 0)
    assert page.demo_button.height() >= page.demo_button.sizeHint().height()
