"""Tests de l'interface avec pytest-qt : la fixture « qtbot » crée l'application Qt
et permet de simuler des actions utilisateur."""

from PySide6.QtCore import Qt

from network_manager.ui.main_window import MainWindow
from network_manager.ui.navigation import NAV_ITEMS
from network_manager.ui.pages.sites_page import SitesPage


def _window(qtbot, tmp_path, services) -> MainWindow:
    window = MainWindow(tmp_path / "test.db", services)
    qtbot.addWidget(window)
    return window


def test_navigation_lists_every_module(qtbot, tmp_path, services):
    window = _window(qtbot, tmp_path, services)
    labels = [window.navigation.item(i).text() for i in range(window.navigation.count())]
    assert labels == [item.label for item in NAV_ITEMS]
    assert window.pages.count() == len(NAV_ITEMS)


def test_dashboard_is_shown_at_startup(qtbot, tmp_path, services):
    window = _window(qtbot, tmp_path, services)
    assert window.pages.currentIndex() == 0
    assert window.page_title.text() == "Dashboard"


def test_clicking_a_menu_entry_shows_its_page(qtbot, tmp_path, services):
    window = _window(qtbot, tmp_path, services)
    window.show()

    sites_index = next(i for i, item in enumerate(NAV_ITEMS) if item.key == "sites")
    row_rect = window.navigation.visualItemRect(window.navigation.item(sites_index))
    qtbot.mouseClick(window.navigation.viewport(), Qt.MouseButton.LeftButton, pos=row_rect.center())

    assert window.page_title.text() == "Sites"
    assert isinstance(window.pages.currentWidget(), SitesPage)
