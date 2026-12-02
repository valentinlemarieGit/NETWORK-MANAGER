"""Exécution du scan dans un thread séparé (QThread), sans bloquer l'interface.

Pourquoi un thread ? Un scan prend quelques secondes. S'il tournait dans le thread principal
(celui qui dessine la fenêtre), l'application serait figée pendant ce temps. Le « worker »
tourne dans un autre thread et communique avec l'interface UNIQUEMENT par des signaux Qt,
qui sont transmis de façon sûre d'un thread à l'autre.

Le worker ne touche pas à la base de données : une connexion SQLite ne doit être utilisée
que dans le thread qui l'a créée. Il renvoie les résultats bruts ; l'enregistrement se fait
ensuite dans le thread principal.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from ipaddress import IPv4Network

from PySide6.QtCore import QObject, Signal

from network_manager.discovery import arp, ndp, policy
from network_manager.discovery.arp import DiscoveryProvider


def now_utc() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class ScanWorker(QObject):
    progress = Signal(int, int)        # adresses traitées, total
    finished = Signal(object, bool)    # liste d'ArpReply, annulé ?
    failed = Signal(str)

    def __init__(self, network: IPv4Network, provider_factory: Callable[[], DiscoveryProvider],
                 resolve_names: bool = True,
                 neighbors_provider: ndp.NeighborsProvider = ndp.read_neighbors) -> None:
        super().__init__()
        self.network = network
        self._provider_factory = provider_factory
        self._neighbors_provider = neighbors_provider
        self._resolve_names = resolve_names
        self._cancel = threading.Event()
        self.started_at = ""
        self.finished_at = ""
        self.method = ""

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        self.started_at = now_utc()
        try:
            provider = self._provider_factory()
            self.method = provider.name
            replies = arp.scan(policy.hosts(self.network), provider,
                               progress=lambda done, total: self.progress.emit(done, total),
                               cancel=self._cancel, resolve_names=self._resolve_names)
        except Exception as exc:  # noqa: BLE001 — toute erreur est remontée à l'interface
            self.finished_at = now_utc()
            self.failed.emit(str(exc))
            return
        if not self._cancel.is_set():
            replies = self._add_ipv6(replies)
        self.finished_at = now_utc()
        self.finished.emit(replies, self._cancel.is_set())

    def _add_ipv6(self, replies: list[arp.ArpReply]) -> list[arp.ArpReply]:
        """Complète chaque appareil avec ses adresses IPv6 (même MAC dans la table des voisins)."""
        neighbors = ndp.by_mac(self._neighbors_provider())
        return [replace(r, ipv6=tuple(neighbors.get(r.mac_address, ()))) for r in replies]
