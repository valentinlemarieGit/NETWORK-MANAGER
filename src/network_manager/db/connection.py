"""Ouverture des connexions SQLite avec les réglages indispensables."""

import logging
import sqlite3
from pathlib import Path

from network_manager.db.migrations import migrate

log = logging.getLogger(__name__)


def connect(path: Path | str) -> sqlite3.Connection:
    """Ouvre une connexion SQLite correctement configurée.

    Deux réglages à connaître :
    - row_factory = sqlite3.Row : chaque ligne se lit comme un dictionnaire (row["name"])
      au lieu d'un tuple anonyme (row[1]).
    - PRAGMA foreign_keys = ON : SQLite n'applique PAS les clés étrangères par défaut,
      et ce réglage doit être refait à chaque nouvelle connexion. Sans lui, on pourrait
      rattacher un réseau à un site inexistant sans aucune erreur.
    """
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def open_database(path: Path | str) -> sqlite3.Connection:
    """Ouvre la base et la met à jour vers la dernière version du schéma."""
    conn = connect(path)
    try:
        version = migrate(conn)
    except Exception:
        conn.close()
        raise
    log.info("Base de données ouverte : %s (schéma v%d)", path, version)
    return conn
