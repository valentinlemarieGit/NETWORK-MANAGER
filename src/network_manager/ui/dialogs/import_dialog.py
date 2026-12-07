"""Fenêtre d'import : l'utilisateur complète et confirme les actions proposées par le scan.

- Nouveaux appareils : nom (proposé à partir du nom DNS), type ; site et statut communs.
- IP modifiée / MAC à compléter : case à cocher, décochée = rien n'est modifié.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from network_manager.domain.errors import DomainError
from network_manager.domain.models import EquipmentStatus, EquipmentType, MatchStatus
from network_manager.services import Services
from network_manager.services.backup_service import Reason
from network_manager.services.discovery_service import DiscoveryRow, NewEquipment, suggested_name
from network_manager.ui.equipment_style import type_icon
from network_manager.ui.widgets import combo


class ImportDialog(QDialog):
    def __init__(self, services: Services, rows: list[DiscoveryRow], default_site_id: int | None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Importer dans l'inventaire")
        self.setMinimumSize(1000, 420)
        self._services = services
        self.new_rows = [r for r in rows if r.status == MatchStatus.NEW]
        self.update_rows = [r for r in rows if r.status in (MatchStatus.IP_CHANGED, MatchStatus.MAC_UNKNOWN)]
        self.errors: list[str] = []
        self.done_count = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        # ---- nouveaux appareils
        self.name_edits: list[QLineEdit] = []
        self.type_combos: list[QComboBox] = []
        if self.new_rows:
            layout.addWidget(QLabel(f"Nouveaux appareils ({len(self.new_rows)})", objectName="sectionTitle"))
            common = QFormLayout()
            self.site = QComboBox()
            combo.fill(self.site, [("— Aucun site —", None)] + [(s.label, s.id) for s in services.sites.list()],
                       selected=default_site_id)
            self.status = QComboBox()
            combo.fill(self.status, [(s.label, s) for s in EquipmentStatus], selected=EquipmentStatus.TO_IDENTIFY)
            common.addRow("Site", self.site)
            common.addRow("Statut", self.status)
            layout.addLayout(common)

            table = QTableWidget(len(self.new_rows), 5)
            table.setHorizontalHeaderLabels(["Adresse IP", "Adresse MAC", "Constructeur", "Nom", "Type"])
            table.verticalHeader().hide()
            header = table.horizontalHeader()
            header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)  # le nom prend la place libre
            header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
            header.resizeSection(4, 240)
            for index, row in enumerate(self.new_rows):
                for column, value in enumerate((row.ip_address, row.mac_address, row.vendor or "—")):
                    table.setItem(index, column, QTableWidgetItem(value))
                name = QLineEdit(suggested_name(row))
                name.setCursorPosition(0)  # afficher le début du nom, pas la fin
                kind = QComboBox()
                for equipment_type in EquipmentType:
                    kind.addItem(type_icon(equipment_type), equipment_type.label, equipment_type)
                combo.select(kind, EquipmentType.OTHER)
                table.setCellWidget(index, 3, name)
                table.setCellWidget(index, 4, kind)
                self.name_edits.append(name)
                self.type_combos.append(kind)
            table.setRowHeight(0, 36)
            table.verticalHeader().setDefaultSectionSize(38)
            layout.addWidget(table, stretch=1)

        # ---- mises à jour d'équipements existants
        self.update_checks: list[QCheckBox] = []
        if self.update_rows:
            layout.addWidget(QLabel(f"Équipements existants à mettre à jour ({len(self.update_rows)})",
                                    objectName="sectionTitle"))
            for row in self.update_rows:
                if row.status == MatchStatus.IP_CHANGED:
                    text = (f"{row.equipment_name} : remplacer l'IP {row.known_ip or '(aucune)'} par "
                            f"{row.ip_address} (réseau et VLAN recalculés)")
                else:
                    text = f"{row.equipment_name} ({row.ip_address}) : enregistrer la MAC {row.mac_address}"
                check = QCheckBox(text)
                check.setChecked(True)
                self.update_checks.append(check)
                layout.addWidget(check)

        note = QLabel("Les informations déjà saisies dans l'inventaire ne sont modifiées que pour les "
                      "actions cochées ci-dessus. Une sauvegarde de la base est créée avant l'import.",
                      objectName="muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.error_label = QLabel(objectName="formError")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Importer")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("primaryButton")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Annuler")
        buttons.accepted.connect(self.submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def submit(self) -> None:
        """Applique chaque action séparément : une erreur sur une ligne n'empêche pas les autres."""
        self.errors.clear()
        pending = any(not r.imported for r in self.new_rows) or any(
            check.isChecked() and not r.imported for r, check in zip(self.update_rows, self.update_checks, strict=True))
        if pending:
            try:  # une seule sauvegarde pour tout le lot ; si elle échoue, rien n'est importé
                self._services.backups.before_import(Reason.DISCOVERY)
            except DomainError as exc:
                self.error_label.setText(str(exc))
                self.error_label.show()
                return
        for row, name, kind in zip(self.new_rows, self.name_edits, self.type_combos, strict=True):
            if row.imported:
                continue
            self._apply(row, lambda r=row, n=name, k=kind: self._services.discovery.import_new(r, NewEquipment(
                name=n.text(), type=combo.value(k), status=combo.value(self.status), site_id=combo.value(self.site))))
        for row, check in zip(self.update_rows, self.update_checks, strict=True):
            if row.imported or not check.isChecked():
                continue
            if row.status == MatchStatus.IP_CHANGED:
                self._apply(row, lambda r=row: self._services.discovery.apply_ip_change(r))
            else:
                self._apply(row, lambda r=row: self._services.discovery.complete_mac(r))

        if self.errors:
            self.error_label.setText("Certaines lignes n'ont pas pu être importées :\n" + "\n".join(self.errors))
            self.error_label.show()
            return
        self.accept()

    def _apply(self, row: DiscoveryRow, action) -> None:
        try:
            action()
            self.done_count += 1
        except DomainError as exc:
            self.errors.append(f"• {row.ip_address} : {exc}")
