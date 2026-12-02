"""Liens physiques (table physical_link)."""

from __future__ import annotations

import sqlite3

from network_manager.domain.models import PhysicalLink

_SELECT = """
SELECT l.*, a.name AS equipment_a_name, b.name AS equipment_b_name
FROM physical_link l
JOIN equipment a ON a.id = l.equipment_a_id
JOIN equipment b ON b.id = l.equipment_b_id
"""


def _to_link(row: sqlite3.Row) -> PhysicalLink:
    return PhysicalLink(
        id=row["id"], equipment_a_id=row["equipment_a_id"], port_a=row["port_a"],
        equipment_b_id=row["equipment_b_id"], port_b=row["port_b"], source=row["source"],
        first_seen_at=row["first_seen_at"], last_seen_at=row["last_seen_at"],
        equipment_a_name=row["equipment_a_name"], equipment_b_name=row["equipment_b_name"],
    )


class LinkRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def list_for_equipment(self, equipment_id: int) -> list[PhysicalLink]:
        rows = self._conn.execute(
            _SELECT + " WHERE l.equipment_a_id = :id OR l.equipment_b_id = :id ORDER BY l.id",
            {"id": equipment_id}).fetchall()
        return [_to_link(row) for row in rows]

    def list_for_site(self, site_id: int) -> list[PhysicalLink]:
        """Liens dont au moins une extrémité est rattachée au site."""
        rows = self._conn.execute(
            _SELECT + " WHERE a.site_id = :site OR b.site_id = :site ORDER BY l.id", {"site": site_id}).fetchall()
        return [_to_link(row) for row in rows]

    def upsert(self, a_id: int, port_a: str, b_id: int, port_b: str, seen_at: str) -> int:
        """Enregistre le lien, ou met à jour sa date de dernière observation s'il existe déjà."""
        row = self._conn.execute(
            """
            INSERT INTO physical_link (equipment_a_id, port_a, equipment_b_id, port_b, first_seen_at, last_seen_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (equipment_a_id, port_a, equipment_b_id, port_b)
            DO UPDATE SET last_seen_at = excluded.last_seen_at
            RETURNING id
            """, (a_id, port_a, b_id, port_b, seen_at, seen_at)).fetchone()
        return row[0]

    def delete(self, link_id: int) -> None:
        self._conn.execute("DELETE FROM physical_link WHERE id = ?", (link_id,))
