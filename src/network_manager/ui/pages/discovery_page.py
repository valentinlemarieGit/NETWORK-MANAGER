"""Page Network Discovery : choix de l'interface et de la plage, scan ARP, résultats, import."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from PySide6.QtCore import QSortFilterProxyModel, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from network_manager.discovery import arp, policy
from network_manager.discovery.arp import DiscoveryProvider
from network_manager.discovery import ndp
from network_manager.discovery.interfaces import LocalInterface, list_local_interfaces
from network_manager.domain.models import MatchStatus, Scan
from network_manager.services import Services
from network_manager.services.discovery_service import DiscoveryRow, ScanRecord
from network_manager.services.settings_service import SCHEDULE_INTERVALS, ScanSchedule
from network_manager.ui import theme
from network_manager.ui.dialogs.equipment_sheet import EquipmentSheet
from network_manager.ui.dialogs.import_dialog import ImportDialog
from network_manager.ui.formatting import format_datetime
from network_manager.ui.scan_worker import ScanWorker
from network_manager.ui.widgets import combo
from network_manager.ui.widgets.table_model import SORT_ROLE, Column, ObjectTableModel

STATUS_ROLES = {
    MatchStatus.NEW: "ACCENT",
    MatchStatus.KNOWN: "SUCCESS",
    MatchStatus.IP_CHANGED: "WARNING",
    MatchStatus.MAC_UNKNOWN: "WARNING",
    MatchStatus.IP_CONFLICT: "DANGER",
    MatchStatus.MISSING: "NEUTRAL",
}


def ipv6_summary(row: DiscoveryRow) -> str:
    """Colonne compacte : la première adresse (publique de préférence) et le nombre d'autres."""
    if not row.ipv6:
        return ""
    return row.ipv6[0] + (f"  (+{len(row.ipv6) - 1})" if len(row.ipv6) > 1 else "")


def match_color(status: MatchStatus) -> str:
    return getattr(theme, STATUS_ROLES[status])


def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame(objectName="card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)
    layout.addWidget(QLabel(title, objectName="sectionTitle"))
    return card, layout


SCHEDULE_LABELS = {0: "Désactivé", 15: "Toutes les 15 min", 30: "Toutes les 30 min",
                   60: "Toutes les heures", 240: "Toutes les 4 heures"}


class DiscoveryPage(QWidget):
    message = Signal(str)
    new_devices = Signal(int)
    """Émis après un scan AUTOMATIQUE qui a trouvé des appareils absents de l'inventaire."""

    def __init__(self, services: Services, parent: QWidget | None = None,
                 provider_factory: Callable[[], DiscoveryProvider] = arp.default_provider,
                 interfaces_provider: Callable[[], list[LocalInterface]] = list_local_interfaces,
                 resolve_names: bool = True,
                 neighbors_provider: ndp.NeighborsProvider = ndp.read_neighbors) -> None:
        super().__init__(parent)
        self._services = services
        self._provider_factory = provider_factory  # remplaçable par un simulateur dans les tests
        self._neighbors_provider = neighbors_provider  # table des voisins IPv6 (simulée dans les tests)
        self._resolve_names = resolve_names
        self._interfaces_provider = interfaces_provider
        self._interfaces: list[LocalInterface] = []
        self._thread: QThread | None = None
        self._closed = False
        """Page arrêtée (fermeture, restauration) : un résultat encore en attente est ignoré."""
        self._worker: ScanWorker | None = None
        self.current_scan: Scan | None = None
        self._all_rows: list[DiscoveryRow] = []

        # ------------------------------------------------ étape 1 : interface et plage
        self.interface_choice = QComboBox()
        self.interface_choice.setMinimumWidth(280)
        self.site_choice = QComboBox()
        self.site_choice.setMinimumWidth(220)
        self.range_edit = QLineEdit(placeholderText="192.168.1.0/24")
        self.range_edit.setMaximumWidth(200)
        self.range_info = QLabel(objectName="muted")
        self.interface_info = QLabel(objectName="muted")
        self.interface_info.setWordWrap(True)
        self.scan_button = QPushButton("Lancer le scan", objectName="primaryButton")
        self.cancel_button = QPushButton("Annuler")
        self.cancel_button.hide()
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.hide()
        self.status_label = QLabel(objectName="muted")
        self.status_label.setWordWrap(True)

        # Scan automatique : une minuterie Qt (QTimer) relance le scan à intervalle régulier,
        # tant que l'application est ouverte.
        self.schedule_choice = QComboBox()
        combo.fill(self.schedule_choice, [(SCHEDULE_LABELS[m], m) for m in SCHEDULE_INTERVALS])
        self.schedule_info = QLabel(objectName="muted")
        self.schedule_info.setWordWrap(True)
        self._schedule = ScanSchedule()
        self._next_scan_at: datetime | None = None
        self._schedule_timer = QTimer(self)
        self._schedule_timer.timeout.connect(self.run_scheduled_scan)
        self._pending: dict = {}

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.addWidget(QLabel("Interface"), 0, 0)
        grid.addWidget(self.interface_choice, 0, 1)
        grid.addWidget(self.interface_info, 0, 2, 1, 3)
        grid.addWidget(QLabel("Plage à scanner"), 1, 0)
        grid.addWidget(self.range_edit, 1, 1)
        grid.addWidget(self.range_info, 1, 2, 1, 3)
        grid.addWidget(QLabel("Site de ce réseau"), 2, 0)
        grid.addWidget(self.site_choice, 2, 1)
        grid.addWidget(QLabel("Scan automatique"), 3, 0)
        grid.addWidget(self.schedule_choice, 3, 1)
        grid.addWidget(self.schedule_info, 3, 2, 1, 3)
        grid.setColumnStretch(4, 1)

        actions = QHBoxLayout()
        actions.addWidget(self.scan_button)
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.progress, stretch=1)
        actions.addStretch()  # bouton à sa taille naturelle quand la barre de progression est masquée

        scan_card, scan_layout = _card("1. Réseau à analyser")
        scan_layout.addLayout(grid)
        scan_layout.addLayout(actions)
        scan_layout.addWidget(self.status_label)
        limits = QLabel(
            "Le scan ARP n'interroge que le réseau local auquel ce PC est directement relié (même segment "
            "de niveau 2). Il ne découvre ni les VLAN, ni les équipements situés derrière un routeur. "
            "Ne scannez que des réseaux pour lesquels vous disposez d'une autorisation.",
            objectName="muted")
        limits.setWordWrap(True)
        scan_layout.addWidget(limits)

        # ------------------------------------------------ étape 2 : résultats
        self.model = ObjectTableModel([
            Column("Adresse IP", lambda r: r.ip_address, monospace=True, sort_key=lambda r: r.ip_num),
            Column("Adresse MAC", lambda r: r.mac_address, monospace=True,
                   color=lambda r: theme.VIOLET if r.random_mac else None),
            Column("Constructeur", lambda r: r.vendor),
            Column("Nom DNS", lambda r: r.hostname),
            Column("IPv6", ipv6_summary, monospace=True, empty=""),
            Column("Rapprochement", lambda r: r.status.label, color=lambda r: match_color(r.status), bold=True),
            Column("Détail", self.detail, empty=""),
        ], self)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(SORT_ROLE)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        # Sélection multiple : Ctrl + clic (individuelle) ou Maj + clic (plage).
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.doubleClicked.connect(self.open_sheet)
        self.table.selectionModel().selectionChanged.connect(self._update_buttons)

        self.search = QLineEdit(placeholderText="Rechercher (IP, MAC, constructeur…)")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(300)
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.status_filter = QComboBox()
        combo.fill(self.status_filter, [("Tous les résultats", None)] + [(s.label, s) for s in MatchStatus])
        self.status_filter.currentIndexChanged.connect(self._apply_status_filter)
        self.select_new_button = QPushButton("Sélectionner les nouveaux")
        self.sheet_button = QPushButton("Ouvrir la fiche")
        self.import_button = QPushButton("Importer la sélection", objectName="primaryButton")
        self.select_new_button.clicked.connect(self.select_new)
        self.sheet_button.clicked.connect(self.open_sheet)
        self.import_button.clicked.connect(self.import_selection)

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.search)
        toolbar.addWidget(self.status_filter)
        toolbar.addStretch()
        for button in (self.select_new_button, self.sheet_button, self.import_button):
            toolbar.addWidget(button)

        self.summary = QLabel(objectName="muted")
        results_card, results_layout = _card("2. Appareils détectés")
        results_layout.addLayout(toolbar)
        results_layout.addWidget(self.summary)
        results_layout.addWidget(self.table, stretch=1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        layout.addWidget(scan_card)
        layout.addWidget(results_card, stretch=1)

        self.interface_choice.currentIndexChanged.connect(self._on_interface_changed)
        self.range_edit.textChanged.connect(self._update_range_info)
        self.scan_button.clicked.connect(self.start_scan)
        self.cancel_button.clicked.connect(self.cancel_scan)
        self._update_buttons()

        # La planification enregistrée reprend dès l'ouverture de l'application.
        self._apply_schedule(self._services.settings.schedule())
        self.schedule_choice.currentIndexChanged.connect(self._on_schedule_changed)

    # ------------------------------------------------------------------ préparation

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._thread is None:  # pas de rechargement pendant un scan
            self.reload()

    def reload(self) -> None:
        """Interfaces locales, sites, et résultats du dernier scan."""
        combo.fill(self.site_choice, [("— Aucun site —", None)] + [(s.label, s.id) for s in self._services.sites.list()],
                   selected=combo.value(self.site_choice))
        try:
            self._interfaces = self._interfaces_provider()
        except Exception as exc:  # noqa: BLE001
            self._interfaces = []
            self.status_label.setText(f"Impossible de lister les interfaces réseau : {exc}")
        previous = self.interface_choice.currentText()
        combo.fill(self.interface_choice,
                   [(i.label + ("" if i.scannable else "  (non scannable)"), index)
                    for index, i in enumerate(self._interfaces)])
        index = self.interface_choice.findText(previous)
        self.interface_choice.setCurrentIndex(index if index >= 0 else 0)
        self._on_interface_changed()
        if not self._interfaces:
            self.status_label.setText("Aucune interface réseau IPv4 active n'a été trouvée.")

        if self.current_scan is None:
            self.current_scan = self._services.discovery.latest_scan()
        self._load_rows()

    def detail(self, row: DiscoveryRow) -> str:
        """Colonne « Détail ». Windows répond à sa propre requête ARP : le PC qui scanne apparaît
        donc dans les résultats. On le signale pour ne pas le confondre avec un autre appareil."""
        own = {str(i.address) for i in self._interfaces}
        if row.ip_address in own:
            return f"Ce PC · {row.detail}" if row.detail else "Ce PC (appareil qui lance le scan)"
        return row.detail

    def _selected_interface(self) -> LocalInterface | None:
        index = combo.value(self.interface_choice)
        return self._interfaces[index] if index is not None and index < len(self._interfaces) else None

    def _on_interface_changed(self, *args) -> None:
        interface = self._selected_interface()
        if interface is None:
            self.interface_info.setText("")
            return
        self.interface_info.setText(
            f"IP {interface.address}  ·  masque {interface.netmask}  ·  réseau {interface.network}"
            + (f"  ·  MAC {interface.mac_address}" if interface.mac_address else ""))
        self.range_edit.setText(str(interface.suggested_range))
        # Site proposé : celui dont un réseau enregistré contient l'adresse de ce PC.
        network = self._services.equipment.detect_network(str(interface.address), None)
        if network is not None and combo.value(self.site_choice) is None:
            combo.select(self.site_choice, network.site_id)

    def _local_networks(self):
        return [i.network for i in self._interfaces if i.is_up]

    def _update_range_info(self) -> None:
        try:
            network = policy.validate(self.range_edit.text(), self._local_networks())
        except policy.ScanNotAllowed as exc:
            self.range_info.setText(str(exc))
            self.range_info.setStyleSheet(f"color: {theme.DANGER};")
            self.scan_button.setEnabled(False)
            return
        self.range_info.setStyleSheet("")
        self.range_info.setText(f"{network.num_addresses - 2} adresses à interroger")
        self.scan_button.setEnabled(self._thread is None)

    # ------------------------------------------------------------------ scan

    def start_scan(self) -> None:
        """Scan lancé à la main, avec la plage et le site du formulaire."""
        try:
            network = policy.validate(self.range_edit.text(), self._local_networks())
        except policy.ScanNotAllowed as exc:
            QMessageBox.warning(self, "Scan impossible", str(exc))
            return
        interface = self._selected_interface()
        self._launch(network, combo.value(self.site_choice), interface.name if interface else None, scheduled=False)

    # ------------------------------------------------------------------ scan automatique

    def _on_schedule_changed(self, *args) -> None:
        """L'utilisateur choisit un intervalle : on mémorise la plage et le site affichés."""
        minutes = combo.value(self.schedule_choice)
        schedule = ScanSchedule()
        if minutes:
            try:
                network = policy.validate(self.range_edit.text(), self._local_networks())
            except policy.ScanNotAllowed as exc:
                QMessageBox.warning(self, "Scan automatique impossible", str(exc))
            else:
                schedule = ScanSchedule(minutes, str(network), combo.value(self.site_choice))
        self._services.settings.save_schedule(schedule)
        self._apply_schedule(schedule)
        self.message.emit(f"Scan automatique activé : {SCHEDULE_LABELS[minutes].lower()} sur {schedule.cidr}"
                          if schedule.enabled else "Scan automatique désactivé")

    def _apply_schedule(self, schedule: ScanSchedule) -> None:
        self._schedule = schedule
        self.schedule_choice.blockSignals(True)
        combo.select(self.schedule_choice, schedule.interval_minutes if schedule.enabled else 0)
        self.schedule_choice.blockSignals(False)
        if schedule.enabled:
            self._schedule_timer.start(schedule.interval_minutes * 60_000)
            self._next_scan_at = datetime.now() + timedelta(minutes=schedule.interval_minutes)
        else:
            self._schedule_timer.stop()
            self._next_scan_at = None
        self._update_schedule_info()

    def _update_schedule_info(self) -> None:
        if not self._schedule.enabled:
            self.schedule_info.setText("Relance le scan à intervalle régulier, tant que l'application est ouverte.")
            return
        self.schedule_info.setText(
            f"Plage {self._schedule.cidr} · prochain scan vers {self._next_scan_at:%H:%M} "
            "(tant que l'application est ouverte)")

    def run_scheduled_scan(self) -> None:
        """Déclenché par la minuterie. Les règles de scan sont REVÉRIFIÉES à chaque fois : si le PC
        a changé de réseau (portable emporté ailleurs), le scan est ignoré plutôt que de viser
        un réseau qui n'est plus le réseau local autorisé."""
        schedule = self._schedule
        self._next_scan_at = datetime.now() + timedelta(minutes=schedule.interval_minutes)
        self._update_schedule_info()
        if not schedule.enabled or self._thread is not None:
            return  # un scan est déjà en cours : on attendra le prochain déclenchement
        try:
            interfaces = self._interfaces_provider()
        except Exception:  # noqa: BLE001
            interfaces = []
        try:
            network = policy.validate(schedule.cidr, [i.network for i in interfaces if i.is_up])
        except policy.ScanNotAllowed as exc:
            self.message.emit(f"Scan automatique ignoré : {exc}")
            return
        interface = next((i for i in interfaces if network.subnet_of(i.network)), None)
        self._launch(network, schedule.site_id, interface.name if interface else None, scheduled=True)

    # ------------------------------------------------------------------ exécution d'un scan

    def _launch(self, network, site_id: int | None, interface_name: str | None, scheduled: bool) -> None:
        self._pending = {"site_id": site_id, "interface_name": interface_name, "scheduled": scheduled}

        # Le worker est « déplacé » dans un QThread : sa méthode run() s'exécutera dans ce thread.
        self._thread = QThread(self)
        self._worker = ScanWorker(network, self._provider_factory, self._resolve_names,
                                  self._neighbors_provider)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)

        self._set_scanning(True)
        self.progress.setRange(0, network.num_addresses - 2)
        self.progress.setValue(0)
        self.status_label.setText(f"{'Scan automatique' if scheduled else 'Scan'} de {network} en cours…")
        self._thread.start()

    def shutdown(self) -> None:
        """Fermeture de l'application pendant un scan : on l'annule et on attend la fin du thread.
        Détruire un QThread encore actif ferait planter l'application."""
        self._closed = True
        self._schedule_timer.stop()
        if self._thread is not None:
            self._worker.cancel()
            self._stop_thread()

    def cancel_scan(self) -> None:
        if self._worker:
            self._worker.cancel()
            self.status_label.setText("Annulation… (les requêtes en cours se terminent)")

    def _on_progress(self, done: int, total: int) -> None:
        self.progress.setValue(done)
        self.progress.setFormat(f"{done} / {total} adresses")

    def _on_finished(self, replies: list, cancelled: bool) -> None:
        if self._closed:
            return
        worker = self._worker
        pending = self._pending
        # Retour dans le thread principal : on peut maintenant écrire en base.
        self.current_scan = self._services.discovery.record_scan(ScanRecord(
            cidr=str(worker.network), method=worker.method, started_at=worker.started_at,
            finished_at=worker.finished_at, addresses_scanned=self.progress.value(), replies=replies,
            cancelled=cancelled, site_id=pending["site_id"], interface_name=pending["interface_name"],
            scheduled=pending["scheduled"],
        ))
        self._stop_thread()
        self._load_rows()
        if pending["scheduled"]:
            new = self._services.discovery.new_device_count(self.current_scan.id)
            self.message.emit(f"Scan automatique de {worker.network} : {len(replies)} appareil(s), "
                              f"dont {new} nouveau(x)")
            if new:
                self.new_devices.emit(new)
        else:
            verb = "interrompu" if cancelled else "terminé"
            self.message.emit(f"Scan {verb} : {len(replies)} appareil(s) détecté(s) sur {worker.network}")

    def _on_failed(self, error: str) -> None:
        if self._closed:
            return
        scheduled = self._pending.get("scheduled", False)
        self._stop_thread()
        self.status_label.setText(f"Le scan a échoué : {error}")
        if scheduled:
            self.message.emit(f"Scan automatique en échec : {error}")  # pas de fenêtre bloquante
        else:
            QMessageBox.critical(self, "Échec du scan", error)

    def _stop_thread(self) -> None:
        if self._thread:
            self._thread.quit()
            self._thread.wait()
            self._thread.deleteLater()
        if self._worker:
            self._worker.deleteLater()
        self._thread = None
        self._worker = None
        self._set_scanning(False)

    def _set_scanning(self, scanning: bool) -> None:
        self.scan_button.setVisible(not scanning)
        self.cancel_button.setVisible(scanning)
        self.progress.setVisible(scanning)
        for widget in (self.interface_choice, self.range_edit, self.site_choice, self.import_button):
            widget.setEnabled(not scanning)
        if not scanning:
            self._update_range_info()

    # ------------------------------------------------------------------ résultats

    def _load_rows(self) -> None:
        scan = self.current_scan
        self._all_rows = self._services.discovery.rows(scan.id) if scan else []
        if scan:
            site = f" · site {scan.site_name}" if scan.site_name else " · aucun site (rapprochement par IP global)"
            state = " (interrompu)" if scan.status == "CANCELLED" else ""
            state += " (automatique)" if scan.origin == "SCHEDULED" else ""
            self.status_label.setText(
                f"Scan du {format_datetime(scan.started_at)} sur {scan.cidr}{state} : {scan.hosts_found} appareil(s) "
                f"sur {scan.addresses_scanned} adresse(s) · {scan.method}{site}")
        self._apply_status_filter()

    def _apply_status_filter(self, *args) -> None:
        wanted = combo.value(self.status_filter)
        rows = [r for r in self._all_rows if wanted is None or r.status == wanted]
        self.model.set_rows(rows)
        self.table.resizeColumnsToContents()
        counts = {}
        for row in self._all_rows:
            counts[row.status] = counts.get(row.status, 0) + 1
        if self._all_rows:
            self.summary.setText("   ".join(f"{status.label} : {counts[status]}" for status in MatchStatus
                                           if counts.get(status)))
        else:
            self.summary.setText("Aucun résultat pour l'instant : lancez un scan.")
        self._update_buttons()

    def selected_rows(self) -> list[DiscoveryRow]:
        indexes = self.table.selectionModel().selectedRows()
        return [self.model.row_object(self.proxy.mapToSource(index).row()) for index in indexes]

    def select_new(self) -> None:
        self.table.clearSelection()
        mode = self.table.selectionMode()
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        for proxy_row in range(self.proxy.rowCount()):
            row = self.model.row_object(self.proxy.mapToSource(self.proxy.index(proxy_row, 0)).row())
            if row.status == MatchStatus.NEW and not row.imported:
                self.table.selectRow(proxy_row)
        self.table.setSelectionMode(mode)

    def _update_buttons(self, *args) -> None:
        rows = self.selected_rows()
        self.import_button.setEnabled(self._thread is None and any(r.actionable for r in rows))
        self.sheet_button.setEnabled(len(rows) == 1 and rows[0].equipment_id is not None)
        self.select_new_button.setEnabled(any(r.status == MatchStatus.NEW and not r.imported for r in self._all_rows))

    def import_selection(self) -> None:
        rows = [r for r in self.selected_rows() if r.actionable]
        if not rows:
            return
        dialog = ImportDialog(self._services, rows, self.current_scan.site_id if self.current_scan else None, self)
        dialog.exec()
        if dialog.done_count:
            self.message.emit(f"{dialog.done_count} action(s) appliquée(s) dans l'inventaire")
        self._load_rows()

    def open_sheet(self, *args) -> None:
        rows = self.selected_rows()
        if len(rows) != 1 or rows[0].equipment_id is None:
            return
        EquipmentSheet(self._services, rows[0].equipment_id, self).exec()
        self._load_rows()
