"""Emplacements des fichiers de l'application sur le disque de l'utilisateur."""

import os
import sys
from pathlib import Path

DATA_DIR_ENV = "NETWORK_MANAGER_DATA_DIR"
DATABASE_FILENAME = "network-manager.db"


def data_dir() -> Path:
    """Dossier des données utilisateur (base SQLite, journaux).

    - Windows : %APPDATA%\\NetworkManager
    - Linux / macOS : ~/.local/share/network-manager
    La variable d'environnement NETWORK_MANAGER_DATA_DIR permet de le remplacer
    (utile pour les tests ou pour une version « portable » sur clé USB).
    """
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return Path(override)
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "NetworkManager"
    return Path.home() / ".local" / "share" / "network-manager"


def database_path() -> Path:
    return data_dir() / DATABASE_FILENAME


def logs_dir() -> Path:
    return data_dir() / "logs"
