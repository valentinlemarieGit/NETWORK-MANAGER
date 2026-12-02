"""Interrogation SNMP des équipements dans un thread séparé (l'interface reste réactive).

Chaque équipement peut mettre quelques secondes à répondre, ou ne jamais répondre (délai
dépassé). Le worker ne touche pas à la base : il transmet chaque rapport LLDP à l'interface,
qui l'enregistre dans le thread principal (la connexion SQLite appartient à ce thread).
"""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from network_manager.discovery.lldp import SnmpClient, SnmpError, read_lldp
from network_manager.services.topology_service import SnmpTarget


class LldpWorker(QObject):
    answered = Signal(int, object)  # id de l'équipement, LldpReport
    failed = Signal(int, str)       # id de l'équipement, message d'erreur
    progress = Signal(int, int)     # équipements traités, total
    finished = Signal(bool)         # annulé ?

    def __init__(self, targets: list[SnmpTarget], community: str,
                 client_factory: Callable[[], SnmpClient]) -> None:
        super().__init__()
        self._targets = targets
        self._community = community
        self._client_factory = client_factory
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        client = self._client_factory()
        for done, target in enumerate(self._targets, start=1):
            if self._cancel.is_set():
                break
            try:
                self.answered.emit(target.equipment_id, read_lldp(client, target.ip_address, self._community))
            except SnmpError as exc:
                self.failed.emit(target.equipment_id, str(exc))
            except Exception as exc:  # noqa: BLE001 — une réponse inattendue ne doit pas arrêter les autres
                self.failed.emit(target.equipment_id, f"réponse illisible ({exc})")
            self.progress.emit(done, len(self._targets))
        self.finished.emit(self._cancel.is_set())
