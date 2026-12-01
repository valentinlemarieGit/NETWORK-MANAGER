from __future__ import annotations

import logging
import re
import sqlite3
from dataclasses import dataclass

from network_manager.domain.errors import ConflictError, NotFoundError, ValidationError
from network_manager.domain.models import Site
from network_manager.repositories.site_repository import SiteRepository
from network_manager.services import text

log = logging.getLogger(__name__)

CODE_PATTERN = re.compile(r"^[A-Z0-9_-]{1,20}$")


@dataclass
class SiteInput:
    """Données saisies dans le formulaire, avant validation."""

    code: str
    name: str
    address: str = ""
    description: str = ""
    notes: str = ""


class SiteService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._sites = SiteRepository(conn)

    def list(self) -> list[Site]:
        return self._sites.list_all()

    def get(self, site_id: int) -> Site:
        site = self._sites.get(site_id)
        if site is None:
            raise NotFoundError(f"Site introuvable (id {site_id})")
        return site

    def create(self, data: SiteInput) -> Site:
        site = self._validate(data, current_id=None)
        with self._conn:  # transaction : COMMIT si tout va bien, ROLLBACK en cas d'exception
            site_id = self._sites.insert(site)
        log.info("Site créé : %s", site.code)
        return self.get(site_id)

    def update(self, site_id: int, data: SiteInput) -> Site:
        self.get(site_id)
        site = self._validate(data, current_id=site_id)
        site.id = site_id
        with self._conn:
            self._sites.update(site)
        log.info("Site modifié : %s", site.code)
        return self.get(site_id)

    def delete(self, site_id: int) -> None:
        site = self.get(site_id)
        if site.network_count or site.vlan_count or site.equipment_count:
            raise ConflictError(
                f"Le site {site.code} contient encore {site.network_count} réseau(x), "
                f"{site.vlan_count} VLAN et {site.equipment_count} équipement(s) : "
                "supprimez-les ou déplacez-les d'abord."
            )
        with self._conn:
            self._sites.delete(site_id)
        log.info("Site supprimé : %s", site.code)

    def _validate(self, data: SiteInput, current_id: int | None) -> Site:
        errors: dict[str, str] = {}

        code = (data.code or "").strip().upper()
        if not code:
            errors["code"] = "Le code est obligatoire"
        elif not CODE_PATTERN.match(code):
            errors["code"] = "Lettres A-Z, chiffres, « - » et « _ » uniquement (20 caractères max.)"
        elif self._sites.code_exists(code, current_id):
            errors["code"] = f"Le code {code} est déjà utilisé"

        name = text.required(data.name)
        if not name:
            errors["name"] = "Le nom est obligatoire"
        elif len(name) > 100:
            errors["name"] = "100 caractères maximum"
        elif self._sites.name_exists(name, current_id):
            errors["name"] = f"Un site nommé « {name} » existe déjà"

        if errors:
            raise ValidationError(errors)
        return Site(
            id=None,
            code=code,
            name=name,
            address=text.optional(data.address),
            description=text.optional(data.description),
            notes=text.optional(data.notes),
        )
