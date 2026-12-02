"""Point d'entrée de l'application : journaux, base de données, puis fenêtre principale."""

import logging
import sys
from importlib.resources import files
from logging.handlers import RotatingFileHandler

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from network_manager import APP_NAME, __version__, demo, paths
from network_manager.db import open_database
from network_manager.services import Services
from network_manager.ui import theme
from network_manager.ui.main_window import MainWindow

log = logging.getLogger(__name__)


def _configure_logging() -> None:
    """Journaux dans la console et dans un fichier (1 Mo max, 3 fichiers conservés)."""
    paths.logs_dir().mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        paths.logs_dir() / "network-manager.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s : %(message)s",
        handlers=[logging.StreamHandler(), file_handler],
    )


def main() -> None:
    _configure_logging()
    log.info("Démarrage de %s v%s", APP_NAME, __version__)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(files("network_manager").joinpath("resources", "app.png"))))

    demo_mode = demo.ARGUMENT in sys.argv
    database_path = demo.database_path() if demo_mode else paths.database_path()
    try:
        # En démonstration, base fictive recréée à chaque lancement ; sinon, la vraie base.
        connection = demo.open_demo_database(database_path) if demo_mode else open_database(database_path)
    except Exception as exc:  # Erreur fatale : on prévient l'utilisateur au lieu de planter en silence.
        log.exception("Impossible d'ouvrir la base de données")
        theme.apply(app)
        QMessageBox.critical(None, APP_NAME, f"Impossible d'ouvrir la base de données :\n{database_path}\n\n{exc}")
        sys.exit(1)

    # Le thème choisi est enregistré dans la base : on l'applique AVANT de créer les fenêtres.
    services = Services.create(connection)
    theme.set_mode(services.settings.get(theme.SETTING_KEY, "light"))
    theme.apply(app)

    window = MainWindow(database_path, services)
    window.show()
    exit_code = app.exec()  # Boucle d'événements Qt : tourne jusqu'à la fermeture de la fenêtre.

    connection.close()
    log.info("Arrêt de l'application")
    sys.exit(exit_code)
