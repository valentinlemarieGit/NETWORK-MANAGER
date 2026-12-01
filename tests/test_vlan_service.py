import pytest

from network_manager.domain.errors import ValidationError
from network_manager.services.network_service import NetworkInput
from network_manager.services.vlan_service import VlanInput


def test_create_vlan(services, albi):
    vlan = services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Administration", usage="Administration"))
    assert vlan.label == "VLAN 10 – Administration"
    assert vlan.site_name == "Site Albi"


@pytest.mark.parametrize("number", [None, 0, 4095])
def test_vlan_number_range(services, albi, number):
    with pytest.raises(ValidationError) as exc:
        services.vlans.create(VlanInput(site_id=albi.id, vlan_number=number, name="X"))
    assert "vlan_number" in exc.value.errors


def test_vlan_number_unique_per_site_only(services, albi, toulouse):
    services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Admin"))
    services.vlans.create(VlanInput(site_id=toulouse.id, vlan_number=10, name="Admin"))  # autre site : OK
    with pytest.raises(ValidationError, match="existe déjà"):
        services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Doublon"))


def test_site_is_required(services):
    with pytest.raises(ValidationError) as exc:
        services.vlans.create(VlanInput(site_id=None, vlan_number=10, name="Admin"))
    assert "site_id" in exc.value.errors


def test_delete_detaches_networks(services, albi):
    vlan = services.vlans.create(VlanInput(site_id=albi.id, vlan_number=20, name="Users"))
    network = services.networks.create(
        NetworkInput(site_id=albi.id, name="Users", cidr="192.168.2.0/24", vlan_id=vlan.id)
    )
    services.vlans.delete(vlan.id)
    assert services.networks.get(network.id).vlan_id is None


def test_cannot_move_used_vlan_to_another_site(services, albi, toulouse):
    vlan = services.vlans.create(VlanInput(site_id=albi.id, vlan_number=20, name="Users"))
    services.networks.create(NetworkInput(site_id=albi.id, name="Users", cidr="192.168.2.0/24", vlan_id=vlan.id))
    with pytest.raises(ValidationError) as exc:
        services.vlans.update(vlan.id, VlanInput(site_id=toulouse.id, vlan_number=20, name="Users"))
    assert "site_id" in exc.value.errors
