"""Aperçu d'un import CSV : chaque ligne validée, avec ses erreurs, avant tout enregistrement."""

from __future__ import annotations

from pathlib import Path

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

from network_manager.services import Services
from network_manager.services.csv_service import ImportPreview
from network_manager.ui.widgets.table_model import Column, ObjectTableModel


class CsvImportDialog(QDialog):
    def __init__(self, services: Services, preview: ImportPreview, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Importer un fichier CSV")
        self.setMinimumSize(980, 520)
        self._services = services
        self._preview = preview
        self.created = 0
        self.errors: list[str] = []

        valid, total = len(preview.valid_rows), len(preview.rows)
        summary = QLabel(f"{Path(preview.path).name} : {total} ligne(s) lue(s), "
                         f"{valid} valide(s), {total - valid} en erreur.", objectName="sectionTitle")
        hint = QLabel("Seules les lignes valides seront importées. Corrigez les autres dans le fichier, "
                      "puis importez-le de nouveau : les lignes déjà importées seront alors signalées "
                      "comme doublons.", objectName="muted")
        hint.setWordWrap(True)
        if preview.ignored_columns:
            hint.setText(hint.text() + f"\nColonnes ignorées : {', '.join(preview.ignored_columns)}.")

        model = ObjectTableModel([
            Column("Ligne", lambda r: r.line, align_right=True),
            Column("Nom", lambda r: r.values.get("nom"), bold=True),
            Column("Type", lambda r: r.values.get("type")),
            Column("Site", lambda r: r.values.get("site")),
            Column("Adresse IP", lambda r: r.values.get("adresse_ip"), monospace=True),
            Column("Adresse MAC", lambda r: r.values.get("adresse_mac"), monospace=True),
            Column("Vérification", lambda r: "Valide" if r.ok else " · ".join(r.errors),
                   color=lambda r: "#15803d" if r.ok else "#b91c1c"),
        ], self)
        model.set_rows(preview.rows)
        table = QTableView()
        table.setModel(model)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setShowGrid(False)
        table.verticalHeader().hide()
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)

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
        self.created, self.errors = self._services.csv.apply(self._preview)
        if self.errors:
            # Cas rare : un doublon apparu entre l'aperçu et l'import. On l'affiche sans fermer.
            self.error_label.setText(f"{self.created} équipement(s) importé(s). Erreurs :\n" + "\n".join(self.errors))
            self.error_label.show()
            self.import_button.setEnabled(False)
            return
        self.accept()
