import pytest

from network_manager.domain.errors import ConflictError, ValidationError
from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.repositories.equipment_repository import EquipmentFilter
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.network_service import NetworkInput
from network_manager.services.vlan_service import VlanInput


@pytest.fixture
def lan(services, albi):
    """Albi : VLAN 10 porté par 192.168.1.0/24, et un datacenter 10.0.0.0/16 avec un sous-réseau /24."""
    vlan = services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Admin"))
    lan = services.networks.create(NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24", vlan_id=vlan.id))
    dc = services.networks.create(NetworkInput(site_id=albi.id, name="DC", cidr="10.0.0.0/16"))
    services.networks.create(NetworkInput(site_id=albi.id, name="Serveurs", cidr="10.0.1.0/24", parent_id=dc.id))
    return lan


def _create(services, equipment_name="PC-01", site=None, type_=T.COMPUTER, status=S.ACTIVE, **interface):
    """Crée un équipement ; les arguments nommés restants décrivent son interface principale."""
    data = EquipmentInput(name=equipment_name, type=type_, status=status, site_id=site.id if site else None)
    return services.equipment.create(data, InterfaceInput(**interface) if interface else None)


def _errors(callable_):
    with pytest.raises(ValidationError) as exc:
        callable_()
    return exc.value.errors


# ---------------------------------------------------------------- création et détection du réseau

def test_create_with_primary_interface_detects_network_and_vlan(services, albi, lan):
    pc = _create(services, site=albi, ip_address="192.168.1.12", mac_address="aa-bb-cc-00-11-22")
    interface = pc.primary_interface
    assert interface.is_primary
    assert interface.mac_address == "AA:BB:CC:00:11:22"
    assert interface.network_cidr == "192.168.1.0/24"
    assert interface.vlan_number == 10  # VLAN hérité du réseau


def test_most_specific_network_is_chosen(services, albi, lan):
    srv = _create(services, "SRV-01", albi, T.SERVER, ip_address="10.0.1.50")
    assert srv.primary_interface.network_cidr == "10.0.1.0/24"  # et non 10.0.0.0/16


def test_ip_outside_known_networks_is_kept_without_network(services, albi, lan):
    pc = _create(services, site=albi, ip_address="172.16.0.5")
    assert pc.primary_interface.ip_address == "172.16.0.5"
    assert pc.primary_interface.network_id is None


def test_detection_without_site_is_ambiguous_across_sites(services, albi, toulouse, lan):
    services.networks.create(NetworkInput(site_id=toulouse.id, name="LAN", cidr="192.168.1.0/24"))
    assert services.equipment.detect_network("192.168.1.20", None) is None
    assert services.equipment.detect_network("192.168.1.20", albi.id).id == lan.id


def test_explicit_network_must_contain_ip(services, albi, lan):
    errors = _errors(lambda: _create(services, site=albi, ip_address="10.0.0.5", network_id=lan.id))
    assert "n'appartient pas" in errors["interface.ip_address"]


def test_network_address_cannot_be_assigned(services, albi, lan):
    errors = _errors(lambda: _create(services, site=albi, ip_address="192.168.1.255"))
    assert "diffusion" in errors["interface.ip_address"]


def test_equipment_and_interface_errors_are_reported_together(services, albi, lan):
    errors = _errors(lambda: services.equipment.create(
        EquipmentInput(name="", type=None, site_id=albi.id),
        InterfaceInput(ip_address="999.1.1.1", mac_address="xyz"),
    ))
    assert {"name", "type", "interface.ip_address", "interface.mac_address"} <= set(errors)


# ---------------------------------------------------------------- doublons

def test_duplicate_mac_names_the_owner(services, albi, lan):
    _create(services, "PC-01", albi, mac_address="AA:BB:CC:00:11:22")
    errors = _errors(lambda: _create(services, "PC-02", albi, mac_address="aabb.cc00.1122"))
    assert "PC-01" in errors["interface.mac_address"]


def test_duplicate_ip_in_same_network(services, albi, lan):
    _create(services, "PC-01", albi, ip_address="192.168.1.12")
    errors = _errors(lambda: _create(services, "PC-02", albi, ip_address="192.168.1.12"))
    assert "PC-01" in errors["interface.ip_address"]


def test_same_ip_on_two_sites_is_allowed(services, albi, toulouse, lan):
    services.networks.create(NetworkInput(site_id=toulouse.id, name="LAN", cidr="192.168.1.0/24"))
    _create(services, "PC-ALB", albi, ip_address="192.168.1.12")
    pc = _create(services, "PC-TLS", toulouse, ip_address="192.168.1.12")
    assert pc.primary_interface.network_cidr == "192.168.1.0/24"


def test_serial_number_unique_ignoring_case(services):
    services.equipment.create(EquipmentInput(name="A", type=T.SWITCH, serial_number="FOC1234"))
    errors = _errors(lambda: services.equipment.create(EquipmentInput(name="B", type=T.SWITCH, serial_number="foc1234")))
    assert "« A »" in errors["serial_number"]


# ---------------------------------------------------------------- interfaces multiples

def test_interfaces_and_primary_switch(services, albi, lan):
    router = _create(services, "RTR-01", albi, T.ROUTER, name="LAN", ip_address="192.168.1.1")
    wan = services.equipment.add_interface(router.id, InterfaceInput(name="DC", ip_address="10.0.0.1"))
    assert not wan.is_primary

    services.equipment.set_primary_interface(wan.id)
    router = services.equipment.get(router.id)
    assert router.primary_interface.name == "DC"
    assert [i.is_primary for i in router.interfaces].count(True) == 1


def test_first_added_interface_becomes_primary(services):
    eq = services.equipment.create(EquipmentInput(name="Switch", type=T.SWITCH))
    interface = services.equipment.add_interface(eq.id, InterfaceInput(name="mgmt", mac_address="00:11:22:33:44:55"))
    assert interface.is_primary


def test_deleting_primary_promotes_another(services, albi, lan):
    router = _create(services, "RTR-01", albi, T.ROUTER, name="LAN", ip_address="192.168.1.1")
    services.equipment.add_interface(router.id, InterfaceInput(name="DC", ip_address="10.0.0.1"))
    services.equipment.delete_interface(router.primary_interface.id)
    assert services.equipment.get(router.id).primary_interface.name == "DC"


def test_primary_cannot_be_unset_directly(services, albi, lan):
    pc = _create(services, site=albi, ip_address="192.168.1.12")
    errors = _errors(lambda: services.equipment.update_interface(
        pc.primary_interface.id, InterfaceInput(ip_address="192.168.1.12", is_primary=False)))
    assert "is_primary" in errors


def test_update_interface_keeps_own_ip(services, albi, lan):
    pc = _create(services, site=albi, ip_address="192.168.1.12")
    updated = services.equipment.update_interface(
        pc.primary_interface.id, InterfaceInput(name="eth0", ip_address="192.168.1.12", is_primary=True))
    assert updated.name == "eth0"


# ---------------------------------------------------------------- filtres et suppression

def test_filters(services, albi, toulouse, lan):
    _create(services, "PC-01", albi, T.COMPUTER, S.ACTIVE, ip_address="192.168.1.12")
    _create(services, "SRV-01", albi, T.SERVER, S.MAINTENANCE, ip_address="10.0.1.5")
    _create(services, "PRN-01", toulouse, T.PRINTER, S.ACTIVE)

    def names(**criteria):
        return [e.name for e in services.equipment.list(EquipmentFilter(**criteria))]

    assert names() == ["PC-01", "PRN-01", "SRV-01"]
    assert names(site_id=albi.id) == ["PC-01", "SRV-01"]
    assert names(type=T.PRINTER) == ["PRN-01"]
    assert names(status=S.MAINTENANCE) == ["SRV-01"]
    assert names(network_id=lan.id) == ["PC-01"]
    assert names(vlan_id=lan.vlan_id) == ["PC-01"]


def test_delete_equipment_deletes_interfaces(services, db, albi, lan):
    pc = _create(services, site=albi, ip_address="192.168.1.12")
    services.equipment.delete(pc.id)
    assert db.execute("SELECT count(*) FROM network_interface").fetchone()[0] == 0


def test_site_with_equipment_cannot_be_deleted(services, albi):
    _create(services, site=albi)
    with pytest.raises(ConflictError, match="1 équipement"):
        services.sites.delete(albi.id)


def test_deleting_network_detaches_interfaces(services, albi, lan):
    pc = _create(services, site=albi, ip_address="192.168.1.12")
    services.networks.delete(lan.id)
    interface = services.equipment.get(pc.id).primary_interface
    assert interface.network_id is None
    assert interface.ip_address == "192.168.1.12"


def test_moving_equipment_to_another_site_checks_interfaces(services, albi, toulouse, lan):
    pc = _create(services, site=albi, ip_address="192.168.1.12")
    errors = _errors(lambda: services.equipment.update(
        pc.id, EquipmentInput(name="PC-01", type=T.COMPUTER, status=S.ACTIVE, site_id=toulouse.id)))
    assert "192.168.1.0/24" in errors["site_id"]
