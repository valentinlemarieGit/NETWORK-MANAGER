"""Fenêtre de découverte LLDP et câbles sur la carte."""

import pytest
from PySide6.QtCore import Qt

from network_manager.discovery.lldp import FakeSnmpClient, lldp_agent
from network_manager.domain.models import EquipmentType as T
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.ui.dialogs.equipment_sheet import EquipmentSheet
from network_manager.ui.dialogs.lldp_dialog import LldpDialog
from network_manager.ui.pdf_export import equipment_html
from network_manager.ui.mapping.items import EquipmentNode, LinkItem
from network_manager.ui.pages.mapping_page import MappingPage
from network_manager.ui.widgets import combo

CORE_MAC = "00:1A:2B:00:00:01"


@pytest.fixture
def site(services, albi):
    def add(name, kind, ip, mac=""):
        return services.equipment.create(EquipmentInput(name=name, type=kind, site_id=albi.id),
                                          InterfaceInput(ip_address=ip, mac_address=mac))
    add("SW-CORE", T.SWITCH, "192.168.1.2", CORE_MAC)
    add("RTR-01", T.ROUTER, "192.168.1.1")
    add("AP-01", T.ACCESS_POINT, "192.168.1.40")
    add("PC-01", T.COMPUTER, "192.168.1.21")
    return albi


def fake_client():
    return FakeSnmpClient({
        "192.168.1.2": lldp_agent("SW-CORE", {1: "Gi1/0/1", 2: "Gi1/0/2", 3: "Gi1/0/3"}, [
            (1, "00:AA:00:00:00:01", "Gi0/0/0", "RTR-01", None),
            (2, "00:AA:00:00:00:02", "eth0", "AP-01", None),
            (3, "00:AA:00:00:00:03", "Gi0/1", "SW-INCONNU", "192.168.1.3"),
        ]),
        "192.168.1.1": lldp_agent("RTR-01", {1: "Gi0/0/0"}, [(1, CORE_MAC, "Gi1/0/1", "SW-CORE", None)]),
        # AP-01 (192.168.1.40) ne répond pas
    })


def run(qtbot, dialog, community="public"):
    dialog.community.setText(community)
    dialog.start()
    qtbot.waitUntil(lambda: not dialog.running, timeout=5000)


def test_dialog_checks_network_equipment_and_requires_a_community(qtbot, services, site):
    dialog = LldpDialog(services, site.id, client_factory=fake_client)
    qtbot.addWidget(dialog)
    assert [t.name for t in dialog.checked_targets()] == ["AP-01", "RTR-01", "SW-CORE"]  # pas le PC

    dialog.start()
    assert not dialog.running
    assert "communauté" in dialog.status_label.text()


def test_discovery_records_cables_and_reports_unknown_and_silent(qtbot, services, site):
    dialog = LldpDialog(services, site.id, client_factory=fake_client)
    qtbot.addWidget(dialog)
    run(qtbot, dialog)

    report = dialog.log.toPlainText()
    assert "SW-INCONNU, 192.168.1.3 — absent de l'inventaire" in report
    assert "✖ AP-01 (192.168.1.40) : pas de réponse (délai dépassé)" in report
    assert "Gi1/0/2  ⇄  AP-01 (eth0)" in report
    assert (dialog.linked, dialog.unknown, dialog.unreachable) == (3, 1, 1)  # le lien routeur vu 2 fois
    assert dialog.changed
    assert len(services.topology.links_for_site(site.id)) == 2


def test_wrong_community_changes_nothing(qtbot, services, site):
    dialog = LldpDialog(services, site.id, client_factory=fake_client)
    qtbot.addWidget(dialog)
    run(qtbot, dialog, community="secret")
    assert dialog.unreachable == 3 and not dialog.changed
    assert services.topology.links_for_site(site.id) == []


def test_unchecked_equipment_is_not_queried(qtbot, services, site):
    client = fake_client()
    dialog = LldpDialog(services, site.id, client_factory=lambda: client)
    qtbot.addWidget(dialog)
    for row in range(dialog.table.rowCount()):
        if dialog.table.item(row, 0).text() != "SW-CORE":
            dialog.table.item(row, 0).setCheckState(Qt.CheckState.Unchecked)
    run(qtbot, dialog)
    assert set(client.queries) == {"192.168.1.2"}


def test_cables_are_drawn_between_equipment(qtbot, services, site):
    dialog = LldpDialog(services, site.id, client_factory=fake_client)
    qtbot.addWidget(dialog)
    run(qtbot, dialog)

    page = MappingPage(services)
    qtbot.addWidget(page)
    page.resize(1200, 700)
    page.show()
    combo.select(page.site_choice, site.id)
    items = page.view.scene().items()
    cables = [i for i in items if isinstance(i, LinkItem)]
    assert sorted((c.link.port_a, c.link.port_b) for c in cables) == [("Gi1/0/1", "Gi0/0/0"), ("Gi1/0/2", "eth0")]
    node = next(i for i in items if isinstance(i, EquipmentNode))
    assert node.zValue() > cables[0].zValue()  # les équipements restent lisibles par-dessus les câbles
    assert "2 câble(s)" in page.info.text()
    assert page.lldp_button.isEnabled()

    # Filtre « Ordinateur » : le switch n'est plus affiché, donc plus de câble.
    combo.select(page.type_choice, T.COMPUTER)
    assert not [i for i in page.view.scene().items() if isinstance(i, LinkItem)]


def test_sheet_and_pdf_list_the_cables(qtbot, services, site):
    core = next(e for e in services.equipment.list() if e.name == "SW-CORE")
    sheet = EquipmentSheet(services, core.id)
    qtbot.addWidget(sheet)
    assert "Aucun câble" in sheet.cables.text()

    dialog = LldpDialog(services, site.id, client_factory=fake_client)
    qtbot.addWidget(dialog)
    run(qtbot, dialog)
    sheet.reload()
    assert sheet.cables.text() == "Câbles détectés (LLDP) : Gi1/0/1 ⇄ RTR-01 (Gi0/0/0) · Gi1/0/2 ⇄ AP-01 (eth0)"
    assert "<td>Gi1/0/2</td><td>AP-01</td><td>eth0</td>" in equipment_html(services, core.id)
