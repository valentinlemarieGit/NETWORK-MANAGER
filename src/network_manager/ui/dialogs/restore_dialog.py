"""Choix d'une sauvegarde à restaurer : liste des copies connues, ou autre fichier.

La fenêtre ne fait que CHOISIR (et faire confirmer) : la restauration est lancée par la page
Paramètres, une fois la fenêtre fermée et les scans en cours arrêtés.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from network_manager.domain.errors import DomainError
from network_manager.services import Services
from network_manager.services.backup_service import KEEP_IMPORT_BACKUPS, Backup
from network_manager.ui.formatting import format_size
from network_manager.ui.widgets.table_model import Column, ObjectTableModel


class RestoreDialog(QDialog):
    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Restaurer une sauvegarde")
        self.setMinimumSize(900, 460)
        self._services = services
        self.chosen: Path | None = None

        current = services.backups.current()
        title = QLabel(f"Base actuelle : {current.content}", objectName="sectionTitle")
        hint = QLabel(
            "Une copie est créée automatiquement avant chaque import et avant chaque restauration. "
            f"Les {KEEP_IMPORT_BACKUPS} dernières copies d'import sont conservées ; les autres ne sont "
            "jamais supprimées par l'application.", objectName="muted")
        hint.setWordWrap(True)

        self.model = ObjectTableModel([
            Column("Date", lambda b: f"{b.created_at:%d/%m/%Y %H:%M:%S}", sort_key=lambda b: b.created_at),
            Column("Motif", lambda b: b.reason.label, bold=True),
            Column("Contenu", lambda b: b.content),
            Column("Taille", lambda b: format_size(b.size_bytes), align_right=True),
            Column("Fichier", lambda b: b.path.name),
        ], self)
        self.model.set_rows(services.backups.list())
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self.table.selectionModel().selectionChanged.connect(self._update_button)

        self.restore_button = QPushButton("Restaurer la sélection…", objectName="primaryButton")
        self.restore_button.clicked.connect(self._choose_selected)
        other = QPushButton("Choisir un autre fichier…")
        other.clicked.connect(self._choose_file)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addWidget(other)
        buttons.addStretch()
        buttons.addWidget(self.restore_button)
        buttons.addWidget(cancel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(hint)
        if self.model.rowCount():
            layout.addWidget(self.table, stretch=1)
        else:
            layout.addWidget(QLabel("Aucune sauvegarde pour le moment.", objectName="emptyState"), stretch=1)
        layout.addLayout(buttons)
        self._update_button()

    def _update_button(self, *args) -> None:
        self.restore_button.setEnabled(self.table.selectionModel().hasSelection())

    def _choose_selected(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self.choose(self.model.row_object(rows[0].row()))

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choisir une sauvegarde", str(self._services.backups.folder()),
                                              "Base SQLite (*.db);;Tous (*)")
        if not path:
            return
        try:
            backup = self._services.backups.inspect(path)
        except DomainError as exc:
            QMessageBox.warning(self, "Sauvegarde inutilisable", str(exc))
            return
        self.choose(backup)

    def choose(self, backup: Backup) -> None:
        current = self._services.backups.current()
        if self.confirm(
                f"Remplacer TOUTES les données actuelles par la sauvegarde du "
                f"{backup.created_at:%d/%m/%Y à %H:%M} ?\n\n"
                f"Actuellement : {current.content}\n"
                f"Après restauration : {backup.content}\n\n"
                "Une copie de la base actuelle est créée avant le remplacement."):
            self.chosen = backup.path
            self.accept()

    def confirm(self, text: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Warning, "Restaurer une sauvegarde", text, parent=self)
        restore = box.addButton("Restaurer", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Annuler", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is restore
