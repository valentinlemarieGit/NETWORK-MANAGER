"""Exports PDF : cartographie et fiche équipement."""

import pytest

from network_manager.domain.models import EquipmentType
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.site_service import SiteInput
from network_manager.ui import theme
from network_manager.ui.dialogs.equipment_sheet import EquipmentSheet
from network_manager.ui.pages.mapping_page import MappingPage
from network_manager.ui.pdf_export import equipment_html, safe_filename
from network_manager.ui.widgets import combo


@pytest.fixture
def router(services):
    site = services.sites.create(SiteInput(code="ALB", name="Siège <Albi>"))
    equipment = services.equipment.create(
        EquipmentInput(name="RTR-01", type=EquipmentType.ROUTER, site_id=site.id, manufacturer="Cisco & Co"),
        InterfaceInput(ip_address="192.168.1.1", mac_address="00:1A:2B:00:00:01"))
    return site, equipment


def _is_pdf(path) -> bool:
    data = path.read_bytes()
    return data.startswith(b"%PDF") and len(data) > 1000


def test_safe_filename_removes_forbidden_characters():
    assert safe_filename('Carte : site A/B "test"') == "Carte - site A-B -test"
    assert safe_filename("***") == "export"


def test_mapping_export_of_a_site(qtbot, services, router, tmp_path):
    site, _ = router
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.resize(1100, 700)
    page.show()
    combo.select(page.site_choice, site.id)
    messages = []
    page.message.connect(messages.append)

    target = tmp_path / "carte.pdf"
    page.export_pdf(str(target))
    assert _is_pdf(target)
    assert messages and "exportée" in messages[0]


def test_mapping_export_keeps_dark_theme(qtbot, services, router, tmp_path):
    theme.set_mode("dark")
    try:
        page = MappingPage(services)
        qtbot.addWidget(page)
        page.show()
        page.export_pdf(str(tmp_path / "global.pdf"))
        assert theme.is_dark()  # la palette claire n'est utilisée que pendant l'export
    finally:
        theme.set_mode("light")
    assert _is_pdf(tmp_path / "global.pdf")


def test_equipment_sheet_export(qtbot, services, router, tmp_path):
    _, equipment = router
    html = equipment_html(services, equipment.id)
    assert "RTR-01" in html and "Cisco &amp; Co" in html  # contenu échappé
    assert "Siège &lt;Albi&gt;" in html

    sheet = EquipmentSheet(services, equipment.id)
    qtbot.addWidget(sheet)
    target = tmp_path / "fiche.pdf"
    sheet.export_pdf(str(target))
    assert _is_pdf(target)
