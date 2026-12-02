"""Crée une base de DÉMONSTRATION (fictive) pour découvrir l'application sans scanner de réseau.

Usage, dans un dossier séparé pour ne pas mélanger avec votre vraie base :

    $env:NETWORK_MANAGER_DATA_DIR = "$PWD\\demo"
    uv run python tools/demo_data.py
    uv run network-manager

Le script refuse de s'exécuter si la base contient déjà des données.
"""

from __future__ import annotations

import sys

from network_manager import paths
from network_manager.db import open_database
from network_manager.discovery.arp import ArpReply
from network_manager.discovery.lldp import FakeSnmpClient, lldp_agent, read_lldp
from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.domain.models import InterventionResult as R
from network_manager.domain.models import InterventionType as IT
from network_manager.services import Services
from network_manager.services.discovery_service import ScanRecord
from network_manager.services.equipment_service import EquipmentInput as E
from network_manager.services.equipment_service import InterfaceInput as I
from network_manager.services.intervention_service import InterventionInput
from network_manager.services.network_service import NetworkInput as N
from network_manager.services.site_service import SiteInput
from network_manager.services.vlan_service import VlanInput

TECHNICIAN = "Camille Martin"


def seed(sv: Services) -> None:
    """Deux sites, des VLAN, des réseaux, une douzaine d'équipements, des scans et des interventions."""
    alb = sv.sites.create(SiteInput("ALB", "Site Albi", "12 rue de la République, 81000 Albi", "Siège"))
    tls = sv.sites.create(SiteInput("TLS", "Site Toulouse", "5 allée Jean Jaurès, 31000 Toulouse", "Agence"))
    sv.sites.create(SiteInput("PAR", "Site Paris", "20 avenue de France, 75013 Paris", "Bureau de représentation"))

    v10 = sv.vlans.create(VlanInput(alb.id, 10, "Administration", "Administration"))
    v20 = sv.vlans.create(VlanInput(alb.id, 20, "Utilisateurs", "Utilisateurs"))
    v30 = sv.vlans.create(VlanInput(alb.id, 30, "Serveurs", "Serveurs"))
    sv.vlans.create(VlanInput(alb.id, 40, "Téléphonie", "Téléphonie"))
    sv.vlans.create(VlanInput(tls.id, 20, "Utilisateurs", "Utilisateurs"))

    sv.networks.create(N(alb.id, "Administratif", "192.168.1.0/24", v10.id, gateway="192.168.1.1",
                         dns_servers="192.168.1.1, 9.9.9.9"))
    sv.networks.create(N(alb.id, "Utilisateurs", "192.168.2.0/24", v20.id, gateway="192.168.2.1"))
    sv.networks.create(N(alb.id, "Serveurs", "10.0.0.0/24", v30.id, gateway="10.0.0.254"))
    sv.networks.create(N(tls.id, "LAN", "192.168.1.0/24", gateway="192.168.1.254"))

    rtr = sv.equipment.create(E("RTR-ALB-01", T.ROUTER, S.ACTIVE, "Cisco", "ISR 4331", "FDO2133A0XY", alb.id, "Baie 1"),
                              I("Gi0/0/0", "192.168.1.1", "00:1A:2B:3C:4D:01"))
    sv.equipment.add_interface(rtr.id, I("Gi0/0/1", "192.168.2.1", "00:1A:2B:3C:4D:02"))
    sv.equipment.add_interface(rtr.id, I("Gi0/0/2", "10.0.0.254", "00:1A:2B:3C:4D:03"))
    devices = [
        (E("SW-ALB-CORE", T.SWITCH, S.ACTIVE, "Cisco", "C9300-48P", "", alb.id, "Baie 1"),
         I("Vlan10", "192.168.1.2", "00:1A:2B:3C:4D:10")),
        (E("FW-ALB-01", T.FIREWALL, S.ACTIVE, "Fortinet", "FortiGate 60F", "", alb.id, "Baie 1"),
         I("port1", "192.168.1.254", "00:09:0F:AA:00:01")),
        (E("SRV-FICHIERS", T.SERVER, S.MAINTENANCE, "Dell", "PowerEdge R650", "", alb.id, "Baie 2"),
         I("eth0", "10.0.0.12", "B0:7B:25:00:00:12")),
        (E("SRV-AD", T.SERVER, S.ACTIVE, "HPE", "ProLiant DL360", "", alb.id, "Baie 2"),
         I("eth0", "10.0.0.10", "94:40:C9:00:00:10")),
        (E("PC-COMPTA-01", T.COMPUTER, S.ACTIVE, "Lenovo", "ThinkCentre M70q", "", alb.id, "Bureau 104"),
         I("Ethernet", "192.168.2.21", "8C:16:45:00:00:21")),
        (E("PRN-RH-02", T.PRINTER, S.ACTIVE, "HP", "LaserJet M507", "", alb.id, "Couloir RH"),
         I("LAN", "192.168.2.25", "3C:52:82:00:00:25")),
        (E("AP-ALB-ETAGE1", T.ACCESS_POINT, S.INACTIVE, "Ubiquiti", "U6-Pro", "", alb.id, "Plafond étage 1"),
         I("eth0", "192.168.1.40", "74:AC:B9:00:00:40")),
        (E("TEL-ACCUEIL", T.IP_PHONE, S.ACTIVE, "Yealink", "T54W", "", alb.id, "Accueil"),
         I("LAN", "192.168.2.50", "80:5E:C0:00:00:50")),
        (E("Appareil inconnu", T.OTHER, S.TO_IDENTIFY, site_id=alb.id), I("", "192.168.2.77", "DA:A1:19:00:00:77")),
        (E("PC-TLS-01", T.COMPUTER, S.OUT_OF_SERVICE, "Dell", "OptiPlex 7010", "", tls.id),
         I("Ethernet", "192.168.1.30", "F8:BC:12:00:00:30")),
    ]
    ids = {}
    for equipment, interface in devices:
        ids[equipment.name] = sv.equipment.create(equipment, interface).id

    # Câbles du cœur de réseau, tels qu'un switch Cisco les annoncerait en LLDP (SNMP simulé).
    core_ports = {1: "Gi1/0/1", 2: "Gi1/0/2", 3: "Gi1/0/3", 4: "Gi1/0/4", 24: "Gi1/0/24", 48: "Te1/1/1"}
    core = lldp_agent("SW-ALB-CORE", core_ports, [
        (1, "00:1A:2B:3C:4D:01", "Gi0/0/0", "RTR-ALB-01", "192.168.1.1"),
        (2, "00:09:0F:AA:00:01", "port1", "FW-ALB-01", "192.168.1.254"),
        (3, "94:40:C9:00:00:10", "eth0", None, None),
        (4, "B0:7B:25:00:00:12", "eth0", None, None),
        (24, "74:AC:B9:00:00:40", "eth0", "AP-ALB-ETAGE1", "192.168.1.40"),
    ])
    report = read_lldp(FakeSnmpClient({"192.168.1.2": core}), "192.168.1.2", "public")
    sv.topology.record(ids["SW-ALB-CORE"], report, seen_at="2026-12-01T08:00:00Z")

    # Historique de scans : nombre d'appareils détectés variable d'un scan à l'autre.
    known = [("192.168.1.1", "00:1A:2B:3C:4D:01"), ("192.168.1.2", "00:1A:2B:3C:4D:10"),
             ("192.168.1.254", "00:09:0F:AA:00:01"), ("192.168.1.40", "74:AC:B9:00:00:40")]
    unknown = [(f"192.168.1.{100 + i}", f"3C:52:82:00:01:{i:02X}") for i in range(12)]
    for day, n_known, n_new in ((3, 3, 4), (8, 4, 6), (14, 4, 9), (19, 3, 7), (24, 4, 11), (30, 4, 8)):
        when = f"2026-11-{day:02d}T09:30:00Z"
        replies = [ArpReply(ip, mac, when) for ip, mac in known[:n_known] + unknown[:n_new]]
        sv.discovery.record_scan(ScanRecord("192.168.1.0/24", "ARP (Windows SendARP)", when, when, 254,
                                            replies, site_id=alb.id, interface_name="Ethernet"))

    for equipment, day, kind, text, result, comment in (
        ("RTR-ALB-01", "2025-03-12", IT.INSTALLATION, "Mise en service du routeur et configuration du NAT", R.SUCCESS, ""),
        ("RTR-ALB-01", "2026-10-04", IT.MAINTENANCE, "Mise à jour IOS-XE 17.9 vers 17.12", R.SUCCESS, ""),
        ("RTR-ALB-01", "2026-11-27", IT.INCIDENT, "Perte de la liaison WAN pendant 20 min", R.PARTIAL,
         "Ticket opérateur n° 48213"),
        ("SRV-FICHIERS", "2026-11-29", IT.REPLACEMENT, "Remplacement d'un disque du RAID 5", R.PENDING, ""),
        ("AP-ALB-ETAGE1", "2026-11-15", IT.VLAN_CHANGE, "Passage du SSID invités sur le VLAN 40", R.SUCCESS, ""),
    ):
        sv.interventions.create(InterventionInput(ids.get(equipment, rtr.id), day, kind, text, result,
                                                  TECHNICIAN, comment))


def main() -> None:
    connection = open_database(paths.database_path())
    services = Services.create(connection)
    if services.sites.list() or services.equipment.list():
        sys.exit(f"La base {paths.database_path()} contient déjà des données : utilisez un dossier vide "
                 f"(variable {paths.DATA_DIR_ENV}).")
    seed(services)
    connection.close()
    print(f"Base de démonstration créée : {paths.database_path()}")


if __name__ == "__main__":
    main()
