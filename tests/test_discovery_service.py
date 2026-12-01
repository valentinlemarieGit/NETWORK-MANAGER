"""Tests du rapprochement scan / inventaire et des actions d'import."""

import pytest

from network_manager.discovery.arp import ArpReply
from network_manager.domain.errors import ConflictError
from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.domain.models import MatchStatus as M
from network_manager.services.discovery_service import NewEquipment, ScanRecord, suggested_name
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.network_service import NetworkInput

NOW = "2026-12-01T10:00:00Z"


@pytest.fixture
def inventory(services, albi):
    """Inventaire d'Albi : 192.168.1.0/24 avec 4 équipements dans des situations différentes."""
    services.networks.create(NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24"))

    def add(name, ip, mac=""):
        return services.equipment.create(
            EquipmentInput(name=name, type=T.COMPUTER, status=S.ACTIVE, site_id=albi.id),
            InterfaceInput(ip_address=ip, mac_address=mac))

    return {
        "known": add("PC-KNOWN", "192.168.1.10", "00:1A:2B:00:00:10"),
        "moved": add("PC-MOVED", "192.168.1.11", "00:1A:2B:00:00:11"),
        "no_mac": add("PRN-NOMAC", "192.168.1.12"),
        "conflict": add("PC-CONFLICT", "192.168.1.13", "00:1A:2B:00:00:13"),
        "missing": add("SRV-OFF", "192.168.1.14", "00:1A:2B:00:00:14"),
    }


def _record(services, site, *replies):
    return services.discovery.record_scan(ScanRecord(
        cidr="192.168.1.0/24", method="Simulation", started_at=NOW, finished_at=NOW,
        addresses_scanned=254, replies=[ArpReply(ip, m, NOW, host) for ip, m, host in replies],
        site_id=site.id, interface_name="Ethernet",
    ))


@pytest.fixture
def scan(services, albi, inventory):
    return _record(
        services, albi,
        ("192.168.1.10", "00:1A:2B:00:00:10", None),             # connu
        ("192.168.1.50", "00:1A:2B:00:00:11", None),             # IP changée (même MAC)
        ("192.168.1.12", "3C:52:82:00:00:12", None),             # inventaire sans MAC
        ("192.168.1.13", "00:1A:2B:00:00:99", None),             # même IP, autre MAC
        ("192.168.1.77", "DA:A1:19:00:00:77", "phone.home.lan"),  # nouveau, MAC aléatoire
    )


def _by_status(rows):
    return {row.status: row for row in rows}


def test_reconciliation_statuses(services, scan):
    rows = services.discovery.rows(scan.id)
    statuses = {row.ip_address: row.status for row in rows}
    assert statuses == {
        "192.168.1.10": M.KNOWN,
        "192.168.1.12": M.MAC_UNKNOWN,
        "192.168.1.13": M.IP_CONFLICT,
        "192.168.1.14": M.MISSING,
        "192.168.1.50": M.IP_CHANGED,
        "192.168.1.77": M.NEW,
    }
    by_status = _by_status(rows)
    assert by_status[M.IP_CHANGED].known_ip == "192.168.1.11"
    assert by_status[M.IP_CONFLICT].known_mac == "00:1A:2B:00:00:13"
    assert by_status[M.NEW].random_mac
    assert by_status[M.NEW].vendor == "Adresse aléatoire"


def test_scan_is_stored_with_snapshot(services, scan):
    assert scan.hosts_found == 5
    assert scan.status == "COMPLETED"
    assert services.discovery.latest_scan().id == scan.id


def test_known_devices_get_last_seen_date(services, scan, inventory):
    assert services.equipment.get(inventory["known"].id).last_seen_at == NOW
    assert services.equipment.get(inventory["moved"].id).last_seen_at == NOW
    assert services.equipment.get(inventory["missing"].id).last_seen_at is None
    assert services.equipment.get(inventory["conflict"].id).last_seen_at is None  # MAC différente : pas sûr


def test_nothing_is_modified_without_action(services, scan, inventory):
    moved = services.equipment.get(inventory["moved"].id)
    assert moved.primary_interface.ip_address == "192.168.1.11"


def test_import_new_device(services, albi, scan):
    row = _by_status(services.discovery.rows(scan.id))[M.NEW]
    assert suggested_name(row) == "phone"
    equipment = services.discovery.import_new(row, NewEquipment(name="Téléphone accueil", site_id=albi.id))

    assert equipment.primary_interface.network_cidr == "192.168.1.0/24"
    assert equipment.primary_interface.mac_address == "DA:A1:19:00:00:77"
    assert equipment.status == S.TO_IDENTIFY
    assert equipment.manufacturer is None  # MAC aléatoire : pas de constructeur
    new_status = {r.ip_address: r for r in services.discovery.rows(scan.id)}["192.168.1.77"]
    assert new_status.status == M.KNOWN  # recalculé avec l'inventaire actuel
    assert new_status.imported


def test_apply_ip_change(services, scan, inventory):
    row = _by_status(services.discovery.rows(scan.id))[M.IP_CHANGED]
    services.discovery.apply_ip_change(row)
    assert services.equipment.get(inventory["moved"].id).primary_interface.ip_address == "192.168.1.50"


def test_complete_mac(services, scan, inventory):
    row = _by_status(services.discovery.rows(scan.id))[M.MAC_UNKNOWN]
    services.discovery.complete_mac(row)
    assert services.equipment.get(inventory["no_mac"].id).primary_interface.mac_address == "3C:52:82:00:00:12"


def test_action_refused_on_wrong_status(services, scan):
    row = _by_status(services.discovery.rows(scan.id))[M.IP_CONFLICT]
    with pytest.raises(ConflictError):
        services.discovery.import_new(row, NewEquipment(name="X"))


def test_import_twice_is_refused(services, albi, scan):
    row = _by_status(services.discovery.rows(scan.id))[M.NEW]
    services.discovery.import_new(row, NewEquipment(name="A", site_id=albi.id))
    with pytest.raises(ConflictError):
        services.discovery.import_new(row, NewEquipment(name="B", site_id=albi.id))


def test_other_site_inventory_is_not_a_conflict(services, albi, toulouse, inventory):
    """Toulouse utilise aussi 192.168.1.0/24 : un scan à Albi ne doit pas comparer les IP de Toulouse."""
    services.networks.create(NetworkInput(site_id=toulouse.id, name="LAN", cidr="192.168.1.0/24"))
    services.equipment.create(EquipmentInput(name="PC-TLS", type=T.COMPUTER, site_id=toulouse.id),
                              InterfaceInput(ip_address="192.168.1.88", mac_address="00:1A:2B:00:00:88"))
    scan = _record(services, albi, ("192.168.1.88", "00:1A:2B:00:00:EE", None))
    row = next(r for r in services.discovery.rows(scan.id) if r.ip_address == "192.168.1.88")
    assert row.status == M.NEW
