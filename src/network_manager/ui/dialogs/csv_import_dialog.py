"""Aperçu d'un import CSV : chaque ligne validée, avec ses erreurs, avant tout enregistrement.

La fenêtre est générique : elle sert à l'import des équipements comme à celui des
interventions. L'appelant fournit les colonnes à afficher et l'action d'import.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from network_manager.services.csv_format import ImportPreview
from network_manager.domain.errors import DomainError
from network_manager.ui import theme
from network_manager.ui.widgets.table_model import Column, ObjectTableModel

EQUIPMENT_COLUMNS = [
    Column("Nom", lambda r: r.values.get("nom"), bold=True),
    Column("Type", lambda r: r.values.get("type")),
    Column("Site", lambda r: r.values.get("site")),
    Column("Adresse IP", lambda r: r.values.get("adresse_ip"), monospace=True),
    Column("Adresse MAC", lambda r: r.values.get("adresse_mac"), monospace=True),
    Column("IPv6", lambda r: r.values.get("adresses_ipv6"), monospace=True),
]

INTERVENTION_COLUMNS = [
    Column("Équipement", lambda r: r.values.get("equipement"), bold=True),
    Column("Site", lambda r: r.values.get("site")),
    Column("Date", lambda r: r.values.get("date")),
    Column("Type", lambda r: r.values.get("type")),
    Column("Description", lambda r: (r.values.get("description") or "")[:60]),
]


class CsvImportDialog(QDialog):
    def __init__(self, preview: ImportPreview, columns: list[Column],
                 apply: Callable[[ImportPreview], tuple[int, list[str]]],
                 title: str = "Importer un fichier CSV", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumSize(1000, 520)
        self._preview = preview
        self._apply = apply
        self.created = 0
        self.errors: list[str] = []

        valid, total = len(preview.valid_rows), len(preview.rows)
        summary = QLabel(f"{Path(preview.path).name} : {total} ligne(s) lue(s), "
                         f"{valid} valide(s), {total - valid} en erreur.", objectName="sectionTitle")
        hint = QLabel("Seules les lignes valides seront importées. Corrigez les autres dans le fichier, "
                      "puis importez-le de nouveau : les lignes déjà importées seront alors signalées "
                      "comme doublons. Une sauvegarde de la base est créée avant l'import.", objectName="muted")
        hint.setWordWrap(True)
        if preview.ignored_columns:
            hint.setText(hint.text() + f"\nColonnes ignorées : {', '.join(preview.ignored_columns)}.")

        model = ObjectTableModel([
            Column("Ligne", lambda r: r.line, align_right=True),
            *columns,
            Column("Vérification", lambda r: "Valide" if r.ok else " · ".join(r.errors),
                   color=lambda r: theme.SUCCESS if r.ok else theme.DANGER),
        ], self)
        model.set_rows(preview.rows)
        table = QTableView()
        table.setModel(model)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # lecture seule : pas de cadre de focus
        table.setShowGrid(False)
        table.verticalHeader().hide()
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(model.columnCount() - 1, QHeaderView.ResizeMode.Stretch)

        self.error_label = QLabel(objectName="formError")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.import_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.import_button.setText(f"Importer {valid} ligne(s)")
        self.import_button.setObjectName("primaryButton")
        self.import_button.setEnabled(valid > 0)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Annuler")
        buttons.accepted.connect(self.submit)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(summary)
        layout.addWidget(hint)
        layout.addWidget(table, stretch=1)
        layout.addWidget(self.error_label)
        layout.addWidget(buttons)

    def submit(self) -> None:
        try:
            self.created, self.errors = self._apply(self._preview)
        except DomainError as exc:  # sauvegarde préalable impossible : rien n'a été importé
            self.error_label.setText(str(exc))
            self.error_label.show()
            return
        if self.errors:
            # Cas rare : un doublon apparu entre l'aperçu et l'import. On l'affiche sans fermer.
            self.error_label.setText(f"{self.created} ligne(s) importée(s). Erreurs :\n" + "\n".join(self.errors))
            self.error_label.show()
            self.import_button.setEnabled(False)
            return
        self.accept()
