"""Crée une base de démonstration dans le dossier des données courant (méthode historique).

Le plus simple est désormais : uv run network-manager --demo  (ou Paramètres → Lancer la démonstration).
Ce script reste utile pour préparer une base de démo dans un dossier précis :

    $env:NETWORK_MANAGER_DATA_DIR = "$PWD\\demo"
    uv run python tools/demo_data.py
"""

import sys

from network_manager import paths
from network_manager.db import open_database
from network_manager.demo import seed
from network_manager.services import Services

__all__ = ["seed"]


def main() -> None:
    connection = open_database(paths.database_path())
    services = Services.create(connection)
    if services.sites.list() or services.equipment.list():
        sys.exit(f"La base {paths.database_path()} contient déjà des données : utilisez un dossier vide "
                 f"(variable {paths.DATA_DIR_ENV}).")
    seed(services)
    connection.close()
    print(f"Base de démonstration créée : {paths.database_path()}")


if __name__ == "__main__":
    main()
