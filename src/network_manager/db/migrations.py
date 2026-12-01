"""Système de migrations du schéma SQLite.

Principe (le même que Flyway ou Alembic, en version minimale) :
- chaque évolution du schéma est un fichier SQL numéroté : db/sql/001_xxx.sql, 002_yyy.sql…
- la base mémorise la dernière version appliquée dans l'en-tête du fichier SQLite,
  grâce à « PRAGMA user_version » (un entier réservé à l'application) ;
- au démarrage, on applique dans l'ordre les fichiers dont le numéro est supérieur.

Règle d'or : un fichier de migration déjà publié ne se modifie jamais. Pour changer
le schéma, on ajoute un nouveau fichier.
"""

import logging
import re
import sqlite3
from dataclasses import dataclass
from importlib.resources import files

log = logging.getLogger(__name__)

_FILENAME_PATTERN = re.compile(r"^(\d{3})_([a-z0-9_]+)\.sql$")


class MigrationError(RuntimeError):
    """Le schéma de la base ne peut pas être mis à jour."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str


def load_migrations() -> list[Migration]:
    """Lit les fichiers SQL fournis avec l'application, triés par numéro."""
    migrations = []
    for resource in files("network_manager.db").joinpath("sql").iterdir():
        match = _FILENAME_PATTERN.match(resource.name)
        if match:
            migrations.append(
                Migration(int(match.group(1)), match.group(2), resource.read_text(encoding="utf-8"))
            )
    migrations.sort(key=lambda m: m.version)

    # Les numéros doivent se suivre sans trou ni doublon : 1, 2, 3…
    expected = list(range(1, len(migrations) + 1))
    if [m.version for m in migrations] != expected:
        raise MigrationError(f"Numérotation des migrations invalide : {[m.version for m in migrations]}")
    return migrations


def current_version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def migrate(conn: sqlite3.Connection, migrations: list[Migration] | None = None) -> int:
    """Applique les migrations manquantes et renvoie la version finale du schéma.

    Chaque migration s'exécute dans une transaction : si une instruction échoue,
    tout ce que la migration avait commencé est annulé (ROLLBACK) et la base
    reste dans sa version précédente, intacte.
    """
    if migrations is None:
        migrations = load_migrations()
    latest = migrations[-1].version if migrations else 0
    version = current_version(conn)

    if version > latest:
        raise MigrationError(
            f"La base est en version {version}, plus récente que cette application (v{latest}). "
            "Mettez Network Manager à jour."
        )

    for migration in migrations:
        if migration.version <= version:
            continue
        log.info("Migration %03d_%s…", migration.version, migration.name)
        try:
            conn.executescript(
                f"BEGIN;\n{migration.sql}\nPRAGMA user_version = {migration.version};\nCOMMIT;"
            )
        except sqlite3.Error as exc:
            if conn.in_transaction:
                conn.rollback()
            raise MigrationError(
                f"Échec de la migration {migration.version:03d}_{migration.name} : {exc}"
            ) from exc
        version = migration.version

    return version
