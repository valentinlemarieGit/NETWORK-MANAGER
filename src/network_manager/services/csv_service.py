"""Import et export de l'INVENTAIRE (équipements) au format CSV.

Une ligne = un équipement et son interface principale. Les colonnes « type » et « statut »
acceptent le code (SERVER) ou le libellé (Serveur) ; « site » attend le code du site (ALB).
Les interventions ont leur propre fichier (voir intervention_csv_service.py).

L'import se fait en deux temps : APERÇU (chaque ligne est validée avec les mêmes règles que
le formulaire, rien n'est écrit), puis IMPORT des seules lignes valides, chacune dans sa
propre transaction.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from network_manager.domain.errors import DomainError, ValidationError
from network_manager.domain.models import ChangeSource, EquipmentStatus, EquipmentType
from network_manager.repositories.equipment_repository import EquipmentRepository
from network_manager.repositories.site_repository import SiteRepository
from network_manager.services.backup_service import BackupService, Reason
from network_manager.services.csv_format import (
    CsvFormatError,
    ImportPreview,
    ImportRow,
    key,
    read_rows,
    write_rows,
)
from network_manager.services.equipment_service import EquipmentInput, EquipmentService, InterfaceInput

__all__ = ["COLUMNS", "CsvFormatError", "CsvService", "EquipmentImport"]

log = logging.getLogger(__name__)

COLUMNS = ["nom", "type", "statut", "constructeur", "modele", "numero_serie", "site", "emplacement",
           "interface", "adresse_ip", "adresse_mac", "adresses_ipv6", "description", "commentaires"]
REQUIRED_COLUMNS = ["nom", "type"]

# Libellés lisibles des champs, pour les messages d'erreur de l'aperçu.
FIELD_LABELS = {
    "name": "nom", "type": "type", "status": "statut", "serial_number": "numéro de série", "site_id": "site",
    "interface.ip_address": "adresse IP", "interface.mac_address": "adresse MAC",
    "interface.ipv6_addresses": "adresses IPv6",
    "interface.name": "interface", "interface.network_id": "réseau", "interface.vlan_id": "VLAN",
}

# Pour chaque énumération : code et libellé normalisés -> membre.
_TYPES = {**{key(t.value): t for t in EquipmentType}, **{key(t.label): t for t in EquipmentType}}
_STATUSES = {**{key(s.value): s for s in EquipmentStatus}, **{key(s.label): s for s in EquipmentStatus}}
_HEADER_ALIASES = {"numero_de_serie": "numero_serie", "n_de_serie": "numero_serie",
                   "ip": "adresse_ip", "mac": "adresse_mac", "nom_interface": "interface",
                   "ipv6": "adresses_ipv6", "adresse_ipv6": "adresses_ipv6"}


@dataclass
class EquipmentImport:
    """Saisie prête à être créée pour une ligne valide."""

    equipment: EquipmentInput
    interface: InterfaceInput


class CsvService:
    def __init__(self, equipment: EquipmentService, equipment_repo: EquipmentRepository,
                 sites: SiteRepository, backups: BackupService) -> None:
        self._equipment = equipment
        self._equipment_repo = equipment_repo
        self._sites = sites
        self._backups = backups

    # ------------------------------------------------------------------ export

    def export(self, path: str | Path) -> int:
        """Écrit tout l'inventaire ; renvoie le nombre d'équipements exportés."""
        site_codes = {site.id: site.code for site in self._sites.list_all()}
        rows = []
        for e in self._equipment_repo.list():
            interface = e.primary_interface
            rows.append({
                "nom": e.name, "type": e.type.label, "statut": e.status.label,
                "constructeur": e.manufacturer, "modele": e.model, "numero_serie": e.serial_number,
                "site": site_codes.get(e.site_id), "emplacement": e.location,
                "interface": interface.name if interface else None,
                "adresse_ip": interface.ip_address if interface else None,
                "adresse_mac": interface.mac_address if interface else None,
                # Plusieurs adresses dans une cellule : séparées par des espaces (le « ; » sépare les colonnes).
                "adresses_ipv6": " ".join(interface.ipv6_addresses) if interface else None,
                "description": e.description, "commentaires": e.comments,
            })
        write_rows(path, COLUMNS, rows)
        log.info("Export CSV des équipements : %d ligne(s) -> %s", len(rows), path)
        return len(rows)

    def write_template(self, path: str | Path) -> None:
        """Modèle à remplir : en-têtes et deux lignes d'exemple."""
        write_rows(path, COLUMNS, [
            {"nom": "SRV-FICHIERS", "type": "Serveur", "statut": "Actif", "constructeur": "Dell",
             "modele": "PowerEdge R650", "numero_serie": "ABC123", "site": "ALB", "emplacement": "Baie 2",
             "interface": "eth0", "adresse_ip": "10.0.0.12", "adresse_mac": "B0:7B:25:00:00:12",
             "adresses_ipv6": "2001:db8:10::12 fe80::b27b:25ff:fe00:12",
             "description": "Serveur de fichiers", "commentaires": ""},
            {"nom": "PRN-ACCUEIL", "type": "Imprimante", "statut": "À identifier", "site": "ALB",
             "adresse_ip": "192.168.1.25"},
        ])

    # ------------------------------------------------------------------ import

    def preview(self, path: str | Path) -> ImportPreview:
        """Lit et valide le fichier, SANS rien enregistrer."""
        rows, ignored = read_rows(path, COLUMNS, REQUIRED_COLUMNS, _HEADER_ALIASES)
        sites = {site.code: site for site in self._sites.list_all()}
        seen: dict[tuple[str, str], int] = {}  # (colonne, valeur) -> première ligne qui l'utilise
        for row in rows:
            self._validate_row(row, sites)
            self._check_duplicates_in_file(row, seen)
        return ImportPreview(str(path), rows, ignored)

    def apply(self, preview: ImportPreview) -> tuple[int, list[str]]:
        """Importe les lignes valides ; renvoie (nombre créé, erreurs survenues pendant l'import)."""
        created, errors = 0, []
        if preview.valid_rows:  # sauvegarde imposée : si elle échoue, rien n'est importé
            self._backups.before_import(Reason.EQUIPMENT_CSV)
        for row in preview.valid_rows:
            try:
                self._equipment.create(row.data.equipment, row.data.interface, source=ChangeSource.IMPORT)
            except DomainError as exc:  # ex. doublon créé entre l'aperçu et l'import
                errors.append(f"Ligne {row.line} : {exc}")
                continue
            row.imported = True
            created += 1
        log.info("Import CSV d'équipements %s : %d créé(s), %d erreur(s)", preview.path, created, len(errors))
        return created, errors

    def _validate_row(self, row: ImportRow, sites: dict) -> None:
        v = row.values
        equipment_type = _TYPES.get(key(v.get("type", "")))
        if equipment_type is None:
            row.errors.append(f"type « {v.get('type', '')} » inconnu")
        status = _STATUSES.get(key(v.get("statut", ""))) if v.get("statut") else EquipmentStatus.TO_IDENTIFY
        if status is None:
            row.errors.append(f"statut « {v['statut']} » inconnu")
        site_id = None
        if v.get("site"):
            site = sites.get(v["site"].upper())
            if site is None:
                row.errors.append(f"site « {v['site']} » inconnu (indiquez le code du site, ex. ALB)")
            else:
                site_id = site.id
        if row.errors:
            return

        equipment = EquipmentInput(
            name=v.get("nom", ""), type=equipment_type, status=status, manufacturer=v.get("constructeur", ""),
            model=v.get("modele", ""), serial_number=v.get("numero_serie", ""), site_id=site_id,
            location=v.get("emplacement", ""), description=v.get("description", ""),
            comments=v.get("commentaires", ""),
        )
        interface = InterfaceInput(name=v.get("interface", "") or "Principale",
                                   ip_address=v.get("adresse_ip", ""), mac_address=v.get("adresse_mac", ""),
                                   ipv6_addresses=v.get("adresses_ipv6", ""))
        try:
            self._equipment.validate_new(equipment, interface)
        except ValidationError as exc:
            row.errors.extend(f"{FIELD_LABELS.get(k, k)} : {message}" for k, message in exc.errors.items())
            return
        row.data = EquipmentImport(equipment, interface)

    @staticmethod
    def _check_duplicates_in_file(row: ImportRow, seen: dict[tuple[str, str], int]) -> None:
        """Doublons À L'INTÉRIEUR du fichier (ceux avec la base sont détectés par la validation)."""
        checks = [
            # Seuls les chiffres hexadécimaux comptent : « aa-bb-… » et « AABB.CC… » sont la même MAC.
            ("adresse MAC", re.sub(r"[^0-9a-f]", "", row.values.get("adresse_mac", "").lower())),
            ("numéro de série", row.values.get("numero_serie", "").upper()),
            ("adresse IP", f"{row.values.get('site', '').upper()}|{row.values.get('adresse_ip', '')}"
             if row.values.get("adresse_ip") else ""),
        ]
        for label, value in checks:
            if not value:
                continue
            first = seen.setdefault((label, value), row.line)
            if first != row.line:
                row.errors.append(f"{label} en double avec la ligne {first}")
