"""Fenêtre « Câbles (LLDP) » : interroge les équipements d'un site par SNMP et enregistre
les câbles observés entre équipements de l'inventaire.

La communauté SNMP (mot de passe de lecture) est saisie à chaque fois : elle n'est jamais
enregistrée, ni dans la base ni dans les paramètres.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from network_manager.discovery.lldp import LldpReport, PysnmpClient, SnmpClient
from network_manager.services import Services
from network_manager.services.topology_service import LldpOutcome, SnmpTarget
from network_manager.ui.equipment_style import type_icon
from network_manager.ui.lldp_worker import LldpWorker


def describe(outcome: LldpOutcome) -> list[str]:
    """Compte rendu lisible d'un équipement interrogé."""
    lines = [f"✔ {outcome.equipment_name} : {len(outcome.linked)} câble(s) enregistré(s)"
             + (f", {outcome.removed} ancien(s) câble(s) retiré(s)" if outcome.removed else "")]
    for match in outcome.linked:
        n = match.neighbor
        lines.append(f"    {n.local_port}  ⇄  {match.equipment_name} ({n.remote_port})  · reconnu par {match.matched_by}")
    for match in outcome.unknown:
        n = match.neighbor
        who = n.remote_name or n.chassis_id
        where = f", {n.remote_ip}" if n.remote_ip else ""
        lines.append(f"    {n.local_port}  ⇄  {who}{where} — absent de l'inventaire")
    if not outcome.matches:
        lines.append("    aucun voisin LLDP annoncé (LLDP désactivé sur l'équipement ?)")
    return lines


class LldpDialog(QDialog):
    def __init__(self, services: Services, site_id: int | None,
                 client_factory: Callable[[], SnmpClient] = PysnmpClient,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Câbles entre équipements (LLDP)")
        self.setMinimumSize(820, 600)
        self._services = services
        self._client_factory = client_factory
        self._thread: QThread | None = None
        self._worker: LldpWorker | None = None
        self.targets: list[SnmpTarget] = services.topology.snmp_targets(site_id)
        self.changed = False
        self.linked = self.unknown = self.unreachable = 0
        self._names: dict[int, str] = {}  # id -> « nom (IP) » pour le compte rendu

        intro = QLabel(
            "Les switchs, routeurs et bornes Wi-Fi qui ont LLDP activé connaissent leurs voisins directs. "
            "L'application les lit par SNMP (lecture seule) et dessine sur la carte les câbles entre "
            "équipements de l'inventaire. Les voisins inconnus sont seulement signalés.", objectName="muted")
        intro.setWordWrap(True)

        self.community = QLineEdit()
        self.community.setEchoMode(QLineEdit.EchoMode.Password)
        self.community.setPlaceholderText("ex. public")
        self.community.setMaximumWidth(260)
        form = QFormLayout()
        form.addRow("Communauté SNMP v2c", self.community)
        note = QLabel("Saisie uniquement pour cette recherche : elle n'est jamais enregistrée.", objectName="muted")
        form.addRow("", note)

        self.table = QTableWidget(len(self.targets), 3)
        self.table.setHorizontalHeaderLabels(["Équipement", "Type", "Adresse interrogée"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for row, target in enumerate(self.targets):
            name = QTableWidgetItem(type_icon(target.type), target.name)
            name.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            name.setCheckState(Qt.CheckState.Checked if target.suggested else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, name)
            self.table.setItem(row, 1, QTableWidgetItem(target.type.label))
            self.table.setItem(row, 2, QTableWidgetItem(target.ip_address))

        self.log = QPlainTextEdit(readOnly=True)
        self.log.setPlaceholderText("Le compte rendu s'affichera ici.")
        self.status_label = QLabel(objectName="muted")
        if not self.targets:
            self.status_label.setText("Aucun équipement de ce site n'a d'adresse IP : rien à interroger.")

        self.start_button = QPushButton("Interroger les équipements cochés", objectName="primaryButton")
        self.start_button.setEnabled(bool(self.targets))
        self.start_button.clicked.connect(self.start)
        self.cancel_button = QPushButton("Arrêter")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel)
        close = QPushButton("Fermer")
        close.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(QLabel("Équipements à interroger", objectName="sectionTitle"))
        layout.addWidget(self.table, stretch=2)
        layout.addWidget(QLabel("Compte rendu", objectName="sectionTitle"))
        layout.addWidget(self.log, stretch=3)
        layout.addWidget(self.status_label)
        layout.addLayout(buttons)

    def checked_targets(self) -> list[SnmpTarget]:
        return [t for row, t in enumerate(self.targets)
                if self.table.item(row, 0).checkState() == Qt.CheckState.Checked]

    @property
    def running(self) -> bool:
        return self._thread is not None

    def start(self) -> None:
        targets = self.checked_targets()
        community = self.community.text().strip()
        if not targets:
            self.status_label.setText("Cochez au moins un équipement.")
            return
        if not community:
            self.status_label.setText("Saisissez la communauté SNMP.")
            self.community.setFocus()
            return
        self.linked = self.unknown = self.unreachable = 0
        self._names = {t.equipment_id: f"{t.name} ({t.ip_address})" for t in targets}
        self.log.clear()

        self._thread = QThread(self)
        self._worker = LldpWorker(targets, community, self._client_factory)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.answered.connect(self._on_answered)
        self._worker.failed.connect(self._on_failed)
        self._worker.progress.connect(
            lambda done, total: self.status_label.setText(f"Interrogation… {done} / {total}"))
        self._worker.finished.connect(self._on_finished)
        self._set_running(True)
        self.status_label.setText(f"Interrogation de {len(targets)} équipement(s)…")
        self._thread.start()

    def cancel(self) -> None:
        if self._worker:
            self._worker.cancel()
            self.status_label.setText("Arrêt après l'équipement en cours…")

    def _on_answered(self, equipment_id: int, report: LldpReport) -> None:
        outcome = self._services.topology.record(equipment_id, report)
        self.changed = self.changed or bool(outcome.linked or outcome.removed)
        self.linked += len(outcome.linked)
        self.unknown += len(outcome.unknown)
        for line in describe(outcome):
            self.log.appendPlainText(line)

    def _on_failed(self, equipment_id: int, error: str) -> None:
        self.unreachable += 1
        self.log.appendPlainText(f"✖ {self._names.get(equipment_id, '?')} : {error}")

    def _on_finished(self, cancelled: bool) -> None:
        self._stop_thread()
        self._set_running(False)
        summary = (f"{self.linked} câble(s) enregistré(s) · {self.unknown} voisin(s) hors inventaire · "
                   f"{self.unreachable} équipement(s) sans réponse")
        self.status_label.setText(("Arrêté : " if cancelled else "Terminé : ") + summary)
        if self.unreachable:
            self.log.appendPlainText(
                "\nSans réponse : vérifiez que SNMP v2c est activé sur l'équipement, que la communauté est "
                "correcte et que ce PC est autorisé à l'interroger (liste d'accès, pare-feu, port UDP 161).")

    def _set_running(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.cancel_button.setEnabled(running)
        self.community.setEnabled(not running)
        self.table.setEnabled(not running)

    def _stop_thread(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = None
            self._worker = None

    def done(self, result: int) -> None:
        """Fermeture pendant l'interrogation : on arrête proprement le thread avant de fermer."""
        if self._worker is not None:
            self._worker.cancel()
            self._worker.answered.disconnect(self._on_answered)
            self._worker.finished.disconnect(self._on_finished)
            self._stop_thread()
        super().done(result)
