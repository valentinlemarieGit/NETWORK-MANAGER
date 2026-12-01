"""Paramètres : emplacement et sauvegarde de la base, base des constructeurs, à propos."""

from __future__ import annotations

import platform
from datetime import datetime

import PySide6
from PySide6.QtCore import Qt, QUrl, Signal, qVersion
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from network_manager import APP_NAME, __version__, paths
from network_manager.discovery import oui
from network_manager.domain.errors import DomainError
from network_manager.services import Services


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


def _size(size: int) -> str:
    return f"{size / 1024:.0f} Ko" if size < 1024 * 1024 else f"{size / 1024 / 1024:.1f} Mo"


class SettingsPage(QWidget):
    message = Signal(str)

    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services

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
        backup.clicked.connect(self.backup)
        open_folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.data_dir()))))
        buttons.addWidget(backup)
        buttons.addWidget(open_folder)
        buttons.addStretch()
        database_layout.addLayout(buttons)

        # ---- constructeurs
        vendors, vendors_layout = _card("Base des constructeurs (OUI)")
        self.oui_label = _value("")
        vendors_layout.addWidget(self.oui_label)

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

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        for card in (database, vendors, about):
            layout.addWidget(card)
        layout.addStretch()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        info = self._services.settings.info()
        self.path_label.setText(str(info.path))
        self.size_label.setText(_size(info.size_bytes))
        self.version_label.setText(f"version {info.schema_version} · SQLite {info.sqlite_version}")
        self.oui_label.setText(
            f"{oui.size():,} préfixes connus (registre de l'IEEE, fourni avec l'application). ".replace(",", " ")
            + "Pour le mettre à jour : tools/update_oui.py (voir le README).")

    def backup(self) -> None:
        default = f"network-manager-{datetime.now():%Y%m%d-%H%M}.db"
        target, _ = QFileDialog.getSaveFileName(self, "Sauvegarder la base", str(paths.data_dir() / default),
                                                "Base SQLite (*.db)")
        if not target:
            return
        try:
            saved = self._services.settings.backup(target)
        except DomainError as exc:
            QMessageBox.warning(self, "Sauvegarde impossible", str(exc))
            return
        self.message.emit(f"Base sauvegardée : {saved}")
