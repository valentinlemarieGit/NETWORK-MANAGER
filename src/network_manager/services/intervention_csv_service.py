"""Import et export des INTERVENTIONS au format CSV, dans un fichier distinct de l'inventaire.

Pourquoi un fichier séparé ? Un équipement a zéro, une ou plusieurs dizaines d'interventions :
les mettre dans le fichier des équipements obligerait à répéter l'équipement sur chaque ligne
ou à empiler des colonnes « intervention 1, 2, 3… ». Deux fichiers, c'est le modèle
relationnel appliqué au CSV : une ligne = un équipement d'un côté, une ligne = une
intervention de l'autre, reliées par une référence.

La référence ne peut pas être l'identifiant interne (id) : il n'a aucun sens pour quelqu'un
qui remplit le fichier dans un tableur. L'équipement est donc désigné par son NOM, avec si
besoin son SITE et son NUMÉRO DE SÉRIE pour lever les ambiguïtés. Une référence ambiguë est
refusée plutôt que rattachée au hasard.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from network_manager.domain.errors import DomainError, ValidationError
from network_manager.domain.models import Equipment, InterventionResult, InterventionType
from network_manager.repositories.equipment_repository import EquipmentRepository
from network_manager.repositories.intervention_repository import InterventionFilter
from network_manager.repositories.site_repository import SiteRepository
from network_manager.services.backup_service import BackupService, Reason
from network_manager.services.csv_format import ImportPreview, ImportRow, key, read_rows, write_rows
from network_manager.services.intervention_service import InterventionInput, InterventionService

log = logging.getLogger(__name__)

COLUMNS = ["equipement", "site", "numero_serie", "date", "type", "description", "technicien",
           "resultat", "commentaires"]
REQUIRED_COLUMNS = ["equipement", "date", "type", "description"]
FIELD_LABELS = {"equipment_id": "équipement", "performed_on": "date", "type": "type",
                "description": "description", "result": "résultat"}

_TYPES = {**{key(t.value): t for t in InterventionType}, **{key(t.label): t for t in InterventionType}}
_RESULTS = {**{key(r.value): r for r in InterventionResult}, **{key(r.label): r for r in InterventionResult}}
_HEADER_ALIASES = {"equipment": "equipement", "nom": "equipement", "nom_equipement": "equipement",
                   "numero_de_serie": "numero_serie", "date_intervention": "date",
                   "type_intervention": "type", "technician": "technicien", "result": "resultat"}
# Ajouts de libellés courants (« Planifiée », « En cours ») pour le résultat « En cours / planifiée ».
_RESULTS.update({"en_cours": InterventionResult.PENDING, "planifiee": InterventionResult.PENDING,
                 "reussi": InterventionResult.SUCCESS, "echoue": InterventionResult.FAILURE})


def parse_date(text: str) -> str | None:
    """« 2026-11-28 » ou « 28/11/2026 » -> « 2026-11-28 » ; None si la date est invalide."""
    value = (text or "").strip()
    for parse in (date.fromisoformat, lambda v: datetime.strptime(v, "%d/%m/%Y").date()):
        try:
            return parse(value).isoformat()
        except ValueError:
            continue
    return None


class InterventionCsvService:
    def __init__(self, interventions: InterventionService, equipment_repo: EquipmentRepository,
                 sites: SiteRepository, backups: BackupService) -> None:
        self._interventions = interventions
        self._equipment_repo = equipment_repo
        self._sites = sites
        self._backups = backups

    # ------------------------------------------------------------------ export

    def export(self, path: str | Path, criteria: InterventionFilter | None = None) -> int:
        """Écrit les interventions (toutes, ou celles qui correspondent aux filtres de la page)."""
        equipment = {e.id: e for e in self._equipment_repo.list()}
        site_codes = {s.id: s.code for s in self._sites.list_all()}
        rows = []
        for i in self._interventions.list(criteria):
            e = equipment.get(i.equipment_id)
            rows.append({
                "equipement": i.equipment_name,
                "site": site_codes.get(e.site_id) if e else None,
                "numero_serie": e.serial_number if e else None,
                "date": i.performed_on, "type": i.type.label, "description": i.description,
                "technicien": i.technician, "resultat": i.result.label, "commentaires": i.comments,
            })
        write_rows(path, COLUMNS, rows)
        log.info("Export CSV des interventions : %d ligne(s) -> %s", len(rows), path)
        return len(rows)

    def write_template(self, path: str | Path) -> None:
        write_rows(path, COLUMNS, [
            {"equipement": "SRV-FICHIERS", "site": "ALB", "date": "2026-11-28", "type": "Maintenance",
             "description": "Mise à jour du firmware", "technicien": "Camille Martin", "resultat": "Réussie"},
            {"equipement": "RTR-ALB-01", "site": "ALB", "date": "28/11/2026", "type": "Incident réseau",
             "description": "Perte de la liaison WAN", "resultat": "En cours / planifiée",
             "commentaires": "Ticket opérateur à suivre"},
        ])

    # ------------------------------------------------------------------ import

    def preview(self, path: str | Path) -> ImportPreview:
        rows, ignored = read_rows(path, COLUMNS, REQUIRED_COLUMNS, _HEADER_ALIASES)
        by_name: dict[str, list[Equipment]] = defaultdict(list)
        for e in self._equipment_repo.list():
            by_name[e.name.casefold()].append(e)
        site_ids = {s.code: s.id for s in self._sites.list_all()}

        seen: dict[tuple, int] = {}
        for row in rows:
            self._validate_row(row, by_name, site_ids)
            if row.ok:
                i = row.data
                first = seen.setdefault((i.equipment_id, i.performed_on, i.type, i.description), row.line)
                if first != row.line:
                    row.errors.append(f"intervention en double avec la ligne {first}")
                    row.data = None
        return ImportPreview(str(path), rows, ignored)

    def apply(self, preview: ImportPreview) -> tuple[int, list[str]]:
        created, errors = 0, []
        if preview.valid_rows:  # sauvegarde imposée : si elle échoue, rien n'est importé
            self._backups.before_import(Reason.INTERVENTION_CSV)
        for row in preview.valid_rows:
            i = row.data
            try:
                self._interventions.create(InterventionInput(
                    equipment_id=i.equipment_id, performed_on=i.performed_on, type=i.type,
                    description=i.description, result=i.result, technician=i.technician or "",
                    comments=i.comments or ""))
            except DomainError as exc:
                errors.append(f"Ligne {row.line} : {exc}")
                continue
            row.imported = True
            created += 1
        log.info("Import CSV d'interventions %s : %d créée(s), %d erreur(s)", preview.path, created, len(errors))
        return created, errors

    def _validate_row(self, row: ImportRow, by_name: dict[str, list[Equipment]], site_ids: dict[str, int]) -> None:
        v = row.values
        equipment_id = self._resolve_equipment(row, by_name, site_ids)
        performed_on = parse_date(v.get("date", ""))
        if performed_on is None:
            row.errors.append(f"date « {v.get('date', '')} » invalide (AAAA-MM-JJ ou JJ/MM/AAAA)")
        intervention_type = _TYPES.get(key(v.get("type", "")))
        if intervention_type is None:
            row.errors.append(f"type « {v.get('type', '')} » inconnu")
        result = _RESULTS.get(key(v.get("resultat", ""))) if v.get("resultat") else InterventionResult.SUCCESS
        if result is None:
            row.errors.append(f"résultat « {v['resultat']} » inconnu")
        if row.errors:
            return

        try:
            intervention = self._interventions.validate(InterventionInput(
                equipment_id=equipment_id, performed_on=performed_on, type=intervention_type,
                description=v.get("description", ""), result=result,
                technician=v.get("technicien", ""), comments=v.get("commentaires", "")))
        except ValidationError as exc:
            row.errors.extend(f"{FIELD_LABELS.get(k, k)} : {message}" for k, message in exc.errors.items())
            return
        if self._interventions.exists(intervention):
            row.errors.append("intervention déjà enregistrée (même équipement, date, type et description)")
            return
        row.data = intervention

    @staticmethod
    def _resolve_equipment(row: ImportRow, by_name: dict[str, list[Equipment]],
                           site_ids: dict[str, int]) -> int | None:
        """Trouve l'équipement désigné par la ligne ; signale une référence absente ou ambiguë."""
        v = row.values
        name = v.get("equipement", "").strip()
        if not name:
            row.errors.append("équipement non renseigné")
            return None
        candidates = by_name.get(name.casefold(), [])
        if v.get("site"):
            site_id = site_ids.get(v["site"].upper())
            if site_id is None:
                row.errors.append(f"site « {v['site']} » inconnu (indiquez le code du site, ex. ALB)")
                return None
            candidates = [e for e in candidates if e.site_id == site_id]
        if v.get("numero_serie"):
            candidates = [e for e in candidates if (e.serial_number or "").casefold() == v["numero_serie"].casefold()]

        if not candidates:
            row.errors.append(f"équipement « {name} » introuvable dans l'inventaire"
                              + (" avec ce site / numéro de série" if v.get("site") or v.get("numero_serie") else ""))
            return None
        if len(candidates) > 1:
            row.errors.append(f"{len(candidates)} équipements s'appellent « {name} » : "
                              "précisez le site ou le numéro de série")
            return None
        return candidates[0].id
