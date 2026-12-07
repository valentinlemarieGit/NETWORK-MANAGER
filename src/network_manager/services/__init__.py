"""Règles métier. L'interface appelle uniquement les services ; chaque service valide les
saisies, applique les règles d'intégrité, puis délègue l'écriture aux repositories dans
une transaction."""

import sqlite3
from dataclasses import dataclass

from network_manager.repositories.equipment_repository import EquipmentRepository
from network_manager.repositories.site_repository import SiteRepository
from network_manager.services.backup_service import BackupService
from network_manager.services.csv_service import CsvService
from network_manager.services.discovery_service import DiscoveryService
from network_manager.services.equipment_service import EquipmentService
from network_manager.services.intervention_csv_service import InterventionCsvService
from network_manager.services.intervention_service import InterventionService
from network_manager.services.mapping_service import MappingService
from network_manager.services.network_service import NetworkService
from network_manager.services.settings_service import SettingsService
from network_manager.services.site_service import SiteService
from network_manager.services.stats_service import StatsService
from network_manager.services.topology_service import TopologyService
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
    """Import / export CSV des équipements."""
    settings: SettingsService
    intervention_csv: InterventionCsvService
    """Import / export CSV des interventions (fichier distinct)."""
    topology: TopologyService
    """Liens physiques découverts par LLDP (SNMP)."""
    backups: BackupService
    """Sauvegardes imposées avant un import, et restauration."""

    @classmethod
    def create(cls, conn: sqlite3.Connection) -> "Services":
        equipment = EquipmentService(conn)
        interventions = InterventionService(conn)
        backups = BackupService(conn)
        return cls(SiteService(conn), VlanService(conn), NetworkService(conn), equipment,
                   MappingService(conn), DiscoveryService(conn, equipment), StatsService(conn),
                   interventions,
                   CsvService(equipment, EquipmentRepository(conn), SiteRepository(conn), backups),
                   SettingsService(conn),
                   InterventionCsvService(interventions, EquipmentRepository(conn), SiteRepository(conn), backups),
                   TopologyService(conn), backups)
