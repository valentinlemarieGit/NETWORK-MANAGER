"""Règles métier de l'inventaire : équipements et interfaces réseau."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass

from network_manager.domain import ip, mac
from network_manager.domain.errors import NotFoundError, ValidationError
from network_manager.domain.models import (
    ChangeSource,
    Equipment,
    EquipmentStatus,
    EquipmentType,
    HistoryEntry,
    Network,
    NetworkInterface,
)
from network_manager.repositories.equipment_repository import EquipmentFilter, EquipmentRepository
from network_manager.repositories.history_repository import HistoryRepository
from network_manager.repositories.interface_repository import InterfaceRepository
from network_manager.repositories.network_repository import NetworkRepository
from network_manager.repositories.site_repository import SiteRepository
from network_manager.repositories.vlan_repository import VlanRepository
from network_manager.services import text

log = logging.getLogger(__name__)

DEFAULT_INTERFACE_NAME = "Principale"


def _equipment_values(e: Equipment, site_name: str | None) -> dict[str, str | None]:
    """Valeurs lisibles des champs suivis par l'historique (libellé -> valeur affichée)."""
    return {
        "Nom": e.name,
        "Type": e.type.label,
        "Statut": e.status.label,
        "Constructeur": e.manufacturer,
        "Modèle": e.model,
        "N° de série": e.serial_number,
        "Site": site_name,
        "Emplacement": e.location,
        "Description": e.description,
        "Commentaires": e.comments,
    }


def _interface_values(i: NetworkInterface) -> dict[str, str | None]:
    return {
        "nom": i.name,
        "adresse IP": i.ip_address,
        "adresse MAC": i.mac_address,
        "adresses IPv6": " ".join(i.ipv6_addresses) or None,
        "réseau": i.network_cidr,
        "VLAN": str(i.vlan_number) if i.vlan_number is not None else None,
    }


def _interface_summary(i: NetworkInterface) -> str:
    return f"{i.ip_address or 'sans IP'} · {i.mac_address or 'sans MAC'}"


def _to_enum(enum_class, value):
    """« SERVER » ou EquipmentType.SERVER -> EquipmentType.SERVER ; valeur inconnue -> None."""
    if value is None or value == "":
        return None
    try:
        return enum_class(value)
    except ValueError:
        return None


@dataclass
class EquipmentInput:
    name: str
    type: EquipmentType | None
    status: EquipmentStatus | None = EquipmentStatus.TO_IDENTIFY
    manufacturer: str = ""
    model: str = ""
    serial_number: str = ""
    site_id: int | None = None
    location: str = ""
    description: str = ""
    comments: str = ""


@dataclass
class InterfaceInput:
    name: str = DEFAULT_INTERFACE_NAME
    ip_address: str = ""
    mac_address: str = ""
    network_id: int | None = None
    """None = détection automatique du réseau à partir de l'adresse IP."""
    vlan_id: int | None = None
    """None = VLAN du réseau, s'il en a un."""
    is_primary: bool = False
    ipv6_addresses: str = ""
    """Une ou plusieurs adresses IPv6, séparées par des espaces, virgules ou retours à la ligne."""

    def is_empty(self) -> bool:
        return not (self.ip_address.strip() or self.mac_address.strip() or self.ipv6_addresses.strip())


class EquipmentService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._equipment = EquipmentRepository(conn)
        self._interfaces = InterfaceRepository(conn)
        self._networks = NetworkRepository(conn)
        self._sites = SiteRepository(conn)
        self._vlans = VlanRepository(conn)
        self._history = HistoryRepository(conn)

    # ------------------------------------------------------------------ lecture

    def list(self, criteria: EquipmentFilter | None = None) -> list[Equipment]:
        return self._equipment.list(criteria)

    def get(self, equipment_id: int) -> Equipment:
        """Équipement complet, avec toutes ses interfaces (pour la fiche détaillée)."""
        equipment = self._equipment.get(equipment_id)
        if equipment is None:
            raise NotFoundError(f"Équipement introuvable (id {equipment_id})")
        equipment.interfaces = self._interfaces.list_for_equipment(equipment_id)
        return equipment

    def get_interface(self, interface_id: int) -> NetworkInterface:
        interface = self._interfaces.get(interface_id)
        if interface is None:
            raise NotFoundError(f"Interface introuvable (id {interface_id})")
        return interface

    def interfaces_in_network(self, network_id: int) -> list[NetworkInterface]:
        return self._interfaces.list_for_network(network_id)

    def detect_network(self, ip_address: str, site_id: int | None) -> Network | None:
        """Réseau enregistré qui contient l'adresse : le plus précis (ex. /24 plutôt que /16).

        Sans site connu, on ne choisit que si tous les réseaux candidats sont sur le même site :
        192.168.1.10 peut appartenir au 192.168.1.0/24 d'Albi comme à celui de Toulouse.
        """
        try:
            address = ip.parse_address(ip_address)
        except ValueError:
            return None
        candidates = self._networks.find_containing(int(address), site_id)
        if not candidates:
            return None
        if site_id is None and len({n.site_id for n in candidates}) > 1:
            return None
        return candidates[0]

    # ------------------------------------------------------------------ équipements

    def validate_new(self, data: EquipmentInput,
                     primary: InterfaceInput | None = None) -> tuple[Equipment, NetworkInterface | None]:
        """Valide un nouvel équipement (et son interface principale) SANS rien enregistrer.

        Utilisé par create() et par l'aperçu de l'import CSV : les deux appliquent exactement
        les mêmes règles. L'équipement ET l'interface sont validés avant de signaler les
        erreurs, pour que l'utilisateur voie tous les champs à corriger en une seule fois.
        """
        errors: dict[str, str] = {}
        equipment = interface = None
        try:
            equipment = self._validate_equipment(data, current=None)
        except ValidationError as exc:
            errors.update(exc.errors)
        if primary is not None and not primary.is_empty():
            try:
                interface = self._validate_interface(primary, data.site_id, current=None, prefix="interface.")
            except ValidationError as exc:
                errors.update(exc.errors)
        if errors:
            raise ValidationError(errors)
        return equipment, interface

    def create(self, data: EquipmentInput, primary: InterfaceInput | None = None,
               source: ChangeSource = ChangeSource.MANUAL) -> Equipment:
        """Crée l'équipement et, si elle est renseignée, son interface principale,
        dans UNE transaction : soit tout est enregistré, soit rien."""
        equipment, interface = self.validate_new(data, primary)
        with self._conn:
            equipment_id = self._equipment.insert(equipment)
            self._history.insert(equipment_id, "Équipement", None, "créé", source)
            if interface is not None:
                interface.equipment_id = equipment_id
                interface.is_primary = True
                interface_id = self._interfaces.insert(interface)
                self._log_interface_added(self._interfaces.get(interface_id), source)
        log.info("Équipement créé : %s", equipment.name)
        return self.get(equipment_id)

    def update(self, equipment_id: int, data: EquipmentInput,
               source: ChangeSource = ChangeSource.MANUAL) -> Equipment:
        current = self.get(equipment_id)
        equipment = self._validate_equipment(data, current=current)
        equipment.id = equipment_id
        new_site = self._sites.get(equipment.site_id) if equipment.site_id is not None else None
        with self._conn:
            self._equipment.update(equipment)
            self._log_changes(equipment_id, "",
                              _equipment_values(current, current.site_name),
                              _equipment_values(equipment, new_site.name if new_site else None), source)
        log.info("Équipement modifié : %s", equipment.name)
        return self.get(equipment_id)

    def history(self, equipment_id: int) -> list[HistoryEntry]:
        """Journal automatique des modifications, du plus récent au plus ancien."""
        return self._history.list_for_equipment(equipment_id)

    def delete(self, equipment_id: int) -> None:
        equipment = self.get(equipment_id)
        with self._conn:  # les interfaces sont supprimées par ON DELETE CASCADE
            self._equipment.delete(equipment_id)
        log.info("Équipement supprimé : %s", equipment.name)

    # ------------------------------------------------------------------ interfaces

    def add_interface(self, equipment_id: int, data: InterfaceInput,
                      source: ChangeSource = ChangeSource.MANUAL) -> NetworkInterface:
        equipment = self.get(equipment_id)
        interface = self._validate_interface(data, equipment.site_id, current=None)
        interface.equipment_id = equipment_id
        # La première interface devient automatiquement la principale.
        interface.is_primary = data.is_primary or not equipment.interfaces
        with self._conn:
            if interface.is_primary:
                self._interfaces.clear_primary(equipment_id)
            interface_id = self._interfaces.insert(interface)
            self._log_interface_added(self._interfaces.get(interface_id), source)
        return self.get_interface(interface_id)

    def update_interface(self, interface_id: int, data: InterfaceInput,
                         source: ChangeSource = ChangeSource.MANUAL) -> NetworkInterface:
        current = self.get_interface(interface_id)
        equipment = self.get(current.equipment_id)
        if current.is_primary and not data.is_primary:
            raise ValidationError({"is_primary": "Désignez une autre interface comme principale à la place"})
        interface = self._validate_interface(data, equipment.site_id, current=current)
        interface.id = interface_id
        interface.equipment_id = current.equipment_id
        interface.is_primary = data.is_primary
        with self._conn:
            if interface.is_primary and not current.is_primary:
                self._interfaces.clear_primary(current.equipment_id)
            self._interfaces.update(interface)
            # Relecture DANS la transaction : on obtient le réseau et le VLAN recalculés.
            updated = self._interfaces.get(interface_id)
            self._log_changes(current.equipment_id, f"Interface {current.name} : ",
                              _interface_values(current), _interface_values(updated), source)
            if interface.is_primary and not current.is_primary:
                self._history.insert(current.equipment_id, "Interface principale", None, updated.name, source)
        return self.get_interface(interface_id)

    def set_primary_interface(self, interface_id: int, source: ChangeSource = ChangeSource.MANUAL) -> None:
        interface = self.get_interface(interface_id)
        previous = self.get(interface.equipment_id).primary_interface
        with self._conn:
            self._interfaces.clear_primary(interface.equipment_id)
            self._interfaces.set_primary(interface_id)
            self._history.insert(interface.equipment_id, "Interface principale",
                                 previous.name if previous else None, interface.name, source)

    def delete_interface(self, interface_id: int, source: ChangeSource = ChangeSource.MANUAL) -> None:
        interface = self.get_interface(interface_id)
        with self._conn:
            self._interfaces.delete(interface_id)
            self._history.insert(interface.equipment_id, f"Interface {interface.name}",
                                 _interface_summary(interface), "supprimée", source)
            if interface.is_primary:
                # On promeut une autre interface pour que l'équipement en garde une principale.
                remaining = self._interfaces.list_for_equipment(interface.equipment_id)
                if remaining:
                    self._interfaces.set_primary(remaining[0].id)

    # ------------------------------------------------------------------ historique

    def _log_changes(self, equipment_id: int, prefix: str, before: dict[str, str | None],
                     after: dict[str, str | None], source: ChangeSource) -> None:
        """Une ligne d'historique par champ dont la valeur a réellement changé."""
        for field, old_value in before.items():
            new_value = after[field]
            if (old_value or None) != (new_value or None):
                self._history.insert(equipment_id, prefix + field, old_value, new_value, source)

    def _log_interface_added(self, interface: NetworkInterface, source: ChangeSource) -> None:
        self._history.insert(interface.equipment_id, f"Interface {interface.name}", None,
                             f"ajoutée ({_interface_summary(interface)})", source)

    # ------------------------------------------------------------------ validation

    def _validate_equipment(self, data: EquipmentInput, current: Equipment | None) -> Equipment:
        errors: dict[str, str] = {}

        name = text.required(data.name)
        if not name:
            errors["name"] = "Le nom est obligatoire"
        elif len(name) > 100:
            errors["name"] = "100 caractères maximum"

        # Conversion explicite : l'interface peut transmettre une simple chaîne (« SERVER »),
        # par exemple depuis une liste déroulante Qt, ou plus tard depuis un fichier CSV.
        equipment_type = _to_enum(EquipmentType, data.type)
        if equipment_type is None:
            errors["type"] = "Choisissez un type d'équipement"
        status = _to_enum(EquipmentStatus, data.status)
        if status is None:
            errors["status"] = "Choisissez un statut"

        serial = text.optional(data.serial_number)
        if serial:
            owner = self._equipment.find_by_serial(serial, current.id if current else None)
            if owner:
                errors["serial_number"] = f"Numéro de série déjà attribué à « {owner.name} »"

        if data.site_id is not None:
            if self._sites.get(data.site_id) is None:
                errors["site_id"] = "Site introuvable"
            elif current:
                # Changer de site : les interfaces ne doivent pas rester dans les réseaux d'un autre site.
                for interface in current.interfaces:
                    network = self._networks.get(interface.network_id) if interface.network_id else None
                    if network and network.site_id != data.site_id:
                        errors["site_id"] = (
                            f"L'interface « {interface.name} » est dans le réseau {network.cidr} "
                            f"du site {network.site_name} : modifiez-la d'abord"
                        )
                        break

        if errors:
            raise ValidationError(errors)
        return Equipment(
            id=None,
            name=name,
            type=equipment_type,
            status=status,
            manufacturer=text.optional(data.manufacturer),
            model=text.optional(data.model),
            serial_number=serial,
            site_id=data.site_id,
            location=text.optional(data.location),
            description=text.optional(data.description),
            comments=text.optional(data.comments),
        )

    def _validate_interface(self, data: InterfaceInput, site_id: int | None,
                            current: NetworkInterface | None, prefix: str = "") -> NetworkInterface:
        """Valide une interface et résout son réseau et son VLAN.

        prefix permet de nommer les erreurs « interface.ip_address » quand l'interface est
        saisie dans le formulaire de l'équipement (le formulaire sait où afficher le message).
        """
        errors: dict[str, str] = {}
        current_id = current.id if current else None

        name = text.required(data.name) or DEFAULT_INTERFACE_NAME
        if len(name) > 50:
            errors["name"] = "50 caractères maximum"

        mac_address = None
        if data.mac_address.strip():
            try:
                mac_address = mac.normalize(data.mac_address)
            except ValueError as exc:
                errors["mac_address"] = str(exc)
            else:
                owner = self._interfaces.find_by_mac(mac_address, current_id)
                if owner:
                    errors["mac_address"] = f"Adresse MAC déjà utilisée par « {owner.equipment_name} »"

        address = None
        if data.ip_address.strip():
            try:
                address = ip.parse_address(data.ip_address)
            except ValueError as exc:
                errors["ip_address"] = str(exc)

        ipv6_addresses: list[str] = []
        try:
            ipv6_addresses = ip.parse_ipv6_list(data.ipv6_addresses)
        except ValueError as exc:
            errors["ipv6_addresses"] = str(exc)
        for address_v6 in ipv6_addresses:
            if ip.is_link_local_v6(address_v6):
                continue  # fe80::… n'a de sens que sur son segment : pas de contrôle de doublon
            owner = self._interfaces.find_by_ipv6(address_v6, current_id)
            if owner:
                errors["ipv6_addresses"] = f"{address_v6} est déjà attribuée à « {owner.equipment_name} »"
                break

        # Réseau : choisi explicitement, ou détecté à partir de l'adresse IP.
        network: Network | None = None
        if data.network_id is not None:
            network = self._networks.get(data.network_id)
            if network is None:
                errors["network_id"] = "Réseau introuvable"
            elif site_id is not None and network.site_id != site_id:
                errors["network_id"] = "Ce réseau appartient à un autre site que l'équipement"
            elif address is not None and address not in network.ip_network:
                errors["ip_address"] = f"{address} n'appartient pas au réseau {network.cidr}"
        elif address is not None:
            network = self.detect_network(str(address), site_id)

        if network is not None and address is not None and "ip_address" not in errors:
            if not ip.is_usable_host(address, network.ip_network):
                errors["ip_address"] = f"{address} est l'adresse du réseau ou de diffusion de {network.cidr}"
            else:
                owner = self._interfaces.find_by_ip_in_network(network.id, int(address), current_id)
                if owner:
                    errors["ip_address"] = f"{address} est déjà attribuée à « {owner.equipment_name} »"

        # VLAN : choisi explicitement, ou hérité du réseau.
        vlan_id = data.vlan_id
        if vlan_id is not None:
            vlan = self._vlans.get(vlan_id)
            expected_site = network.site_id if network else site_id
            if vlan is None:
                errors["vlan_id"] = "VLAN introuvable"
            elif expected_site is not None and vlan.site_id != expected_site:
                errors["vlan_id"] = "Ce VLAN appartient à un autre site"
        elif network is not None:
            vlan_id = network.vlan_id

        if errors:
            raise ValidationError({prefix + key: message for key, message in errors.items()})
        return NetworkInterface(
            id=None,
            equipment_id=None,
            name=name,
            mac_address=mac_address,
            ip_address=str(address) if address else None,
            network_id=network.id if network else None,
            vlan_id=vlan_id,
            is_primary=data.is_primary,
            ipv6_addresses=ipv6_addresses,
        )
