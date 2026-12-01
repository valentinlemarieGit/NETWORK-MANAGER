"""Tests du système de migrations et des contraintes du schéma."""

import sqlite3

import pytest

from network_manager.db import MigrationError, connect, migrate
from network_manager.db.migrations import Migration, current_version, load_migrations


def test_new_database_is_migrated_to_latest_version(db):
    assert current_version(db) == load_migrations()[-1].version
    tables = {row["name"] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "site" in tables


def test_migrate_twice_changes_nothing(db):
    version = current_version(db)
    assert migrate(db) == version


def test_foreign_keys_are_enabled(db):
    assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_migration_files_are_numbered_without_gaps():
    versions = [m.version for m in load_migrations()]
    assert versions == list(range(1, len(versions) + 1))


def test_failed_migration_is_rolled_back(tmp_path):
    conn = connect(tmp_path / "rollback.db")
    migrations = [
        Migration(1, "ok", "CREATE TABLE a (id INTEGER PRIMARY KEY);"),
        Migration(2, "broken", "CREATE TABLE b (id INTEGER PRIMARY KEY); INSERT INTO table_inexistante VALUES (1);"),
    ]

    with pytest.raises(MigrationError, match="002_broken"):
        migrate(conn, migrations)

    # La migration 1 est conservée, la 2 est entièrement annulée (la table b n'existe pas).
    assert current_version(conn) == 1
    tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "a" in tables and "b" not in tables
    conn.close()


def test_database_newer_than_application_is_rejected(tmp_path):
    conn = connect(tmp_path / "future.db")
    conn.execute("PRAGMA user_version = 999")
    with pytest.raises(MigrationError, match="plus récente"):
        migrate(conn)
    conn.close()


# ---------------------------------------------------------------- contraintes de la table site

def test_site_insert_with_defaults(db):
    db.execute("INSERT INTO site (code, name) VALUES ('ALB', 'Site Albi')")
    row = db.execute("SELECT * FROM site WHERE code = 'ALB'").fetchone()
    assert row["name"] == "Site Albi"
    assert row["created_at"].endswith("Z")


@pytest.mark.parametrize("code", ["alb", "AL B", "", "ÉTÉ", "A" * 21])
def test_site_code_format_is_enforced(db, code):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO site (code, name) VALUES (?, 'Site')", (code,))


def test_site_name_is_unique_ignoring_case(db):
    db.execute("INSERT INTO site (code, name) VALUES ('ALB', 'Site Albi')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO site (code, name) VALUES ('ALB2', 'SITE ALBI')")


def test_site_strict_table_rejects_wrong_type(db):
    # STRICT accepte les conversions sans perte (123 -> '123' dans une colonne TEXT),
    # mais refuse une valeur impossible à convertir, comme du texte dans une colonne INTEGER.
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO site (id, code, name) VALUES ('abc', 'X', 'Site X')")
