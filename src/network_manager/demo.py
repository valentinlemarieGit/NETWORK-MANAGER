"""Mode DÉMONSTRATION : une base fictive pour découvrir l'application sans rien saisir.

    NetworkManager.exe --demo          (ou : uv run network-manager --demo)
    ou Paramètres → « Lancer la démonstration »

La démo utilise SA PROPRE base (sous-dossier « demo » du dossier des données), recréée à
chaque lancement : la vraie base n'est jamais lue ni modifiée, et la démo repart toujours
d'un état propre. Toutes les données sont fictives (adresses IPv6 de documentation
2001:db8::/32, MAC et numéros de série inventés).
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from network_manager import paths
from network_manager.db import open_database
from network_manager.discovery.arp import ArpReply
from network_manager.discovery.lldp import FakeSnmpClient, lldp_agent, read_lldp
from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.domain.models import InterventionResult as R
from network_manager.domain.models import InterventionType as IT
from network_manager.services import Services
from network_manager.services.backup_service import FOLDER as BACKUP_FOLDER
from network_manager.services.discovery_service import ScanRecord
from network_manager.services.equipment_service import EquipmentInput as E
from network_manager.services.equipment_service import InterfaceInput as I
from network_manager.services.intervention_service import InterventionInput
from network_manager.services.network_service import NetworkInput as N
from network_manager.services.settings_service import DEMO_KEY
from network_manager.services.site_service import SiteInput
from network_manager.services.vlan_service import VlanInput

log = logging.getLogger(__name__)

TECHNICIAN = "Camille Martin"
FLAG = DEMO_KEY
"""Paramètre enregistré dans la base de démonstration : l'interface sait qu'elle est en démo."""
ARGUMENT = "--demo"


def database_path() -> Path:
    return paths.data_dir() / "demo" / paths.DATABASE_FILENAME


def is_demo(services: Services) -> bool:
    return services.settings.get(FLAG) == "1"


def open_demo_database(path: Path | None = None) -> sqlite3.Connection:
    """Supprime l'ancienne base de démonstration, en crée une neuve et la remplit."""
    path = path or database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    for leftover in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        leftover.unlink(missing_ok=True)
    for backup in (path.parent / BACKUP_FOLDER).glob("*.db"):  # sauvegardes faites pendant la démo précédente
        backup.unlink(missing_ok=True)
    connection = open_database(path)
    seed(Services.create(connection))
    log.info("Base de démonstration créée : %s", path)
    return connection


def seed(sv: Services) -> None:
    """Trois sites, des VLAN, des réseaux, une douzaine d'équipements (IPv4 et IPv6), des câbles
    LLDP, des scans et des interventions."""
    sv.settings.set(FLAG, "1")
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
                              I("Gi0/0/0", "192.168.1.1", "00:1A:2B:3C:4D:01",
                                ipv6_addresses="2001:db8:a1b:10::1, fe80::21a:2bff:fe3c:4d01"))
    sv.equipment.add_interface(rtr.id, I("Gi0/0/1", "192.168.2.1", "00:1A:2B:3C:4D:02"))
    sv.equipment.add_interface(rtr.id, I("Gi0/0/2", "10.0.0.254", "00:1A:2B:3C:4D:03"))
    devices = [
        (E("SW-ALB-CORE", T.SWITCH, S.ACTIVE, "Cisco", "C9300-48P", "", alb.id, "Baie 1"),
         I("Vlan10", "192.168.1.2", "00:1A:2B:3C:4D:10", ipv6_addresses="2001:db8:a1b:10::2")),
        (E("FW-ALB-01", T.FIREWALL, S.ACTIVE, "Fortinet", "FortiGate 60F", "", alb.id, "Baie 1"),
         I("port1", "192.168.1.254", "00:09:0F:AA:00:01")),
        (E("SRV-FICHIERS", T.SERVER, S.MAINTENANCE, "Dell", "PowerEdge R650", "", alb.id, "Baie 2"),
         I("eth0", "10.0.0.12", "B0:7B:25:00:00:12")),
        (E("SRV-AD", T.SERVER, S.ACTIVE, "HPE", "ProLiant DL360", "", alb.id, "Baie 2"),
         I("eth0", "10.0.0.10", "94:40:C9:00:00:10", ipv6_addresses="2001:db8:a1b:30::10")),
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
    # Le routeur répond aussi en IPv6 (table des voisins) : la colonne IPv6 de la découverte est remplie.
    ipv6 = {"00:1A:2B:3C:4D:01": ("2001:db8:a1b:10::1", "fe80::21a:2bff:fe3c:4d01"),
            "3C:52:82:00:01:00": ("fe80::3e52:82ff:fe00:100",)}
    known = [("192.168.1.1", "00:1A:2B:3C:4D:01"), ("192.168.1.2", "00:1A:2B:3C:4D:10"),
             ("192.168.1.254", "00:09:0F:AA:00:01"), ("192.168.1.40", "74:AC:B9:00:00:40")]
    unknown = [(f"192.168.1.{100 + i}", f"3C:52:82:00:01:{i:02X}") for i in range(12)]
    for day, n_known, n_new in ((3, 3, 4), (8, 4, 6), (14, 4, 9), (19, 3, 7), (24, 4, 11), (30, 4, 8)):
        when = f"2026-11-{day:02d}T09:30:00Z"
        replies = [ArpReply(ip, mac, when, ipv6=ipv6.get(mac, ())) for ip, mac in known[:n_known] + unknown[:n_new]]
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
