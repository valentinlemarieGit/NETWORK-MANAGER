"""Lecture et écriture des fichiers CSV, communes aux imports d'équipements et d'interventions.

Format retenu pour une ouverture directe dans Excel (version française) :
- séparateur « ; » (la virgule sert de séparateur décimal en français) ;
- encodage UTF-8 avec BOM (« utf-8-sig ») : sans ce marqueur, Excel affiche « Ã© » au lieu de « é ».
À la lecture, « ; » et « , » sont tous deux acceptés, et les en-têtes sont comparés sans
accents ni majuscules (« Numéro de série » = « numero_de_serie »).
"""

from __future__ import annotations

import csv
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from network_manager.domain.errors import DomainError

DELIMITER = ";"
ENCODING = "utf-8-sig"
MAX_ROWS = 5000


class CsvFormatError(DomainError):
    """Le fichier ne peut pas être lu comme le CSV attendu."""


def key(text: str) -> str:
    """« Numéro de série » -> « numero_de_serie » : comparaison sans accents ni majuscules."""
    stripped = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return "_".join(stripped.lower().replace("-", " ").split())


@dataclass
class ImportRow:
    """Une ligne du fichier, avec la saisie validée (data) ou ses erreurs."""

    line: int
    values: dict[str, str]
    data: Any = None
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


def write_rows(path: str | Path, columns: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding=ENCODING) as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter=DELIMITER)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column) or "" for column in columns})


def read_rows(path: str | Path, columns: list[str], required: list[str],
              aliases: dict[str, str] | None = None) -> tuple[list[ImportRow], list[str]]:
    """Lit le fichier et renvoie (lignes non vides, colonnes ignorées).

    Chaque ligne est un dictionnaire « colonne normalisée -> valeur », numérotée comme dans
    un tableur (l'en-tête est la ligne 1).
    """
    aliases = aliases or {}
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
    header = [aliases.get(key(h), key(h)) for h in next(reader)]
    missing = [c for c in required if c not in header]
    if missing:
        raise CsvFormatError(f"Colonne(s) obligatoire(s) absente(s) : {', '.join(missing)}. "
                             "Utilisez le modèle CSV proposé par l'application.")
    ignored = [h for h in header if h and h not in columns]

    rows: list[ImportRow] = []
    for line_number, cells in enumerate(reader, start=2):
        if not any(cell.strip() for cell in cells):
            continue  # ligne vide
        if len(rows) >= MAX_ROWS:
            raise CsvFormatError(f"Fichier trop volumineux : {MAX_ROWS} lignes au maximum par import.")
        values = {column: (cells[i].strip() if i < len(cells) else "") for i, column in enumerate(header)}
        rows.append(ImportRow(line=line_number, values=values))
    return rows, ignored
