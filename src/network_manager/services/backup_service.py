"""Sauvegardes de la base : copie imposée avant chaque import, et restauration.

Principes :
- PAS D'IMPORT SANS SAUVEGARDE : before_import() est appelé avant toute écriture. Si la copie
  échoue (disque plein, dossier protégé…), l'erreur remonte et l'import n'a pas lieu.
- Une sauvegarde n'est déclarée réussie qu'après relecture et contrôle du fichier produit.
- Une restauration se prépare entièrement sur une copie temporaire (contrôle, mise à jour du
  schéma). La base en cours n'est remplacée qu'à la fin, après avoir été elle-même sauvegardée.
"""

from __future__ import annotations

import logging
import os
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from urllib.parse import quote

from network_manager.db.connection import connect
from network_manager.db.migrations import MigrationError, current_version, load_migrations, migrate
from network_manager.domain.errors import DomainError
from network_manager.repositories.setting_repository import SettingRepository
from network_manager.services.settings_service import DEMO_KEY

log = logging.getLogger(__name__)

FOLDER = "sauvegardes"
KEEP_IMPORT_BACKUPS = 20
"""Seules les copies créées avant un import sont limitées en nombre (les plus anciennes sont
supprimées). Les copies manuelles et « avant restauration » ne sont jamais supprimées."""

_REQUIRED_TABLES = {"site", "network", "vlan", "equipment", "network_interface"}


class BackupError(DomainError):
    """Sauvegarde ou restauration impossible."""


class Reason(StrEnum):
    """Motif d'une sauvegarde, écrit dans le nom du fichier."""

    EQUIPMENT_CSV = "avant-import-equipements"
    INTERVENTION_CSV = "avant-import-interventions"
    DISCOVERY = "avant-import-decouverte"
    RESTORE = "avant-restauration"
    MANUAL = "manuelle"

    @property
    def label(self) -> str:
        return {
            Reason.EQUIPMENT_CSV: "Avant import CSV d'équipements",
            Reason.INTERVENTION_CSV: "Avant import CSV d'interventions",
            Reason.DISCOVERY: "Avant import depuis la découverte",
            Reason.RESTORE: "Avant une restauration",
            Reason.MANUAL: "Manuelle",
        }[self]


_IMPORT_REASONS = (Reason.EQUIPMENT_CSV, Reason.INTERVENTION_CSV, Reason.DISCOVERY)
# « 20261207-143005-avant-import-equipements.db », avec « -2 » en plus si deux copies dans la même seconde.
_NAME = re.compile(rf"^(\d{{8}}-\d{{6}})-({'|'.join(Reason)})(?:-\d+)?\.db$")


@dataclass(frozen=True)
class Backup:
    """Une sauvegarde lisible, avec de quoi la reconnaître avant de la restaurer."""

    path: Path
    created_at: datetime
    reason: Reason
    size_bytes: int
    schema_version: int
    sites: int
    equipment: int
    interventions: int
    demo: bool = False

    @property
    def content(self) -> str:
        return f"{self.sites} site(s), {self.equipment} équipement(s), {self.interventions} intervention(s)"


def _open_read_only(path: Path) -> sqlite3.Connection:
    """mode=ro : le fichier choisi n'est jamais modifié (ni créé s'il n'existe pas)."""
    name = path.resolve().as_posix()
    uri = "file://" + quote(name if name.startswith("/") else "/" + name, safe="/:") + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def copy_database(source: sqlite3.Connection, target: Path) -> None:
    """Copie cohérente vers target, contrôlée avant de prendre son nom définitif.

    On écrit d'abord un fichier « .tmp » : en cas d'échec, un éventuel ancien fichier target
    reste intact et aucune sauvegarde incomplète n'apparaît dans la liste.
    """
    temporary = target.with_name(target.name + ".tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary.unlink(missing_ok=True)
        with closing(sqlite3.connect(temporary)) as destination:
            source.backup(destination)
            _check_integrity(destination)
        os.replace(temporary, target)
    except (OSError, sqlite3.Error) as exc:
        raise BackupError(f"Impossible d'écrire la sauvegarde {target} : {exc}") from exc
    finally:
        _remove(temporary)


def _check_integrity(conn: sqlite3.Connection) -> None:
    result = conn.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        raise BackupError(f"Le fichier est endommagé : {result}")


def _remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("Suppression impossible de %s : %s", path, exc)


class BackupService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def database_path(self) -> Path:
        return Path(self._conn.execute("PRAGMA database_list").fetchone()["file"])

    def folder(self) -> Path:
        """À côté de la base : les sauvegardes suivent le dossier des données."""
        return self.database_path().parent / FOLDER

    # ------------------------------------------------------------------ création

    def create(self, reason: Reason) -> Path:
        base = f"{datetime.now():%Y%m%d-%H%M%S}-{reason}"
        target, number = self.folder() / f"{base}.db", 1
        while target.exists():
            number += 1
            target = self.folder() / f"{base}-{number}.db"
        copy_database(self._conn, target)
        log.info("Sauvegarde créée : %s", target)
        return target

    def before_import(self, reason: Reason) -> Path:
        """À appeler avant tout import. Lève BackupError si la copie échoue : l'import doit s'arrêter."""
        try:
            target = self.create(reason)
        except BackupError as exc:
            raise BackupError(f"Import annulé, aucune donnée modifiée. {exc}") from exc
        self._prune()
        return target

    def _prune(self) -> None:
        automatic = sorted((p for p in self.folder().glob("*.db")
                            if (m := _NAME.match(p.name)) and Reason(m[2]) in _IMPORT_REASONS),
                           key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
        for old in automatic[KEEP_IMPORT_BACKUPS:]:
            _remove(old)

    # ------------------------------------------------------------------ lecture

    def list(self) -> list[Backup]:
        """Sauvegardes du dossier, la plus récente d'abord. Les fichiers illisibles sont ignorés."""
        backups = []
        for path in self.folder().glob("*.db"):
            try:
                backups.append(self.inspect(path))
            except BackupError as exc:
                log.warning("Sauvegarde ignorée %s : %s", path, exc)
        return sorted(backups, key=lambda b: (b.created_at, b.path.name), reverse=True)

    def inspect(self, path: str | Path) -> Backup:
        """Vérifie que le fichier est bien une base Network Manager et résume son contenu."""
        path = Path(path)
        try:
            with closing(_open_read_only(path)) as conn:
                return self._describe(conn, path)
        except (OSError, sqlite3.Error) as exc:
            raise BackupError(f"« {path.name} » n'est pas une sauvegarde lisible : {exc}") from exc

    def current(self) -> Backup:
        """Résumé de la base en cours (affiché dans la confirmation de restauration)."""
        return self._describe(self._conn, self.database_path())

    @staticmethod
    def _describe(conn: sqlite3.Connection, path: Path) -> Backup:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        version, latest = current_version(conn), load_migrations()[-1].version
        if version < 1 or not _REQUIRED_TABLES <= tables:
            raise BackupError(f"« {path.name} » n'est pas une base Network Manager.")
        if version > latest:
            raise BackupError(f"« {path.name} » vient d'une version plus récente de l'application "
                              f"(schéma {version}, celle-ci gère le schéma {latest}). Mettez Network Manager à jour.")

        def count(table: str) -> int:
            return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] if table in tables else 0

        stat, match = path.stat(), _NAME.match(path.name)
        return Backup(
            path=path,
            created_at=datetime.strptime(match[1], "%Y%m%d-%H%M%S") if match
            else datetime.fromtimestamp(stat.st_mtime),
            reason=Reason(match[2]) if match else Reason.MANUAL,
            size_bytes=stat.st_size, schema_version=version,
            sites=count("site"), equipment=count("equipment"), interventions=count("intervention"),
            demo="app_setting" in tables and SettingRepository(conn).get(DEMO_KEY) == "1",
        )

    # ------------------------------------------------------------------ restauration

    def restore(self, path: str | Path) -> Path:
        """Remplace toutes les données par celles de la sauvegarde.

        Renvoie la copie de la base précédente, pour pouvoir annuler la restauration.
        """
        path = Path(path)
        if path.resolve() == self.database_path().resolve():
            raise BackupError("Ce fichier est la base en cours d'utilisation.")
        backup = self.inspect(path)
        if backup.demo != self.current().demo:
            raise BackupError(
                "Cette sauvegarde vient de la démonstration : elle ne peut pas remplacer vos données." if backup.demo
                else "Une vraie sauvegarde ne peut pas être chargée dans la démonstration, "
                     "qui est effacée à chaque lancement.")

        prepared = self.folder() / "restauration.tmp"
        try:
            # 1. Copie de travail : la sauvegarde d'origine n'est jamais modifiée.
            with closing(_open_read_only(path)) as source:
                copy_database(source, prepared)
            with closing(connect(prepared)) as candidate:
                migrate(candidate)
                if candidate.execute("PRAGMA foreign_key_check").fetchone():
                    raise BackupError(f"« {path.name} » contient des données incohérentes.")
                # 2. La base actuelle est mise à l'abri AVANT d'être remplacée.
                previous = self.create(Reason.RESTORE)
                # 3. Remplacement en une transaction SQLite, dans la connexion déjà ouverte.
                candidate.backup(self._conn)
        except (OSError, sqlite3.Error, MigrationError) as exc:
            raise BackupError(f"Restauration impossible : {exc}") from exc
        finally:
            _remove(prepared)
        log.info("Base restaurée depuis %s (base précédente : %s)", path, previous)
        return previous
