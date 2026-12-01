"""Tests de la page Cartographie (pytest-qt)."""

from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.network_service import NetworkInput
from network_manager.ui.mapping.items import EquipmentNode, GroupFrame, SiteCard, SiteFrame
from network_manager.ui.pages.mapping_page import MappingPage
from network_manager.ui.widgets import combo


def _items(page, kind):
    return [item for item in page.view.scene().items() if isinstance(item, kind)]


def _populate(services, site):
    services.networks.create(NetworkInput(site_id=site.id, name="LAN", cidr="192.168.1.0/24"))
    services.equipment.create(EquipmentInput(name="PC-01", type=T.COMPUTER, status=S.ACTIVE, site_id=site.id),
                              InterfaceInput(ip_address="192.168.1.10"))
    services.equipment.create(EquipmentInput(name="PRN-01", type=T.PRINTER, status=S.ACTIVE, site_id=site.id),
                              InterfaceInput(ip_address="192.168.1.20"))


def test_global_view_shows_one_card_per_site(qtbot, services, albi, toulouse):
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.show()
    assert len(_items(page, SiteCard)) == 2
    assert page.back_button.isHidden()


def test_clicking_a_site_opens_its_map(qtbot, services, albi):
    _populate(services, albi)
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.show()

    page.show_site(albi.id)
    qtbot.waitUntil(lambda: combo.value(page.site_choice) == albi.id)  # action reportée (QTimer)

    assert len(_items(page, SiteFrame)) == 1
    assert [g.group.title for g in _items(page, GroupFrame)] == ["192.168.1.0/24  ·  LAN"]
    assert sorted(n.node.name for n in _items(page, EquipmentNode)) == ["PC-01", "PRN-01"]


def test_type_filter_on_site_map(qtbot, services, albi):
    _populate(services, albi)
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.show()
    combo.select(page.site_choice, albi.id)
    combo.select(page.type_choice, T.PRINTER)
    assert [n.node.name for n in _items(page, EquipmentNode)] == ["PRN-01"]


def test_zoom_limits(qtbot, services, albi):
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.show()
    for _ in range(30):
        page.view.zoom_by(1.2)
    assert page.view.zoom_level() <= 2.5
