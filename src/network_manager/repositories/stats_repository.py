"""Requêtes d'agrégation (COUNT, GROUP BY) pour le tableau de bord."""

from __future__ import annotations

import sqlite3


class StatsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def counts(self) -> dict[str, int]:
        """Plusieurs compteurs en une seule requête (sous-requêtes scalaires)."""
        row = self._conn.execute("""
            SELECT (SELECT count(*) FROM site)                                   AS sites,
                   (SELECT count(*) FROM network)                                AS networks,
                   (SELECT count(*) FROM vlan)                                   AS vlans,
                   (SELECT count(*) FROM equipment)                              AS equipment,
                   (SELECT count(*) FROM equipment WHERE status = 'TO_IDENTIFY') AS to_identify
        """).fetchone()
        return dict(row)

    def equipment_by_site(self) -> list[tuple[str, int]]:
        return self._pairs("""
            SELECT COALESCE(s.name, 'Sans site') AS label, count(*) AS total
            FROM equipment e LEFT JOIN site s ON s.id = e.site_id
            GROUP BY e.site_id ORDER BY total DESC, label
        """)

    def equipment_by_type(self) -> list[tuple[str, int]]:
        return self._pairs("SELECT type, count(*) AS total FROM equipment GROUP BY type ORDER BY total DESC, type")

    def equipment_by_vlan(self) -> list[tuple[str, int]]:
        """Selon l'interface principale : chaque équipement n'est compté qu'une fois."""
        return self._pairs("""
            SELECT CASE WHEN v.id IS NULL THEN 'Sans VLAN'
                        ELSE 'VLAN ' || v.vlan_number || ' – ' || v.name || ' (' || s.code || ')' END AS label,
                   count(*) AS total
            FROM equipment e
            LEFT JOIN network_interface i ON i.equipment_id = e.id AND i.is_primary = 1
            LEFT JOIN vlan v ON v.id = i.vlan_id
            LEFT JOIN site s ON s.id = v.site_id
            GROUP BY v.id ORDER BY total DESC, label
        """)

    def equipment_by_network(self) -> list[tuple[str, int]]:
        return self._pairs("""
            SELECT CASE WHEN n.id IS NULL THEN 'Sans réseau'
                        ELSE n.cidr || ' (' || s.code || ')' END AS label,
                   count(*) AS total
            FROM equipment e
            LEFT JOIN network_interface i ON i.equipment_id = e.id AND i.is_primary = 1
            LEFT JOIN network n ON n.id = i.network_id
            LEFT JOIN site s ON s.id = n.site_id
            GROUP BY n.id ORDER BY total DESC, label
        """)

    def scan_status_counts(self, scan_id: int) -> dict[str, int]:
        """Photographie du rapprochement au moment du scan, par statut.
        Les nouveaux appareils importés depuis sont comptés à part (IMPORTED)."""
        rows = self._conn.execute("""
            SELECT CASE WHEN imported = 1 THEN 'IMPORTED' ELSE match_status END AS status, count(*) AS total
            FROM scan_result WHERE scan_id = ? GROUP BY 1
        """, (scan_id,)).fetchall()
        return {row["status"]: row["total"] for row in rows}

    def scan_history(self, limit: int) -> list[tuple[str, int, int]]:
        """(date, appareils détectés, dont déjà inventoriés) pour les derniers scans terminés."""
        rows = self._conn.execute("""
            SELECT * FROM (
                SELECT sc.started_at,
                       sc.hosts_found,
                       (SELECT count(*) FROM scan_result r
                        WHERE r.scan_id = sc.id AND r.match_status IN ('KNOWN', 'IP_CHANGED', 'MAC_UNKNOWN')) AS known
                FROM scan sc WHERE sc.status = 'COMPLETED'
                ORDER BY sc.started_at DESC, sc.id DESC LIMIT ?
            ) ORDER BY started_at
        """, (limit,)).fetchall()
        return [(row["started_at"], row["hosts_found"], row["known"]) for row in rows]

    def _pairs(self, sql: str) -> list[tuple[str, int]]:
        return [(row[0], row[1]) for row in self._conn.execute(sql).fetchall()]
