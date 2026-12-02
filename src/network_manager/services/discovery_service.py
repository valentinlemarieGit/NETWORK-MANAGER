"""Découverte réseau : enregistrement des scans, rapprochement avec l'inventaire, import.

Principe fondamental : le scan PROPOSE, l'utilisateur DÉCIDE. Aucune information saisie
à la main n'est modifiée sans une action explicite. Seule la « date de dernière détection »
des équipements reconnus par leur adresse MAC est mise à jour automatiquement : c'est une
donnée d'observation, pas une saisie.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass, field
from ipaddress import IPv4Address, IPv4Network

from network_manager.discovery import oui
from network_manager.discovery.arp import ArpReply
from network_manager.domain import mac
from network_manager.domain.errors import ConflictError, NotFoundError
from network_manager.domain.models import (
    ChangeSource,
    Equipment,
    EquipmentStatus,
    EquipmentType,
    MatchStatus,
    Scan,
)
from network_manager.repositories.equipment_repository import EquipmentRepository
from network_manager.repositories.interface_repository import InterfaceRepository
from network_manager.repositories.scan_repository import ScanRepository, StoredResult
from network_manager.services.equipment_service import EquipmentInput, EquipmentService, InterfaceInput

log = logging.getLogger(__name__)


@dataclass
class ScanRecord:
    """Ce que la page transmet après un scan (le scan lui-même tourne hors du service)."""

    cidr: str
    method: str
    started_at: str
    finished_at: str
    addresses_scanned: int
    replies: list[ArpReply]
    cancelled: bool = False
    scheduled: bool = False
    """Scan lancé automatiquement par la planification (et non par l'utilisateur)."""
    site_id: int | None = None
    interface_name: str | None = None


@dataclass
class DiscoveryRow:
    """Une ligne de l'écran de résultats : appareil détecté (ou équipement non détecté)."""

    status: MatchStatus
    ip_address: str | None
    mac_address: str | None
    vendor: str | None = None
    hostname: str | None = None
    detected_at: str | None = None
    result_id: int | None = None
    equipment_id: int | None = None
    equipment_name: str | None = None
    interface_id: int | None = None
    known_ip: str | None = None
    """IP enregistrée dans l'inventaire (pour « IP modifiée »)."""
    known_mac: str | None = None
    """MAC enregistrée dans l'inventaire (pour « Conflit d'adresse »)."""
    imported: bool = False
    ipv6: list[str] = field(default_factory=list)
    """Adresses IPv6 observées pour cette MAC (table des voisins IPv6)."""

    @property
    def stable_ipv6(self) -> list[str]:
        """Adresses IPv6 à enregistrer dans l'inventaire : publiques et privées (ULA).
        Les adresses locales au lien (fe80::) ne servent qu'au segment local."""
        return [a for a in self.ipv6 if not a.startswith("fe80:")]

    @property
    def random_mac(self) -> bool:
        return bool(self.mac_address) and mac.is_locally_administered(self.mac_address)

    @property
    def ip_num(self) -> int:
        return int(IPv4Address(self.ip_address)) if self.ip_address else -1

    @property
    def actionable(self) -> bool:
        """Lignes pour lesquelles une action d'import est possible."""
        return self.status in (MatchStatus.NEW, MatchStatus.IP_CHANGED, MatchStatus.MAC_UNKNOWN) and not self.imported

    @property
    def detail(self) -> str:
        match self.status:
            case MatchStatus.KNOWN:
                return f"« {self.equipment_name} »"
            case MatchStatus.IP_CHANGED:
                return f"« {self.equipment_name} » était en {self.known_ip or 'aucune IP'}"
            case MatchStatus.MAC_UNKNOWN:
                return f"« {self.equipment_name} » : MAC non renseignée"
            case MatchStatus.IP_CONFLICT:
                return f"IP de « {self.equipment_name} » (MAC {self.known_mac})"
            case MatchStatus.MISSING:
                return f"« {self.equipment_name} » ne répond pas"
        return "Importé" if self.imported else ""


@dataclass
class NewEquipment:
    """Complément d'information saisi par l'utilisateur pour importer un nouvel appareil."""

    name: str
    type: EquipmentType = EquipmentType.OTHER
    status: EquipmentStatus = EquipmentStatus.TO_IDENTIFY
    site_id: int | None = None


def suggested_name(row: DiscoveryRow) -> str:
    """Nom proposé à l'import : nom DNS court (« pc-compta.home » -> « pc-compta ») ou adresse IP."""
    if row.hostname:
        return row.hostname.split(".")[0]
    return f"Appareil {row.ip_address}"


class DiscoveryService:
    def __init__(self, conn: sqlite3.Connection, equipment_service: EquipmentService) -> None:
        self._conn = conn
        self._scans = ScanRepository(conn)
        self._interfaces = InterfaceRepository(conn)
        self._equipment = EquipmentRepository(conn)
        self._equipment_service = equipment_service

    # ------------------------------------------------------------------ scans

    def record_scan(self, record: ScanRecord) -> Scan:
        """Enregistre un scan terminé, ses résultats et met à jour les dates de détection."""
        network = IPv4Network(record.cidr)
        results = [
            StoredResult(id=None, scan_id=None, ip_address=r.ip_address, mac_address=r.mac_address,
                         detected_at=r.detected_at, vendor=oui.vendor(r.mac_address), hostname=r.hostname,
                         ipv6=list(r.ipv6))
            for r in record.replies
        ]
        rows = self._reconcile(network, record.site_id, results)
        by_ip = {row.ip_address: row for row in rows if row.result_id is None and row.status != MatchStatus.MISSING}

        with self._conn:
            scan_id = self._scans.insert_scan(Scan(
                id=None, cidr=str(network), method=record.method, started_at=record.started_at,
                finished_at=record.finished_at, status="CANCELLED" if record.cancelled else "COMPLETED",
                addresses_scanned=record.addresses_scanned, hosts_found=len(results),
                site_id=record.site_id, interface_name=record.interface_name,
                origin="SCHEDULED" if record.scheduled else "MANUAL",
            ))
            for result in results:
                row = by_ip[result.ip_address]
                result.scan_id = scan_id
                result.match_status = row.status
                result.matched_equipment_id = row.equipment_id
                self._scans.insert_result(result)
                # Reconnu par sa MAC : l'équipement est bien présent sur le réseau.
                if row.status in (MatchStatus.KNOWN, MatchStatus.IP_CHANGED):
                    self._equipment.mark_seen(row.equipment_id, result.detected_at)
        log.info("Scan %s : %d appareil(s) sur %d adresse(s)", network, len(results), record.addresses_scanned)
        return self._scans.get_scan(scan_id)

    def latest_scan(self) -> Scan | None:
        return self._scans.latest_scan()

    def list_scans(self, limit: int = 50) -> list[Scan]:
        return self._scans.list_scans(limit)

    def rows(self, scan_id: int) -> list[DiscoveryRow]:
        """Résultats d'un scan rapprochés de l'inventaire ACTUEL (après un import, les lignes
        importées apparaissent donc comme « Connu »)."""
        scan = self._scans.get_scan(scan_id)
        if scan is None:
            raise NotFoundError(f"Scan introuvable (id {scan_id})")
        return self._reconcile(IPv4Network(scan.cidr), scan.site_id, self._scans.results(scan_id))

    # ------------------------------------------------------------------ rapprochement

    def _reconcile(self, network: IPv4Network, site_id: int | None,
                   results: list[StoredResult]) -> list[DiscoveryRow]:
        """Compare chaque appareil détecté à l'inventaire.

        - Recherche par MAC (identifiant matériel, unique) : KNOWN ou IP_CHANGED.
        - Sinon, recherche par IP sur le site scanné : MAC_UNKNOWN (inventaire sans MAC)
          ou IP_CONFLICT (inventaire avec une autre MAC).
        - Sinon : NEW.
        Enfin, les interfaces de l'inventaire situées dans la plage mais non détectées : MISSING.
        """
        in_range = self._interfaces.list_in_range(
            int(network.network_address), int(network.broadcast_address), site_id)
        by_ip = {interface.ip_address: interface for interface in in_range}
        matched_interfaces: set[int] = set()
        rows: list[DiscoveryRow] = []

        for result in results:
            row = DiscoveryRow(
                status=MatchStatus.NEW, ip_address=result.ip_address, mac_address=result.mac_address,
                vendor=result.vendor, hostname=result.hostname, detected_at=result.detected_at,
                result_id=result.id, imported=result.imported, ipv6=list(result.ipv6),
            )
            owner = self._interfaces.find_by_mac(result.mac_address)
            if owner is not None:
                row.status = MatchStatus.KNOWN if owner.ip_address == result.ip_address else MatchStatus.IP_CHANGED
                row.known_ip = owner.ip_address
            else:
                owner = by_ip.get(result.ip_address)
                if owner is not None:
                    row.status = MatchStatus.MAC_UNKNOWN if owner.mac_address is None else MatchStatus.IP_CONFLICT
                    row.known_mac = owner.mac_address
            if owner is not None:
                row.equipment_id = owner.equipment_id
                row.equipment_name = owner.equipment_name
                row.interface_id = owner.id
                matched_interfaces.add(owner.id)
            rows.append(row)

        detected_ips = {result.ip_address for result in results}
        for interface in in_range:
            if interface.id not in matched_interfaces and interface.ip_address not in detected_ips:
                rows.append(DiscoveryRow(
                    status=MatchStatus.MISSING, ip_address=interface.ip_address,
                    mac_address=interface.mac_address, equipment_id=interface.equipment_id,
                    equipment_name=interface.equipment_name, interface_id=interface.id,
                ))
        return sorted(rows, key=lambda row: row.ip_num)

    # ------------------------------------------------------------------ actions d'import

    def new_device_count(self, scan_id: int) -> int:
        """Appareils détectés par ce scan, absents de l'inventaire et pas encore importés."""
        return sum(1 for row in self.rows(scan_id) if row.status == MatchStatus.NEW and not row.imported)

    def import_new(self, row: DiscoveryRow, data: NewEquipment) -> Equipment:
        """Crée l'équipement détecté, avec une interface (IP + MAC) ; le réseau est déduit de l'IP."""
        self._require(row, MatchStatus.NEW)
        vendor = row.vendor if row.vendor and row.vendor != oui.RANDOM_MAC_LABEL else ""
        equipment = self._equipment_service.create(
            EquipmentInput(name=data.name, type=data.type, status=data.status, site_id=data.site_id,
                           manufacturer=vendor,
                           comments=f"Importé depuis la découverte réseau ({row.detected_at})"),
            InterfaceInput(ip_address=row.ip_address, mac_address=row.mac_address,
                           ipv6_addresses=" ".join(row.stable_ipv6)),
            source=ChangeSource.DISCOVERY,
        )
        self._finish_import(row, equipment.id)
        return equipment

    def apply_ip_change(self, row: DiscoveryRow) -> None:
        """L'équipement a changé d'adresse IP : on met à jour son interface.
        Le réseau et le VLAN sont recalculés à partir de la nouvelle adresse."""
        self._require(row, MatchStatus.IP_CHANGED)
        interface = self._equipment_service.get_interface(row.interface_id)
        self._equipment_service.update_interface(interface.id, InterfaceInput(
            name=interface.name, ip_address=row.ip_address, mac_address=interface.mac_address or "",
            is_primary=interface.is_primary,
        ), source=ChangeSource.DISCOVERY)
        self._finish_import(row, interface.equipment_id)

    def complete_mac(self, row: DiscoveryRow) -> None:
        """L'inventaire connaissait l'IP mais pas la MAC : on la complète, sans rien changer d'autre."""
        self._require(row, MatchStatus.MAC_UNKNOWN)
        interface = self._equipment_service.get_interface(row.interface_id)
        self._equipment_service.update_interface(interface.id, InterfaceInput(
            name=interface.name, ip_address=interface.ip_address or "", mac_address=row.mac_address,
            network_id=interface.network_id, vlan_id=interface.vlan_id, is_primary=interface.is_primary,
        ), source=ChangeSource.DISCOVERY)
        self._finish_import(row, interface.equipment_id)

    def _require(self, row: DiscoveryRow, status: MatchStatus) -> None:
        if row.status != status or row.imported or row.result_id is None:
            raise ConflictError(f"Action impossible pour {row.ip_address} ({row.status.label})")

    def _finish_import(self, row: DiscoveryRow, equipment_id: int) -> None:
        with self._conn:
            self._scans.mark_imported(row.result_id, equipment_id)
            self._equipment.mark_seen(equipment_id, row.detected_at)
        row.imported = True
