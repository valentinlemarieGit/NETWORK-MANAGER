from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass

from network_manager.domain.errors import NotFoundError, ValidationError
from network_manager.domain.models import Vlan
from network_manager.repositories.site_repository import SiteRepository
from network_manager.repositories.vlan_repository import VlanRepository
from network_manager.services import text

log = logging.getLogger(__name__)

# Propositions affichées dans le formulaire (l'utilisateur peut saisir autre chose).
USAGE_SUGGESTIONS = (
    "Administration", "Utilisateurs", "Serveurs", "Téléphonie", "Wi-Fi", "Invités",
    "Management", "DMZ", "Impression", "Vidéosurveillance",
)


@dataclass
class VlanInput:
    site_id: int | None
    vlan_number: int | None
    name: str
    usage: str = ""
    description: str = ""


class VlanService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._vlans = VlanRepository(conn)
        self._sites = SiteRepository(conn)

    def list(self, site_id: int | None = None) -> list[Vlan]:
        return self._vlans.list(site_id)

    def get(self, vlan_id: int) -> Vlan:
        vlan = self._vlans.get(vlan_id)
        if vlan is None:
            raise NotFoundError(f"VLAN introuvable (id {vlan_id})")
        return vlan

    def create(self, data: VlanInput) -> Vlan:
        vlan = self._validate(data, current=None)
        with self._conn:
            vlan_id = self._vlans.insert(vlan)
        log.info("VLAN %d créé", vlan.vlan_number)
        return self.get(vlan_id)

    def update(self, vlan_id: int, data: VlanInput) -> Vlan:
        current = self.get(vlan_id)
        vlan = self._validate(data, current=current)
        vlan.id = vlan_id
        with self._conn:
            self._vlans.update(vlan)
        log.info("VLAN %d modifié", vlan.vlan_number)
        return self.get(vlan_id)

    def delete(self, vlan_id: int) -> None:
        """Supprime le VLAN ; ses réseaux sont détachés (ON DELETE SET NULL), pas supprimés."""
        vlan = self.get(vlan_id)
        with self._conn:
            self._vlans.delete(vlan_id)
        log.info("VLAN %d supprimé (%d réseau(x) détaché(s))", vlan.vlan_number, vlan.network_count)

    def _validate(self, data: VlanInput, current: Vlan | None) -> Vlan:
        errors: dict[str, str] = {}

        site = self._sites.get(data.site_id) if data.site_id is not None else None
        if site is None:
            errors["site_id"] = "Choisissez un site"
        elif current and current.site_id != site.id and current.network_count:
            errors["site_id"] = (
                f"Ce VLAN porte {current.network_count} réseau(x) : impossible de le déplacer vers un autre site"
            )

        number = data.vlan_number
        if number is None or not 1 <= number <= 4094:
            errors["vlan_number"] = "Le numéro de VLAN doit être compris entre 1 et 4094"
        elif site and self._vlans.number_exists(site.id, number, current.id if current else None):
            errors["vlan_number"] = f"Le VLAN {number} existe déjà sur ce site"

        name = text.required(data.name)
        if not name:
            errors["name"] = "Le nom est obligatoire"
        elif len(name) > 64:
            errors["name"] = "64 caractères maximum"

        if errors:
            raise ValidationError(errors)
        return Vlan(
            id=None,
            site_id=site.id,
            vlan_number=number,
            name=name,
            usage=text.optional(data.usage),
            description=text.optional(data.description),
        )
