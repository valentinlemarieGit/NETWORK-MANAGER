from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from ipaddress import IPv4Network

from network_manager.domain import ip
from network_manager.domain.errors import ConflictError, NotFoundError, ValidationError
from network_manager.domain.models import Network
from network_manager.repositories.network_repository import NetworkRepository
from network_manager.repositories.site_repository import SiteRepository
from network_manager.repositories.vlan_repository import VlanRepository
from network_manager.services import text

log = logging.getLogger(__name__)


@dataclass
class NetworkInput:
    site_id: int | None
    name: str
    cidr: str
    vlan_id: int | None = None
    parent_id: int | None = None
    gateway: str = ""
    dns_servers: str = ""
    description: str = ""


class NetworkService:
    """Règles métier des réseaux.

    Règles de cohérence sur un même site :
    - un réseau ne peut pas être enregistré deux fois ;
    - deux réseaux ne peuvent pas se chevaucher, sauf s'ils sont liés par la hiérarchie
      parent / sous-réseau (le sous-réseau est alors inclus dans son parent) ;
    - le VLAN et le réseau parent doivent appartenir au même site.
    Entre deux sites différents, les chevauchements sont autorisés : les plages privées
    (192.168.1.0/24…) sont couramment réutilisées d'un site à l'autre.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._networks = NetworkRepository(conn)
        self._sites = SiteRepository(conn)
        self._vlans = VlanRepository(conn)

    def list(self, site_id: int | None = None) -> list[Network]:
        return self._networks.list(site_id)

    def get(self, network_id: int) -> Network:
        network = self._networks.get(network_id)
        if network is None:
            raise NotFoundError(f"Réseau introuvable (id {network_id})")
        return network

    def create(self, data: NetworkInput) -> Network:
        network = self._validate(data, current=None)
        with self._conn:
            network_id = self._networks.insert(network)
        log.info("Réseau créé : %s", network.cidr)
        return self.get(network_id)

    def update(self, network_id: int, data: NetworkInput) -> Network:
        current = self.get(network_id)
        network = self._validate(data, current=current)
        network.id = network_id
        with self._conn:
            self._networks.update(network)
        log.info("Réseau modifié : %s", network.cidr)
        return self.get(network_id)

    def delete(self, network_id: int) -> None:
        network = self.get(network_id)
        if network.child_count:
            raise ConflictError(
                f"Le réseau {network.cidr} contient {network.child_count} sous-réseau(x) : "
                "supprimez-les ou rattachez-les ailleurs d'abord."
            )
        with self._conn:
            self._networks.delete(network_id)
        log.info("Réseau supprimé : %s", network.cidr)

    # ------------------------------------------------------------------ validation

    def _validate(self, data: NetworkInput, current: Network | None) -> Network:
        errors: dict[str, str] = {}

        site = self._sites.get(data.site_id) if data.site_id is not None else None
        if site is None:
            errors["site_id"] = "Choisissez un site"
        elif current and current.site_id != site.id and current.child_count:
            errors["site_id"] = "Ce réseau contient des sous-réseaux : impossible de changer de site"

        name = text.required(data.name)
        if not name:
            errors["name"] = "Le nom est obligatoire"
        elif len(name) > 100:
            errors["name"] = "100 caractères maximum"

        subnet: IPv4Network | None = None
        try:
            subnet = ip.parse_network(data.cidr)
        except ValueError as exc:
            errors["cidr"] = str(exc)

        if data.vlan_id is not None:
            vlan = self._vlans.get(data.vlan_id)
            if vlan is None:
                errors["vlan_id"] = "VLAN introuvable"
            elif site and vlan.site_id != site.id:
                errors["vlan_id"] = "Ce VLAN appartient à un autre site"

        gateway: str | None = None
        if (data.gateway or "").strip():
            try:
                address = ip.parse_address(data.gateway)
            except ValueError as exc:
                errors["gateway"] = str(exc)
            else:
                if subnet and not ip.is_usable_host(address, subnet):
                    errors["gateway"] = f"La passerelle doit être une adresse d'hôte de {subnet}"
                gateway = str(address)

        dns_servers: list[str] = []
        try:
            dns_servers = ip.parse_address_list(data.dns_servers)
        except ValueError as exc:
            errors["dns_servers"] = str(exc)

        if site and subnet:
            self._check_topology(errors, site.id, subnet, data.parent_id, current.id if current else None)

        if errors:
            raise ValidationError(errors)
        return Network(
            id=None,
            site_id=site.id,
            name=name,
            cidr=str(subnet),
            vlan_id=data.vlan_id,
            parent_id=data.parent_id,
            gateway=gateway,
            dns_servers=dns_servers,
            description=text.optional(data.description),
        )

    def _check_topology(self, errors: dict[str, str], site_id: int, subnet: IPv4Network,
                        parent_id: int | None, current_id: int | None) -> None:
        """Vérifie doublons, hiérarchie parent / sous-réseaux et chevauchements sur le site."""
        others = {n.id: n for n in self._networks.list(site_id) if n.id != current_id}

        duplicate = next((n for n in others.values() if n.ip_network == subnet), None)
        if duplicate:
            errors["cidr"] = f"Le réseau {subnet} existe déjà sur ce site ({duplicate.name})"
            return

        descendants = _descendants(current_id, others) if current_id else set()
        ancestors: set[int] = set()

        if parent_id is not None:
            parent = others.get(parent_id)
            if parent_id == current_id:
                errors["parent_id"] = "Un réseau ne peut pas être son propre parent"
                return
            if parent is None:
                errors["parent_id"] = "Le réseau parent doit appartenir au même site"
                return
            if parent_id in descendants:
                errors["parent_id"] = "Ce réseau est un de ses sous-réseaux : la hiérarchie formerait une boucle"
                return
            if not subnet.subnet_of(parent.ip_network):
                errors["parent_id"] = f"{subnet} n'est pas inclus dans le réseau parent {parent.cidr}"
                return
            ancestors = _ancestors(parent_id, others)

        # En modification : les sous-réseaux directs doivent rester inclus dans la nouvelle plage.
        if current_id is not None:
            for child in others.values():
                if child.parent_id == current_id and not child.ip_network.subnet_of(subnet):
                    errors["cidr"] = f"Le sous-réseau {child.cidr} ne serait plus inclus dans {subnet}"
                    return

        for other in others.values():
            if other.id in ancestors or other.id in descendants:
                continue
            if other.ip_network.overlaps(subnet):
                hint = ""
                if subnet.subnet_of(other.ip_network):
                    hint = " — s'il s'agit d'un sous-réseau, choisissez-le comme réseau parent"
                errors["cidr"] = f"Chevauche le réseau {other.cidr} ({other.name}){hint}"
                return


def _ancestors(network_id: int, networks: dict[int, Network]) -> set[int]:
    """Remonte la chaîne des parents : sous-réseau -> parent -> grand-parent…"""
    result: set[int] = set()
    current: int | None = network_id
    while current is not None and current in networks and current not in result:
        result.add(current)
        current = networks[current].parent_id
    return result


def _descendants(network_id: int, networks: dict[int, Network]) -> set[int]:
    """Tous les sous-réseaux, à toutes les profondeurs (parcours en largeur)."""
    result: set[int] = set()
    to_visit = [network_id]
    while to_visit:
        parent = to_visit.pop()
        for candidate in networks.values():
            if candidate.parent_id == parent and candidate.id not in result:
                result.add(candidate.id)
                to_visit.append(candidate.id)
    return result
