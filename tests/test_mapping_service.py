import pytest

from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.mapping_service import GroupBy
from network_manager.services.network_service import NetworkInput
from network_manager.services.vlan_service import VlanInput


@pytest.fixture
def infra(services, albi):
    v10 = services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Admin"))
    services.vlans.create(VlanInput(site_id=albi.id, vlan_number=99, name="Invités"))
    services.networks.create(NetworkInput(site_id=albi.id, name="Admin", cidr="192.168.1.0/24", vlan_id=v10.id))
    services.networks.create(NetworkInput(site_id=albi.id, name="Users", cidr="192.168.2.0/24"))

    def add(name, type_, *ips):
        eq = services.equipment.create(
            EquipmentInput(name=name, type=type_, status=S.ACTIVE, site_id=albi.id),
            InterfaceInput(name="if0", ip_address=ips[0]) if ips else None,
        )
        for n, address in enumerate(ips[1:], start=1):
            services.equipment.add_interface(eq.id, InterfaceInput(name=f"if{n}", ip_address=address))
        return eq

    add("RTR-01", T.ROUTER, "192.168.1.1", "192.168.2.1")
    add("PC-01", T.COMPUTER, "192.168.2.20")
    add("PC-02", T.COMPUTER, "172.16.0.5")  # hors des réseaux connus
    add("SW-01", T.SWITCH)                  # sans interface
    return albi


def _groups(site_map):
    return {g.key: [n.name for n in g.nodes] for g in site_map.groups}


def test_groups_by_network(services, infra):
    site_map = services.mapping.site_map(infra.id)
    groups = {g.title.split()[0]: g for g in site_map.groups}

    assert [n.name for n in groups["192.168.1.0/24"].nodes] == ["RTR-01"]
    assert [n.name for n in groups["192.168.2.0/24"].nodes] == ["RTR-01", "PC-01"]
    assert groups["192.168.1.0/24"].tag == "VLAN 10"
    assert sorted(n.name for n in site_map.groups[-1].nodes) == ["PC-02", "SW-01"]
    assert site_map.groups[-1].unassigned
    assert site_map.equipment_count == 4


def test_router_appears_in_each_network_with_its_own_ip(services, infra):
    site_map = services.mapping.site_map(infra.id)
    router_nodes = [n for g in site_map.groups for n in g.nodes if n.name == "RTR-01"]
    assert sorted(n.ip_address for n in router_nodes) == ["192.168.1.1", "192.168.2.1"]
    assert all(n.interface_count == 2 for n in router_nodes)


def test_groups_by_vlan(services, infra):
    site_map = services.mapping.site_map(infra.id, GroupBy.VLAN)
    titles = [g.title for g in site_map.groups]
    assert titles[:2] == ["VLAN 10  ·  Admin", "VLAN 99  ·  Invités"]
    assert [n.name for n in site_map.groups[0].nodes] == ["RTR-01"]
    assert site_map.groups[1].nodes == []           # VLAN déclaré mais vide : affiché quand même
    assert site_map.groups[-1].title == "Sans VLAN"


def test_type_filter(services, infra):
    site_map = services.mapping.site_map(infra.id, types={T.COMPUTER})
    names = {n.name for g in site_map.groups for n in g.nodes}
    assert names == {"PC-01", "PC-02"}


def test_overview(services, infra, toulouse):
    overview = {o.site.code: o for o in services.mapping.overview()}
    assert len(overview["ALB"].networks) == 2
    assert overview["ALB"].site.equipment_count == 4
    assert overview["TLS"].networks == []
