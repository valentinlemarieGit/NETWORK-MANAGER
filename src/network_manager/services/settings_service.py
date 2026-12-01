"""Informations et opérations sur la base de données (page Paramètres)."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from network_manager.db.migrations import current_version
from network_manager.domain.errors import ConflictError

log = logging.getLogger(__name__)


@dataclass
class DatabaseInfo:
    path: Path
    size_bytes: int
    schema_version: int
    sqlite_version: str


class SettingsService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def database_path(self) -> Path:
        """Chemin du fichier, demandé à SQLite lui-même (PRAGMA database_list)."""
        row = self._conn.execute("PRAGMA database_list").fetchone()
        return Path(row["file"])

    def info(self) -> DatabaseInfo:
        path = self.database_path()
        return DatabaseInfo(
            path=path,
            size_bytes=path.stat().st_size if path.exists() else 0,
            schema_version=current_version(self._conn),
            sqlite_version=sqlite3.sqlite_version,
        )

    def backup(self, target: str | Path) -> Path:
        """Copie de sauvegarde cohérente, même pendant l'utilisation de l'application.

        On n'utilise pas une simple copie de fichier : si une écriture avait lieu pendant la
        copie, le fichier obtenu pourrait être incohérent. L'API de sauvegarde de SQLite
        (Connection.backup) copie la base page par page de façon transactionnelle.
        """
        target = Path(target)
        if target.resolve() == self.database_path().resolve():
            raise ConflictError("Choisissez un autre fichier que la base en cours d'utilisation.")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.unlink()
        destination = sqlite3.connect(target)
        try:
            self._conn.backup(destination)
        finally:
            destination.close()
        log.info("Sauvegarde de la base vers %s", target)
        return target
