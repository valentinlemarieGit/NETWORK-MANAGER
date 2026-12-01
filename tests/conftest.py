"""Configuration commune des tests."""

import os
import sqlite3

import pytest

# Qt dessine les fenêtres « hors écran » : les tests d'interface tournent sans afficher de fenêtre.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from network_manager.db import open_database  # noqa: E402
from network_manager.services import Services  # noqa: E402
from network_manager.services.site_service import SiteInput  # noqa: E402


@pytest.fixture
def db(tmp_path) -> sqlite3.Connection:
    """Base SQLite neuve et migrée, dans un dossier temporaire supprimé après le test."""
    conn = open_database(tmp_path / "test.db")
    yield conn
    conn.close()


@pytest.fixture
def services(db) -> Services:
    return Services.create(db)


@pytest.fixture
def albi(services):
    return services.sites.create(SiteInput(code="ALB", name="Site Albi"))


@pytest.fixture
def toulouse(services):
    return services.sites.create(SiteInput(code="TLS", name="Site Toulouse"))
