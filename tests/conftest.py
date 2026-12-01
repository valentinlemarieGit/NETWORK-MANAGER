"""Configuration commune des tests."""

import os
import sqlite3

import pytest

# Qt dessine les fenêtres « hors écran » : les tests d'interface tournent sans afficher de fenêtre.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from network_manager.db import open_database  # noqa: E402


@pytest.fixture
def db(tmp_path) -> sqlite3.Connection:
    """Base SQLite neuve et migrée, dans un dossier temporaire supprimé après le test."""
    conn = open_database(tmp_path / "test.db")
    yield conn
    conn.close()
