"""IPv6 : adresses des interfaces (inventaire, CSV) et voisins IPv6 dans la découverte."""

import pytest

from network_manager.discovery import ndp
from network_manager.discovery.arp import ArpReply
from network_manager.domain import ip
from network_manager.domain.errors import ValidationError
from network_manager.domain.models import EquipmentType as T
from network_manager.domain.models import MatchStatus as M
from network_manager.services.discovery_service import NewEquipment, ScanRecord
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput

BOX_MAC = "D4:86:60:00:AA:A8"


# ---------------------------------------------------------------- domaine

def test_ipv6_list_is_normalized_and_deduplicated():
    text = "2A01:CB19:0000::0010, fe80::1%12 ; 2a01:cb19::10\nfd00::5"
    assert ip.parse_ipv6_list(text) == ["2a01:cb19::10", "fe80::1", "fd00::5"]
    assert [ip.ipv6_kind(a) for a in ("2a01:cb19::10", "fe80::1", "fd00::5")] == [
        "publique", "locale au lien", "privée (ULA)"]


@pytest.mark.parametrize("value, message", [
    ("192.168.1.10", "saisissez-la dans le champ « Adresse IP »"),
    ("ff02::1", "multicast"),
    ("::1", "ne peut pas être attribuée"),
    ("::ffff:192.168.1.10", "saisissez 192.168.1.10"),
    ("2a01::zz", "Adresse IPv6 invalide"),
])
def test_unusable_ipv6_are_refused_with_a_clear_message(value, message):
    with pytest.raises(ValueError, match=message):
        ip.parse_ipv6_list(value)


# ---------------------------------------------------------------- inventaire

def _router(services, albi, ipv6="2a01:cb19::1 fe80::1"):
    return services.equipment.create(
        EquipmentInput(name="BOX", type=T.ROUTER, site_id=albi.id),
        InterfaceInput(ip_address="192.168.1.1", mac_address=BOX_MAC, ipv6_addresses=ipv6))


def test_interface_keeps_several_ipv6_and_logs_changes(services, albi):
    box = _router(services, albi)
    interface = box.interfaces[0]
    assert interface.ipv6_addresses == ["2a01:cb19::1", "fe80::1"]  # locale au lien en dernier
    assert services.equipment.list()[0].primary_interface.ipv6_addresses == ["2a01:cb19::1", "fe80::1"]

    services.equipment.update_interface(interface.id, InterfaceInput(
        name=interface.name, ip_address="192.168.1.1", mac_address=BOX_MAC,
        ipv6_addresses="2a01:cb19::2", is_primary=True))
    assert services.equipment.get_interface(interface.id).ipv6_addresses == ["2a01:cb19::2"]
    change = next(h for h in services.equipment.history(box.id) if h.field.endswith("adresses IPv6"))
    assert (change.old_value, change.new_value) == ("2a01:cb19::1 fe80::1", "2a01:cb19::2")


def test_public_ipv6_is_unique_but_link_local_may_repeat(services, albi):
    _router(services, albi)
    with pytest.raises(ValidationError) as error:
        services.equipment.create(EquipmentInput(name="PC", type=T.COMPUTER, site_id=albi.id),
                                  InterfaceInput(ipv6_addresses="2a01:cb19::1"))
    assert "déjà attribuée à « BOX »" in error.value.errors["interface.ipv6_addresses"]
    # fe80::1 n'a de sens que sur son segment : deux sites peuvent l'utiliser.
    services.equipment.create(EquipmentInput(name="BOX-2", type=T.ROUTER, site_id=albi.id),
                              InterfaceInput(ipv6_addresses="fe80::1"))


def test_an_interface_can_have_only_ipv6(services, albi):
    pc = services.equipment.create(EquipmentInput(name="PC6", type=T.COMPUTER, site_id=albi.id),
                                   InterfaceInput(ipv6_addresses="2a01:cb19::50"))
    assert pc.interfaces[0].ip_address is None and pc.interfaces[0].ipv6_addresses == ["2a01:cb19::50"]


def test_csv_round_trip_keeps_ipv6(services, albi, tmp_path):
    _router(services, albi)
    path = tmp_path / "equipements.csv"
    services.csv.export(path)
    text = path.read_text(encoding="utf-8-sig")
    assert "adresses_ipv6" in text.splitlines()[0]
    assert "2a01:cb19::1 fe80::1" in text

    services.equipment.delete(services.equipment.list()[0].id)
    preview = services.csv.preview(path)
    created, errors = services.csv.apply(preview)
    assert (created, errors) == (1, [])
    assert services.equipment.list()[0].primary_interface.ipv6_addresses == ["2a01:cb19::1", "fe80::1"]


def test_csv_reports_invalid_ipv6_on_its_line(services, albi, tmp_path):
    path = tmp_path / "import.csv"
    path.write_text("nom;type;adresses_ipv6\nPC;Ordinateur;ff02::1\n", encoding="utf-8")
    row = services.csv.preview(path).rows[0]
    assert any(error.startswith("adresses IPv6 :") for error in row.errors)


# ---------------------------------------------------------------- voisins IPv6 et découverte

def test_neighbors_are_grouped_by_mac_public_first():
    neighbors = [ndp.Ipv6Neighbor("fe80::d686:60ff:fe00:aaa8", BOX_MAC),
                 ndp.Ipv6Neighbor("2a01:cb19:879a:7c00::1", BOX_MAC),
                 ndp.Ipv6Neighbor("fe80::d686:60ff:fe00:aaa8", BOX_MAC)]
    assert ndp.by_mac(neighbors) == {BOX_MAC: ["2a01:cb19:879a:7c00::1", "fe80::d686:60ff:fe00:aaa8"]}


def test_multicast_and_empty_macs_are_ignored():
    from ipaddress import IPv6Address
    assert not ndp._keep(IPv6Address("ff02::1"), "33:33:00:00:00:01")
    assert not ndp._keep(IPv6Address("fe80::1"), "00:00:00:00:00:00")
    assert not ndp._keep(IPv6Address("fe80::1"), "33:33:00:00:00:01")
    assert ndp._keep(IPv6Address("fe80::1"), BOX_MAC)


def test_real_neighbor_table_never_breaks_a_scan():
    """Lecture réelle de la table du PC : une liste (éventuellement vide), jamais une erreur."""
    assert isinstance(ndp.read_neighbors(), list)


def _scan(services, albi, ipv6=("2a01:cb19::1", "fe80::1")):
    now = "2026-12-02T10:00:00Z"
    return services.discovery.record_scan(ScanRecord(
        cidr="192.168.1.0/24", method="Simulation", started_at=now, finished_at=now, addresses_scanned=254,
        replies=[ArpReply("192.168.1.1", BOX_MAC, now, "livebox.home", ipv6)], site_id=albi.id))


def test_scan_keeps_ipv6_and_import_stores_only_stable_addresses(services, albi):
    scan = _scan(services, albi)
    row = services.discovery.rows(scan.id)[0]
    assert row.ipv6 == ["2a01:cb19::1", "fe80::1"]
    assert row.stable_ipv6 == ["2a01:cb19::1"]

    box = services.discovery.import_new(row, NewEquipment("Livebox", T.ROUTER, site_id=albi.id))
    assert box.interfaces[0].ipv6_addresses == ["2a01:cb19::1"]


def test_scan_without_ipv6_still_works(services, albi):
    scan = _scan(services, albi, ipv6=())
    assert services.discovery.rows(scan.id)[0].ipv6 == []


def test_discovery_page_shows_ipv6_of_the_same_mac(qtbot, services, albi):
    from ipaddress import IPv4Address

    from network_manager.discovery.interfaces import LocalInterface
    from network_manager.ui.pages.discovery_page import DiscoveryPage

    class OnlyTheBox:
        name = "Simulation"

        def probe(self, address):
            return BOX_MAC if str(address) == "192.168.1.1" else None

    neighbors = [ndp.Ipv6Neighbor("fe80::1", BOX_MAC), ndp.Ipv6Neighbor("2a01:cb19::1", BOX_MAC),
                 ndp.Ipv6Neighbor("2a01:cb19::99", "AA:00:00:00:00:99")]  # voisin sans IPv4 : ignoré
    interface = LocalInterface("Ethernet", IPv4Address("192.168.1.10"), IPv4Address("255.255.255.0"),
                               "AA:BB:CC:00:00:10", True)
    page = DiscoveryPage(services, provider_factory=OnlyTheBox, interfaces_provider=lambda: [interface],
                         resolve_names=False, neighbors_provider=lambda: neighbors)
    qtbot.addWidget(page)
    page.show()
    with qtbot.waitSignal(page.message, timeout=15000):
        page.scan_button.click()

    row = page.model.row_object(0)
    assert row.status == M.NEW and row.ipv6 == ["2a01:cb19::1", "fe80::1"]
    column = [page.model.headerData(c, Qt.Orientation.Horizontal) for c in range(page.model.columnCount())]
    assert page.model.index(0, column.index("IPv6")).data() == "2a01:cb19::1  (+1)"


from PySide6.QtCore import Qt  # noqa: E402  (utilisé par le dernier test)
