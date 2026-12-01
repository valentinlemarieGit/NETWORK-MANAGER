"""Indicateurs du tableau de bord, calculés à partir de la base."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from network_manager.domain.models import EquipmentType, Scan
from network_manager.repositories.scan_repository import ScanRepository
from network_manager.repositories.stats_repository import StatsRepository

MAX_CATEGORIES = 8
"""Au-delà, les plus petites catégories sont regroupées dans « Autres » (un graphique
à barres reste lisible avec une dizaine de barres au plus)."""


@dataclass
class LastScanSummary:
    scan: Scan
    detected: int
    known: int
    """Détectés et déjà présents dans l'inventaire au moment du scan."""
    unknown: int
    """Détectés, absents de l'inventaire et pas encore importés."""
    conflicts: int


@dataclass
class Dashboard:
    sites: int
    networks: int
    vlans: int
    equipment: int
    to_identify: int
    last_scan: LastScanSummary | None
    by_site: list[tuple[str, int]] = field(default_factory=list)
    by_type: list[tuple[str, int]] = field(default_factory=list)
    by_vlan: list[tuple[str, int]] = field(default_factory=list)
    by_network: list[tuple[str, int]] = field(default_factory=list)
    scan_history: list[tuple[str, int, int]] = field(default_factory=list)


def top_categories(pairs: list[tuple[str, int]], limit: int = MAX_CATEGORIES) -> list[tuple[str, int]]:
    """Garde les plus grandes catégories et regroupe le reste dans « Autres »."""
    if len(pairs) <= limit:
        return pairs
    kept = pairs[:limit - 1]
    return kept + [(f"Autres ({len(pairs) - len(kept)})", sum(count for _, count in pairs[limit - 1:]))]


class StatsService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._stats = StatsRepository(conn)
        self._scans = ScanRepository(conn)

    def dashboard(self, history_limit: int = 30) -> Dashboard:
        counts = self._stats.counts()
        by_type = [(EquipmentType(code).label, count) for code, count in self._stats.equipment_by_type()]
        return Dashboard(
            sites=counts["sites"],
            networks=counts["networks"],
            vlans=counts["vlans"],
            equipment=counts["equipment"],
            to_identify=counts["to_identify"],
            last_scan=self._last_scan(),
            by_site=top_categories(self._stats.equipment_by_site()),
            by_type=top_categories(by_type),
            by_vlan=top_categories(self._stats.equipment_by_vlan()),
            by_network=top_categories(self._stats.equipment_by_network()),
            scan_history=self._stats.scan_history(history_limit),
        )

    def _last_scan(self) -> LastScanSummary | None:
        scan = self._scans.latest_scan()
        if scan is None:
            return None
        by_status = self._stats.scan_status_counts(scan.id)
        known = sum(by_status.get(s, 0) for s in ("KNOWN", "IP_CHANGED", "MAC_UNKNOWN", "IMPORTED"))
        return LastScanSummary(
            scan=scan,
            detected=scan.hosts_found,
            known=known,
            unknown=by_status.get("NEW", 0),
            conflicts=by_status.get("IP_CONFLICT", 0),
        )
