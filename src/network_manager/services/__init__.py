"""Règles métier. L'interface appelle uniquement les services ; chaque service valide les
saisies, applique les règles d'intégrité, puis délègue l'écriture aux repositories dans
une transaction."""

import sqlite3
from dataclasses import dataclass

from network_manager.services.equipment_service import EquipmentService
from network_manager.services.mapping_service import MappingService
from network_manager.services.network_service import NetworkService
from network_manager.services.site_service import SiteService
from network_manager.services.vlan_service import VlanService


@dataclass(frozen=True)
class Services:
    """Regroupe tous les services : un seul objet à transmettre à l'interface."""

    sites: SiteService
    vlans: VlanService
    networks: NetworkService
    equipment: EquipmentService
    mapping: MappingService

    @classmethod
    def create(cls, conn: sqlite3.Connection) -> "Services":
        return cls(SiteService(conn), VlanService(conn), NetworkService(conn), EquipmentService(conn),
                   MappingService(conn))
