"""Accès à la base SQLite : connexion et migrations du schéma."""

from network_manager.db.connection import connect, open_database
from network_manager.db.migrations import MigrationError, migrate

__all__ = ["connect", "open_database", "migrate", "MigrationError"]
