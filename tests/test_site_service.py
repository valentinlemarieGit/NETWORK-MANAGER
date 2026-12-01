import pytest

from network_manager.domain.errors import ConflictError, NotFoundError, ValidationError
from network_manager.services.network_service import NetworkInput
from network_manager.services.site_service import SiteInput
from network_manager.services.vlan_service import VlanInput


def test_create_normalizes_input(services):
    site = services.sites.create(SiteInput(code=" alb ", name="  Site   Albi ", address="  "))
    assert site.id is not None
    assert site.code == "ALB"
    assert site.name == "Site Albi"
    assert site.address is None


def test_create_reports_every_invalid_field(services):
    with pytest.raises(ValidationError) as exc:
        services.sites.create(SiteInput(code="A B", name=""))
    assert set(exc.value.errors) == {"code", "name"}


def test_duplicate_code_and_name_are_rejected(services, albi):
    with pytest.raises(ValidationError) as exc:
        services.sites.create(SiteInput(code="alb", name="SITE ALBI"))
    assert "déjà utilisé" in exc.value.errors["code"]
    assert "existe déjà" in exc.value.errors["name"]


def test_update_keeps_own_code(services, albi):
    updated = services.sites.update(albi.id, SiteInput(code="ALB", name="Site Albi", address="81000 Albi"))
    assert updated.address == "81000 Albi"


def test_list_includes_counts(services, albi):
    services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Admin"))
    services.networks.create(NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24"))
    [site] = services.sites.list()
    assert (site.network_count, site.vlan_count) == (1, 1)


def test_delete_refused_while_site_has_content(services, albi):
    services.vlans.create(VlanInput(site_id=albi.id, vlan_number=10, name="Admin"))
    with pytest.raises(ConflictError, match="1 VLAN"):
        services.sites.delete(albi.id)


def test_delete_empty_site(services, albi):
    services.sites.delete(albi.id)
    with pytest.raises(NotFoundError):
        services.sites.get(albi.id)
