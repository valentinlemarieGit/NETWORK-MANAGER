"""Topologie physique : rapprochement des voisins LLDP avec l'inventaire, liens enregistrés.

Comme pour la découverte ARP, la découverte PROPOSE : un voisin LLDP n'est relié qu'à un
équipement DÉJÀ présent dans l'inventaire. Un voisin inconnu est simplement signalé ; aucun
équipement n'est créé automatiquement.

Reconnaître un voisin, par ordre de fiabilité :
1. son adresse MAC de châssis correspond à une interface de l'inventaire ;
2. son adresse d'administration (IP) correspond à une interface de l'inventaire ;
3. son nom système (sysName) correspond au nom d'un équipement (« SW-01 » ou « SW-01.corp.local »).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime

from network_manager.discovery.lldp import LldpNeighbor, LldpReport
from network_manager.domain.errors import NotFoundError
from network_manager.domain.models import Equipment, EquipmentType, PhysicalLink
from network_manager.repositories.equipment_repository import EquipmentFilter, EquipmentRepository
from network_manager.repositories.interface_repository import InterfaceRepository
from network_manager.repositories.link_repository import LinkRepository

LLDP_TYPES = (EquipmentType.SWITCH, EquipmentType.ROUTER, EquipmentType.FIREWALL, EquipmentType.ACCESS_POINT)
"""Types d'équipements qui parlent habituellement LLDP et SNMP : proposés par défaut."""


@dataclass(frozen=True)
class SnmpTarget:
    """Équipement interrogeable : il a une adresse IP (celle de son interface principale)."""

    equipment_id: int
    name: str
    type: EquipmentType
    ip_address: str

    @property
    def suggested(self) -> bool:
        return self.type in LLDP_TYPES


@dataclass(frozen=True)
class NeighborMatch:
    neighbor: LldpNeighbor
    equipment_id: int | None = None
    equipment_name: str | None = None
    matched_by: str | None = None
    """« MAC », « IP » ou « nom »."""


@dataclass
class LldpOutcome:
    """Résultat de l'interrogation d'un équipement, une fois rapproché de l'inventaire."""

    equipment_id: int
    equipment_name: str
    system_name: str | None
    matches: list[NeighborMatch] = field(default_factory=list)
    removed: int = 0
    """Anciens liens supprimés : le port ne voit plus ce voisin (câble débranché ou déplacé)."""

    @property
    def linked(self) -> list[NeighborMatch]:
        return [m for m in self.matches if m.equipment_id is not None]

    @property
    def unknown(self) -> list[NeighborMatch]:
        return [m for m in self.matches if m.equipment_id is None]


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class TopologyService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._links = LinkRepository(conn)
        self._equipment = EquipmentRepository(conn)
        self._interfaces = InterfaceRepository(conn)

    # ------------------------------------------------------------------ lecture

    def snmp_targets(self, site_id: int | None) -> list[SnmpTarget]:
        """Équipements du site (ou de tous les sites) ayant une IP, types « réseau » en premier."""
        targets = [
            SnmpTarget(e.id, e.name, EquipmentType(e.type), e.primary_interface.ip_address)
            for e in self._equipment.list(EquipmentFilter(site_id=site_id))
            if e.primary_interface and e.primary_interface.ip_address
        ]
        return sorted(targets, key=lambda t: (not t.suggested, t.name.lower()))

    def links_for_site(self, site_id: int) -> list[PhysicalLink]:
        return self._links.list_for_site(site_id)

    def links_for_equipment(self, equipment_id: int) -> list[PhysicalLink]:
        return self._links.list_for_equipment(equipment_id)

    def match(self, neighbor: LldpNeighbor) -> tuple[Equipment | None, str | None]:
        """Équipement de l'inventaire correspondant au voisin, et le critère utilisé."""
        if neighbor.chassis_is_mac:
            interface = self._interfaces.find_by_mac(neighbor.chassis_id)
            if interface:
                return self._equipment.get(interface.equipment_id), "MAC"
        if neighbor.remote_ip:
            found = self._interfaces.find_by_ip(neighbor.remote_ip)
            if len(found) == 1:  # une IP présente sur deux sites différents reste ambiguë
                return self._equipment.get(found[0].equipment_id), "IP"
        if neighbor.remote_name:
            wanted = {neighbor.remote_name.lower(), neighbor.remote_name.split(".")[0].lower()}
            named = [e for e in self._equipment.list() if e.name.lower() in wanted]
            if len(named) == 1:
                return named[0], "nom"
        return None, None

    # ------------------------------------------------------------------ écriture

    def record(self, equipment_id: int, report: LldpReport, seen_at: str | None = None) -> LldpOutcome:
        """Enregistre les liens observés par un équipement.

        Les liens de cet équipement qui partent d'un port qu'il surveille, mais que ce port ne
        voit plus, sont supprimés : la table LLDP de l'équipement fait foi pour ses propres ports.
        Si LLDP est désactivé (aucun port connu), rien n'est supprimé.
        """
        equipment = self._equipment.get(equipment_id)
        if equipment is None:
            raise NotFoundError(f"Équipement introuvable (id {equipment_id})")
        seen_at = seen_at or _now()
        outcome = LldpOutcome(equipment_id, equipment.name, report.system_name)
        kept: set[int] = set()
        with self._conn:
            for neighbor in report.neighbors:
                other, matched_by = self.match(neighbor)
                if other is None or other.id == equipment_id:
                    outcome.matches.append(NeighborMatch(neighbor))
                    continue
                if equipment_id < other.id:
                    link_id = self._links.upsert(equipment_id, neighbor.local_port, other.id,
                                                 neighbor.remote_port, seen_at)
                else:
                    link_id = self._links.upsert(other.id, neighbor.remote_port, equipment_id,
                                                 neighbor.local_port, seen_at)
                kept.add(link_id)
                outcome.matches.append(NeighborMatch(neighbor, other.id, other.name, matched_by))

            watched = set(report.ports) | {n.local_port for n in report.neighbors}
            for link in self._links.list_for_equipment(equipment_id):
                _other, local_port, _remote, _name = link.other_end(equipment_id)
                if link.id not in kept and local_port in watched:
                    self._links.delete(link.id)
                    outcome.removed += 1
        return outcome

    def delete_link(self, link_id: int) -> None:
        with self._conn:
            self._links.delete(link_id)
