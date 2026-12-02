"""Informations et opérations sur la base de données (page Paramètres)."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from network_manager.db.migrations import current_version
from network_manager.domain.errors import ConflictError, ValidationError
from network_manager.repositories.setting_repository import SettingRepository

log = logging.getLogger(__name__)


@dataclass
class DatabaseInfo:
    path: Path
    size_bytes: int
    schema_version: int
    sqlite_version: str


SCHEDULE_INTERVALS = (0, 15, 30, 60, 240)
"""Intervalles proposés pour le scan automatique, en minutes (0 = désactivé)."""


@dataclass(frozen=True)
class ScanSchedule:
    """Scan automatique : toutes les « interval_minutes » minutes, sur cette plage et ce site."""

    interval_minutes: int = 0
    cidr: str | None = None
    site_id: int | None = None

    @property
    def enabled(self) -> bool:
        return self.interval_minutes > 0 and bool(self.cidr)


class SettingsService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._settings = SettingRepository(conn)

    # ------------------------------------------------------------------ paramètres

    def get(self, key: str, default: str | None = None) -> str | None:
        value = self._settings.get(key)
        return default if value is None else value

    def set(self, key: str, value: str | None) -> None:
        with self._conn:
            if value is None:
                self._settings.delete(key)
            else:
                self._settings.set(key, value)

    def schedule(self) -> ScanSchedule:
        try:
            interval = int(self.get("scan.schedule.interval", "0"))
        except ValueError:
            interval = 0
        site = self.get("scan.schedule.site_id")
        return ScanSchedule(
            interval_minutes=interval if interval in SCHEDULE_INTERVALS else 0,
            cidr=self.get("scan.schedule.cidr"),
            site_id=int(site) if site and site.isdigit() else None,
        )

    def save_schedule(self, schedule: ScanSchedule) -> None:
        if schedule.interval_minutes not in SCHEDULE_INTERVALS:
            raise ValidationError({"interval": "Intervalle non proposé"})
        with self._conn:
            self._settings.set("scan.schedule.interval", str(schedule.interval_minutes))
            for key, value in (("scan.schedule.cidr", schedule.cidr), ("scan.schedule.site_id", schedule.site_id)):
                if value is None:
                    self._settings.delete(key)
                else:
                    self._settings.set(key, str(value))
        log.info("Scan automatique : %s", f"toutes les {schedule.interval_minutes} min sur {schedule.cidr}"
                 if schedule.enabled else "désactivé")

    # ------------------------------------------------------------------ base de données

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
