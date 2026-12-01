"""Import et export de l'inventaire au format CSV.

Format retenu pour une ouverture directe dans Excel (version française) :
- séparateur « ; » (la virgule sert de séparateur décimal en français) ;
- encodage UTF-8 avec BOM (« utf-8-sig ») : sans ce marqueur, Excel affiche « Ã© » au lieu de « é ».
À la lecture, « ; » et « , » sont tous deux acceptés.

Une ligne = un équipement et son interface principale. Les colonnes « type » et « statut »
acceptent le code (SERVER) ou le libellé (Serveur) ; « site » attend le code du site (ALB).

L'import se fait en deux temps : APERÇU (chaque ligne est validée avec les mêmes règles que
le formulaire, rien n'est écrit), puis IMPORT des seules lignes valides, chacune dans sa
propre transaction.
"""

from __future__ import annotations

import csv
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from network_manager.domain.errors import DomainError, ValidationError
from network_manager.domain.models import ChangeSource, EquipmentStatus, EquipmentType
from network_manager.repositories.equipment_repository import EquipmentRepository
from network_manager.repositories.site_repository import SiteRepository
from network_manager.services.equipment_service import EquipmentInput, EquipmentService, InterfaceInput

log = logging.getLogger(__name__)

COLUMNS = ["nom", "type", "statut", "constructeur", "modele", "numero_serie", "site", "emplacement",
           "interface", "adresse_ip", "adresse_mac", "description", "commentaires"]
REQUIRED_COLUMNS = ["nom", "type"]
DELIMITER = ";"
ENCODING = "utf-8-sig"
MAX_ROWS = 5000

# Libellés lisibles des champs, pour les messages d'erreur de l'aperçu.
FIELD_LABELS = {
    "name": "nom", "type": "type", "status": "statut", "serial_number": "numéro de série", "site_id": "site",
    "interface.ip_address": "adresse IP", "interface.mac_address": "adresse MAC",
    "interface.name": "interface", "interface.network_id": "réseau", "interface.vlan_id": "VLAN",
}


def _key(text: str) -> str:
    """« Numéro de série » -> « numero_de_serie » : comparaison sans accents ni majuscules."""
    stripped = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return "_".join(stripped.lower().replace("-", " ").split())


# Pour chaque énumération : code et libellé normalisés -> membre.
_TYPES = {**{_key(t.value): t for t in EquipmentType}, **{_key(t.label): t for t in EquipmentType}}
_STATUSES = {**{_key(s.value): s for s in EquipmentStatus}, **{_key(s.label): s for s in EquipmentStatus}}
_HEADER_ALIASES = {"modele": "modele", "numero_de_serie": "numero_serie", "n_de_serie": "numero_serie",
                   "ip": "adresse_ip", "mac": "adresse_mac", "nom_interface": "interface"}


@dataclass
class ImportRow:
    line: int
    values: dict[str, str]
    equipment: EquipmentInput | None = None
    interface: InterfaceInput | None = None
    errors: list[str] = field(default_factory=list)
    imported: bool = False

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class ImportPreview:
    path: str
    rows: list[ImportRow]
    ignored_columns: list[str] = field(default_factory=list)

    @property
    def valid_rows(self) -> list[ImportRow]:
        return [row for row in self.rows if row.ok]


class CsvFormatError(DomainError):
    """Le fichier ne peut pas être lu comme un CSV d'inventaire."""


class CsvService:
    def __init__(self, equipment: EquipmentService, equipment_repo: EquipmentRepository,
                 sites: SiteRepository) -> None:
        self._equipment = equipment
        self._equipment_repo = equipment_repo
        self._sites = sites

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
                "description": e.description, "commentaires": e.comments,
            })
        self._write(path, rows)
        log.info("Export CSV : %d équipement(s) -> %s", len(rows), path)
        return len(rows)

    def write_template(self, path: str | Path) -> None:
        """Modèle à remplir : en-têtes et deux lignes d'exemple."""
        self._write(path, [
            {"nom": "SRV-FICHIERS", "type": "Serveur", "statut": "Actif", "constructeur": "Dell",
             "modele": "PowerEdge R650", "numero_serie": "ABC123", "site": "ALB", "emplacement": "Baie 2",
             "interface": "eth0", "adresse_ip": "10.0.0.12", "adresse_mac": "B0:7B:25:00:00:12",
             "description": "Serveur de fichiers", "commentaires": ""},
            {"nom": "PRN-ACCUEIL", "type": "Imprimante", "statut": "À identifier", "site": "ALB",
             "adresse_ip": "192.168.1.25"},
        ])

    @staticmethod
    def _write(path: str | Path, rows: list[dict]) -> None:
        with open(path, "w", newline="", encoding=ENCODING) as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, delimiter=DELIMITER)
            writer.writeheader()
            for row in rows:
                writer.writerow({column: row.get(column) or "" for column in COLUMNS})

    # ------------------------------------------------------------------ import

    def preview(self, path: str | Path) -> ImportPreview:
        """Lit et valide le fichier, SANS rien enregistrer."""
        try:
            with open(path, newline="", encoding=ENCODING) as handle:
                content = handle.read()
        except UnicodeDecodeError as exc:
            raise CsvFormatError("Le fichier n'est pas encodé en UTF-8 (enregistrez-le en « CSV UTF-8 »).") from exc
        except OSError as exc:
            raise CsvFormatError(f"Impossible de lire le fichier : {exc}") from exc

        lines = content.splitlines()
        if not lines:
            raise CsvFormatError("Le fichier est vide.")
        delimiter = ";" if lines[0].count(";") >= lines[0].count(",") else ","
        reader = csv.reader(lines, delimiter=delimiter)
        header = [_HEADER_ALIASES.get(_key(h), _key(h)) for h in next(reader)]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise CsvFormatError(f"Colonne(s) obligatoire(s) absente(s) : {', '.join(missing)}. "
                                 "Utilisez le modèle CSV proposé par l'application.")
        ignored = [h for h in header if h and h not in COLUMNS]

        rows: list[ImportRow] = []
        seen: dict[tuple[str, str], int] = {}  # (colonne, valeur) -> première ligne qui l'utilise
        for line_number, cells in enumerate(reader, start=2):
            if not any(cell.strip() for cell in cells):
                continue  # ligne vide
            if len(rows) >= MAX_ROWS:
                raise CsvFormatError(f"Fichier trop volumineux : {MAX_ROWS} lignes au maximum par import.")
            values = {column: (cells[i].strip() if i < len(cells) else "") for i, column in enumerate(header)}
            row = ImportRow(line=line_number, values=values)
            self._validate_row(row)
            self._check_duplicates_in_file(row, seen)
            rows.append(row)
        return ImportPreview(str(path), rows, ignored)

    def apply(self, preview: ImportPreview) -> tuple[int, list[str]]:
        """Importe les lignes valides ; renvoie (nombre créé, erreurs survenues pendant l'import)."""
        created, errors = 0, []
        for row in preview.valid_rows:
            try:
                self._equipment.create(row.equipment, row.interface, source=ChangeSource.IMPORT)
            except DomainError as exc:  # ex. doublon créé entre l'aperçu et l'import
                errors.append(f"Ligne {row.line} : {exc}")
                continue
            row.imported = True
            created += 1
        log.info("Import CSV %s : %d créé(s), %d erreur(s)", preview.path, created, len(errors))
        return created, errors

    def _validate_row(self, row: ImportRow) -> None:
        v = row.values
        equipment_type = _TYPES.get(_key(v.get("type", "")))
        if equipment_type is None:
            row.errors.append(f"type « {v.get('type', '')} » inconnu")
        status = _STATUSES.get(_key(v.get("statut", ""))) if v.get("statut") else EquipmentStatus.TO_IDENTIFY
        if status is None:
            row.errors.append(f"statut « {v['statut']} » inconnu")
        site_id = None
        if v.get("site"):
            site = next((s for s in self._sites.list_all() if s.code == v["site"].upper()), None)
            if site is None:
                row.errors.append(f"site « {v['site']} » inconnu (indiquez le code du site, ex. ALB)")
            else:
                site_id = site.id
        if row.errors:
            return

        row.equipment = EquipmentInput(
            name=v.get("nom", ""), type=equipment_type, status=status, manufacturer=v.get("constructeur", ""),
            model=v.get("modele", ""), serial_number=v.get("numero_serie", ""), site_id=site_id,
            location=v.get("emplacement", ""), description=v.get("description", ""),
            comments=v.get("commentaires", ""),
        )
        row.interface = InterfaceInput(name=v.get("interface", "") or "Principale",
                                       ip_address=v.get("adresse_ip", ""), mac_address=v.get("adresse_mac", ""))
        try:
            self._equipment.validate_new(row.equipment, row.interface)
        except ValidationError as exc:
            row.errors.extend(f"{FIELD_LABELS.get(k, k)} : {message}" for k, message in exc.errors.items())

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
