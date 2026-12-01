import pytest

from network_manager.domain.errors import ConflictError, ValidationError
from network_manager.services.network_service import NetworkInput
from network_manager.services.vlan_service import VlanInput


def _create(services, site, cidr, name="Réseau", **kwargs):
    return services.networks.create(NetworkInput(site_id=site.id, name=name, cidr=cidr, **kwargs))


def _errors(callable_):
    with pytest.raises(ValidationError) as exc:
        callable_()
    return exc.value.errors


def test_create_network_with_gateway_and_dns(services, albi):
    network = _create(services, albi, "192.168.1.0/24", gateway="192.168.1.1", dns_servers="192.168.1.1, 8.8.8.8")
    assert network.cidr == "192.168.1.0/24"
    assert network.gateway == "192.168.1.1"
    assert network.dns_servers == ["192.168.1.1", "8.8.8.8"]
    assert network.site_name == "Site Albi"


def test_integer_range_is_stored(services, db, albi):
    _create(services, albi, "192.168.1.0/24")
    row = db.execute("SELECT start_ip, end_ip, prefix_length FROM network").fetchone()
    assert tuple(row) == (3232235776, 3232236031, 24)


def test_host_address_is_rejected_with_suggestion(services, albi):
    errors = _errors(lambda: _create(services, albi, "192.168.1.15/24"))
    assert "192.168.1.0/24" in errors["cidr"]


@pytest.mark.parametrize("gateway", ["192.168.2.1", "192.168.1.0", "192.168.1.255", "abc"])
def test_gateway_must_be_a_host_of_the_network(services, albi, gateway):
    errors = _errors(lambda: _create(services, albi, "192.168.1.0/24", gateway=gateway))
    assert "gateway" in errors


def test_same_cidr_twice_on_same_site_is_rejected(services, albi):
    _create(services, albi, "192.168.1.0/24")
    assert "existe déjà" in _errors(lambda: _create(services, albi, "192.168.1.0/24"))["cidr"]


def test_same_cidr_on_another_site_is_allowed(services, albi, toulouse):
    _create(services, albi, "192.168.1.0/24")
    assert _create(services, toulouse, "192.168.1.0/24").site_id == toulouse.id


def test_overlap_without_parent_is_rejected_with_hint(services, albi):
    _create(services, albi, "10.0.0.0/16", name="Datacenter")
    message = _errors(lambda: _create(services, albi, "10.0.1.0/24"))["cidr"]
    assert "Chevauche le réseau 10.0.0.0/16" in message
    assert "réseau parent" in message


def test_subnet_inside_parent_is_allowed(services, albi):
    parent = _create(services, albi, "10.0.0.0/16", name="Datacenter")
    child = _create(services, albi, "10.0.1.0/24", name="Serveurs", parent_id=parent.id)
    assert child.parent_cidr == "10.0.0.0/16"
    assert services.networks.get(parent.id).child_count == 1


def test_sibling_subnets_must_not_overlap(services, albi):
    parent = _create(services, albi, "10.0.0.0/16")
    _create(services, albi, "10.0.1.0/24", parent_id=parent.id)
    errors = _errors(lambda: _create(services, albi, "10.0.1.128/25", parent_id=parent.id))
    assert "Chevauche le réseau 10.0.1.0/24" in errors["cidr"]


def test_parent_must_contain_subnet(services, albi):
    parent = _create(services, albi, "10.0.0.0/16")
    assert "n'est pas inclus" in _errors(lambda: _create(services, albi, "10.1.0.0/24", parent_id=parent.id))["parent_id"]


def test_parent_must_be_on_same_site(services, albi, toulouse):
    parent = _create(services, albi, "10.0.0.0/16")
    assert "parent_id" in _errors(lambda: _create(services, toulouse, "10.0.1.0/24", parent_id=parent.id))


def test_vlan_must_be_on_same_site(services, albi, toulouse):
    vlan = services.vlans.create(VlanInput(site_id=toulouse.id, vlan_number=10, name="Admin"))
    assert "vlan_id" in _errors(lambda: _create(services, albi, "192.168.1.0/24", vlan_id=vlan.id))


def test_hierarchy_cannot_loop(services, albi):
    parent = _create(services, albi, "10.0.0.0/16")
    child = _create(services, albi, "10.0.1.0/24", parent_id=parent.id)
    data = NetworkInput(site_id=albi.id, name="Réseau", cidr="10.0.0.0/16", parent_id=child.id)
    assert "parent_id" in _errors(lambda: services.networks.update(parent.id, data))


def test_parent_resize_must_keep_children(services, albi):
    parent = _create(services, albi, "10.0.0.0/16")
    _create(services, albi, "10.0.1.0/24", parent_id=parent.id)
    data = NetworkInput(site_id=albi.id, name="Réseau", cidr="10.0.0.0/24")
    assert "ne serait plus inclus" in _errors(lambda: services.networks.update(parent.id, data))["cidr"]


def test_delete_parent_with_children_is_refused(services, albi):
    parent = _create(services, albi, "10.0.0.0/16")
    child = _create(services, albi, "10.0.1.0/24", parent_id=parent.id)
    with pytest.raises(ConflictError, match="sous-réseau"):
        services.networks.delete(parent.id)
    services.networks.delete(child.id)
    services.networks.delete(parent.id)
    assert services.networks.list() == []
