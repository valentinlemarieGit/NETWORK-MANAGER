"""Historique automatique des modifications, interventions et frise chronologique."""

import pytest

from network_manager.discovery.arp import ArpReply
from network_manager.domain.errors import ValidationError
from network_manager.domain.models import ChangeSource
from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.domain.models import InterventionResult as R
from network_manager.domain.models import InterventionType as IT
from network_manager.repositories.intervention_repository import InterventionFilter
from network_manager.services.discovery_service import ScanRecord
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.intervention_service import InterventionInput
from network_manager.services.network_service import NetworkInput


@pytest.fixture
def pc(services, albi):
    services.networks.create(NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24"))
    return services.equipment.create(
        EquipmentInput(name="PC-01", type=T.COMPUTER, status=S.ACTIVE, site_id=albi.id),
        InterfaceInput(name="eth0", ip_address="192.168.1.10", mac_address="00:1A:2B:00:00:10"))


def _fields(services, equipment_id):
    return [(h.field, h.old_value, h.new_value, h.source) for h in services.equipment.history(equipment_id)]


# ---------------------------------------------------------------- historique automatique

def test_creation_is_logged(services, pc):
    fields = _fields(services, pc.id)
    assert ("Équipement", None, "créé", ChangeSource.MANUAL) in fields
    assert ("Interface eth0", None, "ajoutée (192.168.1.10 · 00:1A:2B:00:00:10)", ChangeSource.MANUAL) in fields


def test_update_logs_only_changed_fields(services, albi, pc):
    services.equipment.update(pc.id, EquipmentInput(name="PC-01", type=T.COMPUTER, status=S.MAINTENANCE,
                                                    site_id=albi.id, location="Bureau 12"))
    changes = [f for f in _fields(services, pc.id) if f[0] not in ("Équipement", "Interface eth0")]
    assert sorted(changes) == [
        ("Emplacement", None, "Bureau 12", ChangeSource.MANUAL),
        ("Statut", "Actif", "En maintenance", ChangeSource.MANUAL),
    ]


def test_interface_change_logs_ip_and_recomputed_network(services, albi, pc):
    services.networks.create(NetworkInput(site_id=albi.id, name="Users", cidr="192.168.2.0/24"))
    services.equipment.update_interface(pc.primary_interface.id, InterfaceInput(
        name="eth0", ip_address="192.168.2.10", mac_address="00:1A:2B:00:00:10", is_primary=True))
    fields = {f[0]: (f[1], f[2]) for f in _fields(services, pc.id)}
    assert fields["Interface eth0 : adresse IP"] == ("192.168.1.10", "192.168.2.10")
    assert fields["Interface eth0 : réseau"] == ("192.168.1.0/24", "192.168.2.0/24")


def test_discovery_changes_are_attributed_to_discovery(services, albi, pc):
    now = "2026-12-01T10:00:00Z"
    scan = services.discovery.record_scan(ScanRecord(
        cidr="192.168.1.0/24", method="Simulation", started_at=now, finished_at=now, addresses_scanned=254,
        replies=[ArpReply("192.168.1.50", "00:1A:2B:00:00:10", now)], site_id=albi.id))
    row = next(r for r in services.discovery.rows(scan.id) if r.ip_address == "192.168.1.50")
    services.discovery.apply_ip_change(row)

    change = next(f for f in _fields(services, pc.id) if f[0] == "Interface eth0 : adresse IP")
    assert change == ("Interface eth0 : adresse IP", "192.168.1.10", "192.168.1.50", ChangeSource.DISCOVERY)


def test_interface_deletion_is_logged(services, pc):
    services.equipment.delete_interface(pc.primary_interface.id)
    assert ("Interface eth0", "192.168.1.10 · 00:1A:2B:00:00:10", "supprimée", ChangeSource.MANUAL) in \
        _fields(services, pc.id)


# ---------------------------------------------------------------- interventions

def _intervention(services, equipment, day="2026-11-20", **kwargs):
    data = dict(equipment_id=equipment.id, performed_on=day, type=IT.MAINTENANCE,
                description="Nettoyage et mise à jour du BIOS", technician="  Camille  ")
    data.update(kwargs)
    return services.interventions.create(InterventionInput(**data))


def test_create_intervention(services, pc):
    intervention = _intervention(services, pc, result=R.SUCCESS)
    assert intervention.technician == "Camille"
    assert intervention.equipment_name == "PC-01"
    assert services.interventions.technicians() == ["Camille"]


def test_intervention_validation(services):
    with pytest.raises(ValidationError) as exc:
        services.interventions.create(InterventionInput(equipment_id=None, performed_on="31/12/2026",
                                                        type="BIDON", description="  ", result=None))
    assert set(exc.value.errors) == {"equipment_id", "performed_on", "type", "description", "result"}


def test_intervention_filters(services, albi, toulouse, pc):
    other = services.equipment.create(EquipmentInput(name="SRV", type=T.SERVER, site_id=toulouse.id))
    _intervention(services, pc, type=IT.INCIDENT, result=R.PENDING)
    _intervention(services, other, type=IT.REPLACEMENT)

    def names(**criteria):
        return [i.equipment_name for i in services.interventions.list(InterventionFilter(**criteria))]

    assert names(site_id=albi.id) == ["PC-01"]
    assert names(type=IT.REPLACEMENT) == ["SRV"]
    assert names(result=R.PENDING) == ["PC-01"]


def test_timeline_merges_interventions_and_changes(services, pc):
    _intervention(services, pc, day="2020-01-15", type=IT.INSTALLATION, description="Mise en service")
    timeline = services.interventions.timeline(pc.id)
    assert timeline[-1].kind == "intervention"          # la plus ancienne en bas
    assert timeline[-1].title == "Installation"
    assert {e.kind for e in timeline} == {"intervention", "modification"}
    assert timeline[0].moment >= timeline[-1].moment


def test_deleting_equipment_deletes_its_follow_up(services, db, pc):
    _intervention(services, pc)
    services.equipment.delete(pc.id)
    assert db.execute("SELECT count(*) FROM intervention").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM equipment_history").fetchone()[0] == 0
