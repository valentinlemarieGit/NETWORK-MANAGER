from network_manager.discovery.arp import ArpReply
from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.services.discovery_service import NewEquipment, ScanRecord
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.network_service import NetworkInput
from network_manager.services.stats_service import top_categories
from network_manager.services.vlan_service import VlanInput


def _scan(services, site, when, *replies):
    return services.discovery.record_scan(ScanRecord(
        cidr="192.168.1.0/24", method="Simulation", started_at=when, finished_at=when, addresses_scanned=254,
        replies=[ArpReply(ip, mac, when) for ip, mac in replies], site_id=site.id))


def test_empty_dashboard(services):
    dashboard = services.stats.dashboard()
    assert (dashboard.sites, dashboard.equipment, dashboard.last_scan) == (0, 0, None)
    assert dashboard.by_type == [] and dashboard.scan_history == []


def test_dashboard_counts_and_distributions(services, albi, toulouse):
    vlan = services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Admin"))
    services.networks.create(NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24", vlan_id=vlan.id))
    services.equipment.create(EquipmentInput(name="PC-1", type=T.COMPUTER, status=S.ACTIVE, site_id=albi.id),
                              InterfaceInput(ip_address="192.168.1.10"))
    services.equipment.create(EquipmentInput(name="PC-2", type=T.COMPUTER, status=S.ACTIVE, site_id=albi.id),
                              InterfaceInput(ip_address="192.168.1.11"))
    services.equipment.create(EquipmentInput(name="?", type=T.OTHER, status=S.TO_IDENTIFY, site_id=toulouse.id))

    d = services.stats.dashboard()
    assert (d.sites, d.networks, d.vlans, d.equipment, d.to_identify) == (2, 1, 1, 3, 1)
    assert d.by_site == [("Site Albi", 2), ("Site Toulouse", 1)]
    assert d.by_type == [("Ordinateur", 2), ("Équipement réseau divers", 1)]
    assert d.by_vlan == [("VLAN 10 – Admin (ALB)", 2), ("Sans VLAN", 1)]
    assert d.by_network == [("192.168.1.0/24 (ALB)", 2), ("Sans réseau", 1)]


def test_last_scan_summary_and_history(services, albi):
    services.networks.create(NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24"))
    services.equipment.create(EquipmentInput(name="RTR", type=T.ROUTER, site_id=albi.id),
                              InterfaceInput(ip_address="192.168.1.1", mac_address="00:00:0C:00:00:01"))
    _scan(services, albi, "2026-11-01T10:00:00Z", ("192.168.1.1", "00:00:0C:00:00:01"))
    scan = _scan(services, albi, "2026-12-01T10:00:00Z",
                 ("192.168.1.1", "00:00:0C:00:00:01"),
                 ("192.168.1.20", "3C:52:82:00:00:20"),
                 ("192.168.1.30", "3C:52:82:00:00:30"))

    last = services.stats.dashboard().last_scan
    assert (last.detected, last.known, last.unknown) == (3, 1, 2)

    row = next(r for r in services.discovery.rows(scan.id) if r.ip_address == "192.168.1.20")
    services.discovery.import_new(row, NewEquipment(name="PRN", site_id=albi.id))
    last = services.stats.dashboard().last_scan
    assert (last.known, last.unknown) == (2, 1)  # l'appareil importé n'est plus « inconnu »

    history = services.stats.dashboard().scan_history
    assert history == [("2026-11-01T10:00:00Z", 1, 1), ("2026-12-01T10:00:00Z", 3, 1)]


def test_top_categories_groups_the_rest():
    pairs = [(f"C{i}", 10 - i) for i in range(10)]
    top = top_categories(pairs, limit=4)
    assert top == [("C0", 10), ("C1", 9), ("C2", 8), ("Autres (7)", sum(range(1, 8)))]
