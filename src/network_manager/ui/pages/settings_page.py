"""Paramètres : apparence, emplacement et sauvegarde de la base, constructeurs, à propos."""

from __future__ import annotations

import platform
import sys
from datetime import datetime

import PySide6
from PySide6.QtCore import QProcess, Qt, QUrl, Signal, qVersion
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from network_manager import APP_NAME, __version__, demo, paths
from network_manager.discovery import oui
from network_manager.domain.errors import DomainError
from network_manager.services import Services
from network_manager.services.backup_service import Reason
from network_manager.ui import theme
from network_manager.ui.dialogs.restore_dialog import RestoreDialog
from network_manager.ui.formatting import format_size
from network_manager.ui.widgets import combo


def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame(objectName="card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    layout.addWidget(QLabel(title, objectName="sectionTitle"))
    return card, layout


def _value(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setWordWrap(True)
    return label


class SettingsPage(QWidget):
    message = Signal(str)
    restoring = Signal()
    """La base va être remplacée : la fenêtre principale arrête les scans en cours."""
    restored = Signal(str)
    """Restauration terminée (réussie ou non) : toutes les pages sont à recréer."""

    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services

        # ---- apparence
        appearance, appearance_layout = _card("Apparence")
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Thème", objectName="muted"))
        self.theme_choice = QComboBox()
        combo.fill(self.theme_choice, [(label, key) for key, label in theme.MODES.items()],
                   selected=services.settings.get(theme.SETTING_KEY, "light"))
        self.theme_choice.currentIndexChanged.connect(self._on_theme_changed)
        theme_row.addWidget(self.theme_choice)
        self.restart_button = QPushButton("Redémarrer maintenant")
        self.restart_button.clicked.connect(self.restart)
        self.restart_button.hide()
        theme_row.addWidget(self.restart_button)
        theme_row.addStretch()
        appearance_layout.addLayout(theme_row)
        self.theme_note = QLabel("Les couleurs sont appliquées au démarrage de l'application.", objectName="muted")
        appearance_layout.addWidget(self.theme_note)

        # ---- base de données
        database, database_layout = _card("Base de données")
        self.form = QFormLayout()
        self.form.setVerticalSpacing(8)
        self.path_label = _value("")
        self.size_label = _value("")
        self.version_label = _value("")
        self.form.addRow(QLabel("Emplacement", objectName="muted"), self.path_label)
        self.form.addRow(QLabel("Taille", objectName="muted"), self.size_label)
        self.form.addRow(QLabel("Schéma", objectName="muted"), self.version_label)
        database_layout.addLayout(self.form)
        note = QLabel("Toutes les données sont dans ce seul fichier. Pour utiliser un autre dossier (clé USB, "
                      f"dossier partagé…), définissez la variable d'environnement {paths.DATA_DIR_ENV} avant "
                      "de lancer l'application.", objectName="muted")
        note.setWordWrap(True)
        database_layout.addWidget(note)
        buttons = QHBoxLayout()
        backup = QPushButton("Sauvegarder une copie…", objectName="primaryButton")
        open_folder = QPushButton("Ouvrir le dossier des données")
        restore = QPushButton("Restaurer une sauvegarde…")
        backup.clicked.connect(self.backup)
        restore.clicked.connect(self.restore)
        open_folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.data_dir()))))
        buttons.addWidget(backup)
        buttons.addWidget(restore)
        buttons.addWidget(open_folder)
        buttons.addStretch()
        database_layout.addLayout(buttons)

        # ---- constructeurs
        vendors, vendors_layout = _card("Base des constructeurs (OUI)")
        self.oui_label = _value("")
        vendors_layout.addWidget(self.oui_label)

        # ---- démonstration
        demo_card, demo_layout = _card("Démonstration")
        demo_text = QLabel(
            "Ouvre une seconde fenêtre avec une base fictive : trois sites, des VLAN, une douzaine "
            "d'équipements (IPv4 et IPv6), des câbles LLDP, des scans et des interventions. "
            "Votre base n'est ni lue ni modifiée, et la démo repart de zéro à chaque lancement.",
            objectName="muted")
        demo_text.setWordWrap(True)
        demo_layout.addWidget(demo_text)
        self.demo_button = QPushButton("Lancer la démonstration", objectName="primaryButton")
        self.demo_button.clicked.connect(self.launch_demo)
        demo_row = QHBoxLayout()
        demo_row.addWidget(self.demo_button)
        demo_row.addStretch()
        demo_layout.addLayout(demo_row)
        demo_card.setVisible(not demo.is_demo(services))  # inutile quand on est déjà dans la démo

        # ---- à propos
        about, about_layout = _card("À propos")
        about_layout.addWidget(_value(
            f"{APP_NAME} {__version__}\n"
            f"Python {platform.python_version()} · Qt {qVersion()} · PySide6 {PySide6.__version__} · "
            f"{platform.system()} {platform.release()}"))
        credits = QLabel("Icônes : Lucide (licence ISC). Registre des constructeurs : IEEE Registration Authority.",
                         objectName="muted")
        credits.setWordWrap(True)
        about_layout.addWidget(credits)

        # Page défilante : dans une petite fenêtre, les cartes gardent leur hauteur au lieu d'être écrasées.
        content = QWidget(objectName="content")
        self.scroll = QScrollArea(widgetResizable=True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.scroll)

        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        for card in (appearance, database, vendors, demo_card, about):
            layout.addWidget(card)
        layout.addStretch()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        info = self._services.settings.info()
        self.path_label.setText(str(info.path))
        self.size_label.setText(format_size(info.size_bytes))
        self.version_label.setText(f"version {info.schema_version} · SQLite {info.sqlite_version}")
        count = f"{oui.size():,}".replace(",", " ")  # séparateur de milliers à la française
        self.oui_label.setText(
            f"{count} préfixes connus (registre de l'IEEE, fourni avec l'application). "
            "Pour le mettre à jour : tools/update_oui.py (voir le README).")

    def _on_theme_changed(self, *args) -> None:
        mode = combo.value(self.theme_choice)
        self._services.settings.set(theme.SETTING_KEY, mode)
        self.theme_note.setText(f"Thème « {theme.MODES[mode]} » enregistré : il s'appliquera au prochain démarrage.")
        self.restart_button.show()
        self.message.emit(f"Thème « {theme.MODES[mode]} » enregistré")

    @staticmethod
    def _start(arguments: list[str]) -> bool:
        """Lance une nouvelle instance de l'application (exécutable ou mode développement)."""
        if not getattr(sys, "frozen", False):  # hors exécutable PyInstaller : python -m network_manager
            arguments = ["-m", "network_manager", *arguments]
        result = QProcess.startDetached(sys.executable, arguments)
        return result[0] if isinstance(result, tuple) else bool(result)  # PySide6 renvoie (succès, pid)

    def restart(self) -> None:
        """Relance l'application (avec les mêmes options, ex. --demo), puis ferme celle-ci."""
        self._start(sys.argv[1:])
        self.window().close()  # la fenêtre principale arrête proprement un éventuel scan en cours

    def launch_demo(self) -> None:
        """Ouvre la démonstration dans une fenêtre séparée ; celle-ci reste ouverte."""
        if self._start([demo.ARGUMENT]):
            self.message.emit("Démonstration lancée dans une nouvelle fenêtre")
        else:
            QMessageBox.warning(self, "Démonstration", "Impossible de lancer la démonstration.")

    def backup(self) -> None:
        folder = self._services.backups.folder()  # proposé par défaut : la copie apparaîtra dans la liste
        folder.mkdir(parents=True, exist_ok=True)
        default = f"{datetime.now():%Y%m%d-%H%M%S}-{Reason.MANUAL}.db"
        target, _ = QFileDialog.getSaveFileName(self, "Sauvegarder la base", str(folder / default),
                                                "Base SQLite (*.db)")
        if not target:
            return
        try:
            saved = self._services.settings.backup(target)
        except DomainError as exc:
            QMessageBox.warning(self, "Sauvegarde impossible", str(exc))
            return
        self.message.emit(f"Base sauvegardée : {saved}")

    def restore(self) -> None:
        dialog = RestoreDialog(self._services, self)
        dialog.exec()
        if dialog.chosen is None:
            return
        self.restoring.emit()
        try:
            previous = self._services.backups.restore(dialog.chosen)
        except DomainError as exc:
            QMessageBox.warning(self, "Restauration impossible", str(exc))
            self.restored.emit("Restauration annulée : vos données n'ont pas été modifiées")
            return
        self.restored.emit(f"Sauvegarde restaurée. Base précédente conservée : {previous.name}")
