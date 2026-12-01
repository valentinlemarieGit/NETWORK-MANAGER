"""Suivi des interventions et frise chronologique d'un équipement."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import date

from network_manager.domain.errors import NotFoundError, ValidationError
from network_manager.domain.models import Intervention, InterventionResult, InterventionType
from network_manager.repositories.equipment_repository import EquipmentRepository
from network_manager.repositories.history_repository import HistoryRepository
from network_manager.repositories.intervention_repository import InterventionFilter, InterventionRepository
from network_manager.services import text

log = logging.getLogger(__name__)


@dataclass
class InterventionInput:
    equipment_id: int | None
    performed_on: str
    """Date AAAA-MM-JJ."""
    type: InterventionType | str | None
    description: str
    result: InterventionResult | str | None = InterventionResult.SUCCESS
    technician: str = ""
    comments: str = ""


@dataclass
class TimelineEntry:
    """Un événement de la frise : intervention (humaine) ou modification (automatique)."""

    kind: str
    """« intervention » ou « modification »."""
    moment: str
    """Date ou date-heure ISO, utilisée pour le tri."""
    title: str
    detail: str
    origin: str
    intervention_id: int | None = None


class InterventionService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._interventions = InterventionRepository(conn)
        self._equipment = EquipmentRepository(conn)
        self._history = HistoryRepository(conn)

    def list(self, criteria: InterventionFilter | None = None) -> list[Intervention]:
        return self._interventions.list(criteria)

    def get(self, intervention_id: int) -> Intervention:
        intervention = self._interventions.get(intervention_id)
        if intervention is None:
            raise NotFoundError(f"Intervention introuvable (id {intervention_id})")
        return intervention

    def technicians(self) -> list[str]:
        return self._interventions.technicians()

    def create(self, data: InterventionInput) -> Intervention:
        intervention = self.validate(data)
        with self._conn:
            intervention_id = self._interventions.insert(intervention)
        log.info("Intervention enregistrée sur l'équipement %d", intervention.equipment_id)
        return self.get(intervention_id)

    def update(self, intervention_id: int, data: InterventionInput) -> Intervention:
        self.get(intervention_id)
        intervention = self.validate(data)
        intervention.id = intervention_id
        with self._conn:
            self._interventions.update(intervention)
        return self.get(intervention_id)

    def delete(self, intervention_id: int) -> None:
        self.get(intervention_id)
        with self._conn:
            self._interventions.delete(intervention_id)

    def timeline(self, equipment_id: int) -> list[TimelineEntry]:
        """Interventions et modifications de l'équipement, fusionnées du plus récent au plus ancien.

        Les interventions portent une date (jour) ; les modifications une date-heure. En comparant
        les chaînes ISO, « 2026-12-01 » se classe avant « 2026-12-01T10:00:00Z » : à date égale,
        les modifications du jour apparaissent au-dessus de l'intervention.
        """
        entries = [
            TimelineEntry(
                kind="intervention",
                moment=i.performed_on,
                title=i.type.label,
                detail=i.description + (f"\n{i.comments}" if i.comments else ""),
                origin=f"{i.technician or 'Technicien non précisé'} · {i.result.label}",
                intervention_id=i.id,
            )
            for i in self._interventions.list(InterventionFilter(equipment_id=equipment_id))
        ]
        for h in self._history.list_for_equipment(equipment_id):
            if h.old_value is None:
                detail = h.new_value or ""
            elif h.new_value is None:
                detail = f"{h.old_value} → (vide)"
            else:
                detail = f"{h.old_value} → {h.new_value}"
            entries.append(TimelineEntry("modification", h.changed_at, h.field, detail, h.source.label))
        return sorted(entries, key=lambda e: e.moment, reverse=True)

    def exists(self, intervention: Intervention) -> bool:
        """Une intervention identique (même équipement, date, type et description) existe-t-elle ?"""
        return self._interventions.exists(intervention)

    def validate(self, data: InterventionInput) -> Intervention:
        """Valide une saisie SANS l'enregistrer (formulaire et import CSV appliquent les mêmes règles)."""
        errors: dict[str, str] = {}
        if data.equipment_id is None or self._equipment.get(data.equipment_id) is None:
            errors["equipment_id"] = "Choisissez l'équipement concerné"
        try:
            performed_on = date.fromisoformat(data.performed_on).isoformat()
        except (TypeError, ValueError):
            errors["performed_on"] = "Date invalide (format AAAA-MM-JJ)"
            performed_on = ""
        try:
            intervention_type = InterventionType(data.type)
        except ValueError:
            errors["type"] = "Choisissez un type d'intervention"
            intervention_type = None
        try:
            result = InterventionResult(data.result)
        except ValueError:
            errors["result"] = "Choisissez un résultat"
            result = None
        description = (data.description or "").strip()
        if not description:
            errors["description"] = "Décrivez l'intervention"
        elif len(description) > 2000:
            errors["description"] = "2000 caractères maximum"
        if errors:
            raise ValidationError(errors)
        return Intervention(
            id=None,
            equipment_id=data.equipment_id,
            performed_on=performed_on,
            type=intervention_type,
            description=description,
            result=result,
            technician=text.optional(text.required(data.technician)),
            comments=text.optional(data.comments),
        )
