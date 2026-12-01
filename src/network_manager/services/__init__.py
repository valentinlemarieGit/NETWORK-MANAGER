"""Règles métier. L'interface appelle uniquement les services ; chaque service valide les
saisies, applique les règles d'intégrité, puis délègue l'écriture aux repositories dans
une transaction."""

import sqlite3
from dataclasses import dataclass

from network_manager.repositories.equipment_repository import EquipmentRepository
from network_manager.repositories.site_repository import SiteRepository
from network_manager.services.csv_service import CsvService
from network_manager.services.discovery_service import DiscoveryService
from network_manager.services.equipment_service import EquipmentService
from network_manager.services.intervention_service import InterventionService
from network_manager.services.mapping_service import MappingService
from network_manager.services.network_service import NetworkService
from network_manager.services.settings_service import SettingsService
from network_manager.services.site_service import SiteService
from network_manager.services.stats_service import StatsService
from network_manager.services.vlan_service import VlanService


@dataclass(frozen=True)
class Services:
    """Regroupe tous les services : un seul objet à transmettre à l'interface."""

    sites: SiteService
    vlans: VlanService
    networks: NetworkService
    equipment: EquipmentService
    mapping: MappingService
    discovery: DiscoveryService
    stats: StatsService
    interventions: InterventionService
    csv: CsvService
    settings: SettingsService

    @classmethod
    def create(cls, conn: sqlite3.Connection) -> "Services":
        equipment = EquipmentService(conn)
        return cls(SiteService(conn), VlanService(conn), NetworkService(conn), equipment,
                   MappingService(conn), DiscoveryService(conn, equipment), StatsService(conn),
                   InterventionService(conn),
                   CsvService(equipment, EquipmentRepository(conn), SiteRepository(conn)),
                   SettingsService(conn))
