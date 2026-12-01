from __future__ import annotations

import sqlite3

from network_manager.domain.models import Vlan
from network_manager.repositories import NOW_SQL

_SELECT = """
SELECT v.*,
       s.name AS site_name,
       (SELECT count(*) FROM network n WHERE n.vlan_id = v.id) AS network_count
FROM vlan v
JOIN site s ON s.id = v.site_id
"""


def _to_vlan(row: sqlite3.Row) -> Vlan:
    return Vlan(
        id=row["id"],
        site_id=row["site_id"],
        vlan_number=row["vlan_number"],
        name=row["name"],
        usage=row["usage"],
        description=row["description"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        site_name=row["site_name"],
        network_count=row["network_count"],
    )


class VlanRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def list(self, site_id: int | None = None) -> list[Vlan]:
        rows = self._conn.execute(
            _SELECT + " WHERE (? IS NULL OR v.site_id = ?) ORDER BY s.name COLLATE NOCASE, v.vlan_number",
            (site_id, site_id),
        ).fetchall()
        return [_to_vlan(row) for row in rows]

    def get(self, vlan_id: int) -> Vlan | None:
        row = self._conn.execute(_SELECT + " WHERE v.id = ?", (vlan_id,)).fetchone()
        return _to_vlan(row) if row else None

    def number_exists(self, site_id: int, vlan_number: int, exclude_id: int | None = None) -> bool:
        sql = "SELECT 1 FROM vlan WHERE site_id = ? AND vlan_number = ? AND id IS NOT ?"
        return self._conn.execute(sql, (site_id, vlan_number, exclude_id)).fetchone() is not None

    def insert(self, vlan: Vlan) -> int:
        cursor = self._conn.execute(
            "INSERT INTO vlan (site_id, vlan_number, name, usage, description) VALUES (?, ?, ?, ?, ?)",
            (vlan.site_id, vlan.vlan_number, vlan.name, vlan.usage, vlan.description),
        )
        return cursor.lastrowid

    def update(self, vlan: Vlan) -> None:
        self._conn.execute(
            f"""UPDATE vlan
                SET site_id = ?, vlan_number = ?, name = ?, usage = ?, description = ?, updated_at = {NOW_SQL}
                WHERE id = ?""",
            (vlan.site_id, vlan.vlan_number, vlan.name, vlan.usage, vlan.description, vlan.id),
        )

    def delete(self, vlan_id: int) -> None:
        self._conn.execute("DELETE FROM vlan WHERE id = ?", (vlan_id,))
