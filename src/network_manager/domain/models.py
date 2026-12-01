"""Objets métier, sous forme de dataclasses (classes de données : Python génère
automatiquement le constructeur, l'affichage et la comparaison)."""

from dataclasses import dataclass, field
from ipaddress import IPv4Network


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

    @property
    def ip_network(self) -> IPv4Network:
        return IPv4Network(self.cidr)

    @property
    def vlan_label(self) -> str | None:
        return f"{self.vlan_number} – {self.vlan_name}" if self.vlan_number is not None else None
