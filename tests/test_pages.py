"""Tests des pages et formulaires (pytest-qt)."""

from network_manager.services.network_service import NetworkInput
from network_manager.services.site_service import SiteInput
from network_manager.services.vlan_service import VlanInput
from network_manager.ui.dialogs.network_dialog import NetworkDialog
from network_manager.ui.dialogs.site_dialog import SiteDialog
from network_manager.ui.dialogs.vlan_dialog import VlanDialog
from network_manager.ui.pages.networks_page import NetworksPage
from network_manager.ui.pages.sites_page import SitesPage
from network_manager.ui.widgets import combo


def test_sites_page_lists_and_filters(qtbot, services, albi, toulouse):
    page = SitesPage(services)
    qtbot.addWidget(page)
    page.refresh()

    assert page.model.rowCount() == 2
    page.search.setText("toul")
    assert page.proxy.rowCount() == 1


def test_sites_page_shows_empty_state(qtbot, services):
    page = SitesPage(services)
    qtbot.addWidget(page)
    page.refresh()
    assert page.stack.currentWidget() is page.empty_label


def test_site_dialog_creates_site(qtbot, services):
    dialog = SiteDialog(services.sites)
    qtbot.addWidget(dialog)
    dialog.code.setText("par")
    dialog.name.setText("Site Paris")
    dialog.submit()

    assert dialog.result() == SiteDialog.DialogCode.Accepted
    assert dialog.saved.code == "PAR"


def test_site_dialog_shows_errors_under_fields(qtbot, services):
    dialog = SiteDialog(services.sites)
    qtbot.addWidget(dialog)
    dialog.submit()

    assert dialog.result() != SiteDialog.DialogCode.Accepted
    assert dialog.field_error("code") == "Le code est obligatoire"
    assert dialog.field_error("name") == "Le nom est obligatoire"
    assert services.sites.list() == []


def test_vlan_dialog_preselects_site(qtbot, services, albi):
    dialog = VlanDialog(services, default_site_id=albi.id)
    qtbot.addWidget(dialog)
    assert combo.value(dialog.site) == albi.id
    dialog.number.setValue(30)
    dialog.name.setText("Serveurs")
    dialog.submit()
    assert dialog.saved.label == "VLAN 30 – Serveurs"


def test_network_dialog_preview_and_site_choices(qtbot, services, albi):
    vlan = services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Admin"))
    dialog = NetworkDialog(services, default_site_id=albi.id)
    qtbot.addWidget(dialog)

    dialog.cidr.setText("192.168.1.0/24")
    assert "255.255.255.0" in dialog.preview.text()
    assert "254" in dialog.preview.text()
    assert dialog.gateway.placeholderText() == "192.168.1.1"

    vlan_ids = [dialog.vlan.itemData(i) for i in range(dialog.vlan.count())]
    assert vlan_ids == [None, vlan.id]

    dialog.cidr.setText("192.168.1.15/24")
    assert "192.168.1.0/24" in dialog.preview.text()


def test_network_dialog_reports_overlap(qtbot, services, albi):
    services.networks.create(NetworkInput(site_id=albi.id, name="DC", cidr="10.0.0.0/16"))
    dialog = NetworkDialog(services, default_site_id=albi.id)
    qtbot.addWidget(dialog)
    dialog.name.setText("Serveurs")
    dialog.cidr.setText("10.0.1.0/24")
    dialog.submit()
    assert "Chevauche" in dialog.field_error("cidr")


def test_networks_page_details_panel(qtbot, services, albi):
    network = services.networks.create(
        NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24", gateway="192.168.1.1")
    )
    page = NetworksPage(services)
    qtbot.addWidget(page)
    page.refresh()
    page.select_id(network.id)

    assert page.details.title.text() == "LAN"
    assert page.details.values["broadcast"].text() == "192.168.1.255"
    assert page.details.values["usable"].text() == "254"


def test_delete_with_confirmation(qtbot, services, albi, monkeypatch):
    page = SitesPage(services)
    qtbot.addWidget(page)
    page.refresh()
    page.select_id(albi.id)

    monkeypatch.setattr(page, "confirm", lambda text: True)  # simule le clic sur « Supprimer »
    page.delete()
    assert services.sites.list() == []


def test_delete_refused_shows_no_crash(qtbot, services, albi, monkeypatch):
    services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Admin"))
    page = SitesPage(services)
    qtbot.addWidget(page)
    page.refresh()
    page.select_id(albi.id)

    warnings = []
    monkeypatch.setattr(page, "confirm", lambda text: True)
    monkeypatch.setattr("network_manager.ui.widgets.crud_page.QMessageBox.warning",
                        lambda *args: warnings.append(args[2]))
    page.delete()
    assert "1 VLAN" in warnings[0]
    assert len(services.sites.list()) == 1


def test_site_input_is_used_by_sites_page_dialog(qtbot, services):
    services.sites.create(SiteInput(code="ALB", name="Site Albi"))
    page = SitesPage(services)
    qtbot.addWidget(page)
    page.refresh()
    page.select_id(services.sites.list()[0].id)
    dialog = page.create_dialog(page.selected())
    qtbot.addWidget(dialog)
    assert dialog.code.text() == "ALB"
