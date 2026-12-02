"""Objets métier, sous forme de dataclasses (classes de données : Python génère
automatiquement le constructeur, l'affichage et la comparaison)."""

from dataclasses import dataclass, field
from enum import StrEnum
from ipaddress import IPv4Address, IPv4Network


@dataclass
class Site:
    id: int | None
    code: str
    name: str
    address: str | None = None
    description: str | None = None
    notes: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    # Valeurs calculées à la lecture (jointures), jamais enregistrées.
    network_count: int = 0
    vlan_count: int = 0
    equipment_count: int = 0

    @property
    def label(self) -> str:
        return f"{self.code} – {self.name}"


@dataclass
class Vlan:
    id: int | None
    site_id: int
    vlan_number: int
    name: str
    usage: str | None = None
    description: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    site_name: str | None = None
    network_count: int = 0

    @property
    def label(self) -> str:
        return f"VLAN {self.vlan_number} – {self.name}"


@dataclass
class Network:
    id: int | None
    site_id: int
    name: str
    cidr: str
    vlan_id: int | None = None
    parent_id: int | None = None
    gateway: str | None = None
    dns_servers: list[str] = field(default_factory=list)
    description: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    site_name: str | None = None
    vlan_number: int | None = None
    vlan_name: str | None = None
    parent_cidr: str | None = None
    child_count: int = 0
    interface_count: int = 0

    @property
    def ip_network(self) -> IPv4Network:
        return IPv4Network(self.cidr)

    @property
    def vlan_label(self) -> str | None:
        return f"{self.vlan_number} – {self.vlan_name}" if self.vlan_number is not None else None

    @property
    def label(self) -> str:
        return f"{self.cidr} – {self.name}"


# --------------------------------------------------------------------------- équipements

class EquipmentType(StrEnum):
    """Type d'équipement. StrEnum : chaque membre EST une chaîne (« SERVER »), stockée telle
    quelle en base ; le libellé français n'est utilisé qu'à l'affichage."""

    COMPUTER = "COMPUTER"
    SERVER = "SERVER"
    ROUTER = "ROUTER"
    SWITCH = "SWITCH"
    FIREWALL = "FIREWALL"
    PRINTER = "PRINTER"
    ACCESS_POINT = "ACCESS_POINT"
    IP_PHONE = "IP_PHONE"
    OTHER = "OTHER"

    @property
    def label(self) -> str:
        return _TYPE_LABELS[self]


_TYPE_LABELS = {
    EquipmentType.COMPUTER: "Ordinateur",
    EquipmentType.SERVER: "Serveur",
    EquipmentType.ROUTER: "Routeur",
    EquipmentType.SWITCH: "Switch",
    EquipmentType.FIREWALL: "Firewall",
    EquipmentType.PRINTER: "Imprimante",
    EquipmentType.ACCESS_POINT: "Point d'accès Wi-Fi",
    EquipmentType.IP_PHONE: "Téléphone IP",
    EquipmentType.OTHER: "Équipement réseau divers",
}


class EquipmentStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    MAINTENANCE = "MAINTENANCE"
    OUT_OF_SERVICE = "OUT_OF_SERVICE"
    TO_IDENTIFY = "TO_IDENTIFY"

    @property
    def label(self) -> str:
        return _STATUS_LABELS[self]


_STATUS_LABELS = {
    EquipmentStatus.ACTIVE: "Actif",
    EquipmentStatus.INACTIVE: "Inactif",
    EquipmentStatus.MAINTENANCE: "En maintenance",
    EquipmentStatus.OUT_OF_SERVICE: "Hors service",
    EquipmentStatus.TO_IDENTIFY: "À identifier",
}


class InterventionType(StrEnum):
    REPLACEMENT = "REPLACEMENT"
    IP_CHANGE = "IP_CHANGE"
    VLAN_CHANGE = "VLAN_CHANGE"
    INCIDENT = "INCIDENT"
    MAINTENANCE = "MAINTENANCE"
    INSTALLATION = "INSTALLATION"
    CONFIGURATION = "CONFIGURATION"
    OTHER = "OTHER"

    @property
    def label(self) -> str:
        return _INTERVENTION_LABELS[self]


_INTERVENTION_LABELS = {
    InterventionType.REPLACEMENT: "Remplacement d'équipement",
    InterventionType.IP_CHANGE: "Changement d'adresse IP",
    InterventionType.VLAN_CHANGE: "Modification de VLAN",
    InterventionType.INCIDENT: "Incident réseau",
    InterventionType.MAINTENANCE: "Maintenance",
    InterventionType.INSTALLATION: "Installation",
    InterventionType.CONFIGURATION: "Configuration",
    InterventionType.OTHER: "Autre",
}


class InterventionResult(StrEnum):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILURE = "FAILURE"
    PENDING = "PENDING"

    @property
    def label(self) -> str:
        return _RESULT_LABELS[self]


_RESULT_LABELS = {
    InterventionResult.SUCCESS: "Réussie",
    InterventionResult.PARTIAL: "Partielle",
    InterventionResult.FAILURE: "Échec",
    InterventionResult.PENDING: "En cours / planifiée",
}


class ChangeSource(StrEnum):
    """Origine d'une modification enregistrée dans l'historique."""

    MANUAL = "MANUAL"
    DISCOVERY = "DISCOVERY"
    IMPORT = "IMPORT"

    @property
    def label(self) -> str:
        return {"MANUAL": "Saisie manuelle", "DISCOVERY": "Découverte réseau", "IMPORT": "Import CSV"}[self.value]


@dataclass
class Intervention:
    id: int | None
    equipment_id: int
    performed_on: str
    """Date au format AAAA-MM-JJ."""
    type: InterventionType
    description: str
    result: InterventionResult
    technician: str | None = None
    comments: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    equipment_name: str | None = None
    equipment_type: EquipmentType | None = None
    site_name: str | None = None


@dataclass
class HistoryEntry:
    id: int | None
    equipment_id: int
    changed_at: str
    field: str
    old_value: str | None
    new_value: str | None
    source: ChangeSource


class MatchStatus(StrEnum):
    """Résultat du rapprochement entre un appareil détecté et l'inventaire."""

    NEW = "NEW"                  # MAC et IP inconnues : nouvel appareil
    KNOWN = "KNOWN"              # MAC connue, même IP
    IP_CHANGED = "IP_CHANGED"    # MAC connue, mais l'inventaire indique une autre IP
    MAC_UNKNOWN = "MAC_UNKNOWN"  # IP connue dans l'inventaire, mais sans MAC renseignée
    IP_CONFLICT = "IP_CONFLICT"  # IP connue avec une AUTRE MAC : à vérifier
    MISSING = "MISSING"          # dans l'inventaire et la plage scannée, mais pas détecté

    @property
    def label(self) -> str:
        return _MATCH_LABELS[self]


_MATCH_LABELS = {
    MatchStatus.NEW: "Nouveau",
    MatchStatus.KNOWN: "Connu",
    MatchStatus.IP_CHANGED: "IP modifiée",
    MatchStatus.MAC_UNKNOWN: "MAC à compléter",
    MatchStatus.IP_CONFLICT: "Conflit d'adresse",
    MatchStatus.MISSING: "Non détecté",
}


@dataclass
class Scan:
    id: int | None
    cidr: str
    method: str
    started_at: str
    finished_at: str
    status: str
    addresses_scanned: int
    hosts_found: int
    site_id: int | None = None
    site_name: str | None = None
    interface_name: str | None = None
    origin: str = "MANUAL"
    """« MANUAL » (lancé à la main) ou « SCHEDULED » (scan automatique)."""


@dataclass
class NetworkInterface:
    id: int | None
    equipment_id: int | None
    name: str
    mac_address: str | None = None
    ip_address: str | None = None
    network_id: int | None = None
    vlan_id: int | None = None
    is_primary: bool = False
    ipv6_addresses: list[str] = field(default_factory=list)
    """Adresses IPv6 de l'interface (forme courte), table interface_ipv6."""
    # Valeurs lues par jointure
    equipment_name: str | None = None
    network_cidr: str | None = None
    network_name: str | None = None
    vlan_number: int | None = None
    vlan_name: str | None = None

    @property
    def ip_num(self) -> int | None:
        return int(IPv4Address(self.ip_address)) if self.ip_address else None

    @property
    def vlan_label(self) -> str | None:
        return f"{self.vlan_number} – {self.vlan_name}" if self.vlan_number is not None else None


@dataclass
class Equipment:
    id: int | None
    name: str
    type: EquipmentType
    status: EquipmentStatus = EquipmentStatus.TO_IDENTIFY
    manufacturer: str | None = None
    model: str | None = None
    serial_number: str | None = None
    site_id: int | None = None
    location: str | None = None
    description: str | None = None
    comments: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    last_seen_at: str | None = None
    site_name: str | None = None
    # Interface principale (liste) ou toutes les interfaces (fiche détaillée).
    primary_interface: NetworkInterface | None = None
    interfaces: list[NetworkInterface] = field(default_factory=list)
    interface_count: int = 0


@dataclass
class PhysicalLink:
    """Câble entre deux équipements, observé par LLDP (port de chaque côté)."""

    id: int | None
    equipment_a_id: int
    port_a: str
    equipment_b_id: int
    port_b: str
    first_seen_at: str | None = None
    last_seen_at: str | None = None
    source: str = "LLDP"
    # Valeurs lues par jointure
    equipment_a_name: str | None = None
    equipment_b_name: str | None = None

    def other_end(self, equipment_id: int) -> tuple[int, str, str, str | None]:
        """(id du voisin, port local, port du voisin, nom du voisin) vu depuis equipment_id."""
        if equipment_id == self.equipment_a_id:
            return self.equipment_b_id, self.port_a, self.port_b, self.equipment_b_name
        return self.equipment_a_id, self.port_b, self.port_a, self.equipment_a_name
