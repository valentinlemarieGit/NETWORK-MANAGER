from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from ipaddress import IPv4Address

from network_manager.domain.models import MatchStatus, Scan

_SELECT_SCAN = """
SELECT sc.*, s.name AS site_name
FROM scan sc
LEFT JOIN site s ON s.id = sc.site_id
"""


@dataclass
class StoredResult:
    """Un appareil détecté, tel qu'enregistré lors du scan."""

    id: int | None
    scan_id: int | None
    ip_address: str
    mac_address: str
    detected_at: str
    vendor: str | None = None
    hostname: str | None = None
    match_status: MatchStatus = MatchStatus.NEW
    matched_equipment_id: int | None = None
    imported: bool = False
    ipv6: list[str] = field(default_factory=list)

    @property
    def ip_num(self) -> int:
        return int(IPv4Address(self.ip_address))


def _to_scan(row: sqlite3.Row) -> Scan:
    return Scan(
        id=row["id"],
        cidr=row["cidr"],
        method=row["method"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        status=row["status"],
        addresses_scanned=row["addresses_scanned"],
        hosts_found=row["hosts_found"],
        site_id=row["site_id"],
        site_name=row["site_name"],
        interface_name=row["interface_name"],
        origin=row["origin"],
    )


def _to_result(row: sqlite3.Row) -> StoredResult:
    return StoredResult(
        id=row["id"],
        scan_id=row["scan_id"],
        ip_address=row["ip_address"],
        mac_address=row["mac_address"],
        detected_at=row["detected_at"],
        vendor=row["vendor"],
        hostname=row["hostname"],
        match_status=MatchStatus(row["match_status"]),
        matched_equipment_id=row["matched_equipment_id"],
        imported=bool(row["imported"]),
        ipv6=(row["ipv6"] or "").split(),
    )


class ScanRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def insert_scan(self, scan: Scan) -> int:
        cursor = self._conn.execute(
            """INSERT INTO scan (site_id, cidr, interface_name, method, started_at, finished_at,
                                status, addresses_scanned, hosts_found, origin)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (scan.site_id, scan.cidr, scan.interface_name, scan.method, scan.started_at, scan.finished_at,
             scan.status, scan.addresses_scanned, scan.hosts_found, scan.origin),
        )
        return cursor.lastrowid

    def insert_result(self, result: StoredResult) -> int:
        cursor = self._conn.execute(
            """INSERT INTO scan_result (scan_id, ip_address, ip_num, mac_address, vendor, hostname,
                                       detected_at, match_status, matched_equipment_id, ipv6)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (result.scan_id, result.ip_address, result.ip_num, result.mac_address, result.vendor,
             result.hostname, result.detected_at, result.match_status.value, result.matched_equipment_id,
             " ".join(result.ipv6) or None),
        )
        return cursor.lastrowid

    def get_scan(self, scan_id: int) -> Scan | None:
        row = self._conn.execute(_SELECT_SCAN + " WHERE sc.id = ?", (scan_id,)).fetchone()
        return _to_scan(row) if row else None

    def latest_scan(self) -> Scan | None:
        row = self._conn.execute(_SELECT_SCAN + " ORDER BY sc.started_at DESC, sc.id DESC LIMIT 1").fetchone()
        return _to_scan(row) if row else None

    def list_scans(self, limit: int = 50) -> list[Scan]:
        rows = self._conn.execute(_SELECT_SCAN + " ORDER BY sc.started_at DESC, sc.id DESC LIMIT ?", (limit,))
        return [_to_scan(row) for row in rows.fetchall()]

    def results(self, scan_id: int) -> list[StoredResult]:
        rows = self._conn.execute("SELECT * FROM scan_result WHERE scan_id = ? ORDER BY ip_num", (scan_id,))
        return [_to_result(row) for row in rows.fetchall()]

    def get_result(self, result_id: int) -> StoredResult | None:
        row = self._conn.execute("SELECT * FROM scan_result WHERE id = ?", (result_id,)).fetchone()
        return _to_result(row) if row else None

    def mark_imported(self, result_id: int, equipment_id: int) -> None:
        self._conn.execute(
            "UPDATE scan_result SET imported = 1, matched_equipment_id = ? WHERE id = ?",
            (equipment_id, result_id),
        )
