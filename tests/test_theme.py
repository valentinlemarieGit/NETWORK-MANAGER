"""Thème clair / sombre : palettes complètes, feuille de style, choix enregistré."""

import re

import pytest
from PySide6.QtGui import QPalette

from network_manager.domain.models import EquipmentStatus
from network_manager.ui import theme
from network_manager.ui.equipment_style import status_color
from network_manager.ui.pages.settings_page import SettingsPage
from network_manager.ui.widgets import combo


@pytest.fixture(autouse=True)
def back_to_light():
    yield
    theme.set_mode("light")  # les autres tests attendent le thème clair


def test_both_palettes_define_the_same_roles():
    assert set(theme.LIGHT) == set(theme.DARK)


def test_stylesheet_has_no_unknown_color_name(qapp):
    """Chaque « @NOM » de la feuille QSS doit exister dans la palette (sinon Qt ignore la règle)."""
    for mode in ("light", "dark"):
        theme.set_mode(mode)
        theme.apply(qapp)
        rules = re.sub(r"/\*.*?\*/", "", qapp.styleSheet(), flags=re.DOTALL)  # sans les commentaires
        assert "@" not in rules


def test_dark_mode_switches_every_role(qapp):
    theme.set_mode("dark")
    assert theme.is_dark()
    assert theme.SURFACE == theme.DARK["SURFACE"]
    assert status_color(EquipmentStatus.ACTIVE) == theme.DARK["SUCCESS"]
    theme.apply(qapp)
    assert qapp.palette().color(QPalette.ColorRole.Base).name() == theme.DARK["SURFACE"]


def test_theme_choice_is_saved_and_offers_a_restart(qtbot, services):
    page = SettingsPage(services)
    qtbot.addWidget(page)
    assert combo.value(page.theme_choice) == "light"

    combo.select(page.theme_choice, "dark")
    assert services.settings.get(theme.SETTING_KEY) == "dark"
    assert not page.restart_button.isHidden()
    assert "prochain démarrage" in page.theme_note.text()
