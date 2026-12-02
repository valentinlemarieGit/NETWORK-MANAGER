"""Construction des données de la cartographie logique.

Principe important : on ne représente QUE des relations enregistrées en base
(site -> réseau / VLAN -> équipement), et les câbles réellement observés par LLDP.
Aucun câblage n'est supposé. Un équipement présent dans plusieurs réseaux (ex. un routeur)
apparaît dans chacun d'eux : c'est sa présence logique qui relie ces réseaux.

Ce service ne connaît pas Qt : il produit des objets simples que l'interface dessine.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from enum import StrEnum

from network_manager.domain.errors import NotFoundError
from network_manager.domain.models import EquipmentStatus, EquipmentType, Network, PhysicalLink, Site, Vlan
from network_manager.repositories.link_repository import LinkRepository
from network_manager.repositories.mapping_repository import MappingRepository
from network_manager.repositories.network_repository import NetworkRepository
from network_manager.repositories.site_repository import SiteRepository
from network_manager.repositories.vlan_repository import VlanRepository


class GroupBy(StrEnum):
    NETWORK = "NETWORK"
    VLAN = "VLAN"


@dataclass
class MapNode:
    """Un équipement dans un groupe (avec l'adresse qu'il a DANS ce groupe)."""

    equipment_id: int
    name: str
    type: EquipmentType
    status: EquipmentStatus
    ip_address: str | None = None
    interface_count: int = 1
    """Nombre d'interfaces de l'équipement sur ce site (> 1 : il relie plusieurs groupes)."""


@dataclass
class MapGroup:
    key: str
    title: str
    subtitle: str = ""
    tag: str = ""
    """Étiquette affichée à droite du titre (ex. « VLAN 10 »)."""
    unassigned: bool = False
    """Groupe « sans réseau / sans VLAN » : affiché en pointillés."""
    nodes: list[MapNode] = field(default_factory=list)


@dataclass
class SiteMap:
    site: Site
    group_by: GroupBy
    groups: list[MapGroup]
    links: list[PhysicalLink] = field(default_factory=list)
    """Câbles découverts par LLDP dont les DEUX extrémités sont sur la carte."""

    @property
    def equipment_count(self) -> int:
        return len({node.equipment_id for group in self.groups for node in group.nodes})


@dataclass
class SiteOverview:
    site: Site
    networks: list[Network]
    vlans: list[Vlan]


class MappingService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._mapping = MappingRepository(conn)
        self._sites = SiteRepository(conn)
        self._networks = NetworkRepository(conn)
        self._vlans = VlanRepository(conn)
        self._links = LinkRepository(conn)

    def overview(self) -> list[SiteOverview]:
        """Vue globale : chaque site avec ses réseaux et ses VLAN."""
        return [
            SiteOverview(site, self._networks.list(site.id), self._vlans.list(site.id))
            for site in self._sites.list_all()
        ]

    def equipment_without_site(self) -> int:
        return self._mapping.equipment_without_site()

    def site_map(self, site_id: int, group_by: GroupBy = GroupBy.NETWORK,
                 types: set[EquipmentType] | None = None) -> SiteMap:
        """Vue d'un site : groupes (réseaux ou VLAN) contenant leurs équipements.

        types : si renseigné, seuls ces types d'équipements sont représentés.
        """
        site = self._sites.get(site_id)
        if site is None:
            raise NotFoundError(f"Site introuvable (id {site_id})")

        rows = [r for r in self._mapping.rows_for_site(site_id)
                if types is None or EquipmentType(r.equipment_type) in types]
        interfaces_per_equipment: dict[int, int] = {}
        for row in rows:
            if row.interface_id is not None:
                interfaces_per_equipment[row.equipment_id] = interfaces_per_equipment.get(row.equipment_id, 0) + 1

        groups = self._network_groups(site_id) if group_by == GroupBy.NETWORK else self._vlan_groups(site_id)
        by_key = {group.key: group for group in groups}
        unassigned = MapGroup(
            key="none",
            title="Sans réseau enregistré" if group_by == GroupBy.NETWORK else "Sans VLAN",
            subtitle="IP hors des réseaux connus, ou interface sans IP",
            unassigned=True,
        )

        for row in rows:
            target_id = row.network_id if group_by == GroupBy.NETWORK else row.vlan_id
            group = by_key.get(f"{group_by.lower()}:{target_id}") if target_id is not None else None
            group = group or unassigned
            # Un équipement n'apparaît qu'une fois par groupe, même avec deux interfaces dedans.
            if any(node.equipment_id == row.equipment_id for node in group.nodes):
                continue
            group.nodes.append(MapNode(
                equipment_id=row.equipment_id,
                name=row.equipment_name,
                type=EquipmentType(row.equipment_type),
                status=EquipmentStatus(row.equipment_status),
                ip_address=row.ip_address,
                interface_count=interfaces_per_equipment.get(row.equipment_id, 0),
            ))

        for group in groups:
            count = len(group.nodes)
            group.subtitle = (group.subtitle + " · " if group.subtitle else "") + f"{count} équipement(s)"
        if unassigned.nodes:
            groups.append(unassigned)
        shown = {node.equipment_id for group in groups for node in group.nodes}
        links = [link for link in self._links.list_for_site(site_id)
                 if link.equipment_a_id in shown and link.equipment_b_id in shown]
        return SiteMap(site, group_by, groups, links)

    def _network_groups(self, site_id: int) -> list[MapGroup]:
        return [
            MapGroup(
                key=f"network:{n.id}",
                title=f"{n.cidr}  ·  {n.name}",
                subtitle=f"sous-réseau de {n.parent_cidr}" if n.parent_cidr else "",
                tag=f"VLAN {n.vlan_number}" if n.vlan_number is not None else "",
            )
            for n in self._networks.list(site_id)
        ]

    def _vlan_groups(self, site_id: int) -> list[MapGroup]:
        networks = self._networks.list(site_id)
        groups = []
        for vlan in self._vlans.list(site_id):
            cidrs = [n.cidr for n in networks if n.vlan_id == vlan.id]
            groups.append(MapGroup(
                key=f"vlan:{vlan.id}",
                title=f"VLAN {vlan.vlan_number}  ·  {vlan.name}",
                subtitle=", ".join(cidrs) if cidrs else "aucun réseau",
                tag=vlan.usage or "",
            ))
        return groups
