"""Lecture des données nécessaires à la cartographie, en une requête par site."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class MapRow:
    """Une ligne = un équipement + une de ses interfaces (ou aucune interface)."""

    equipment_id: int
    equipment_name: str
    equipment_type: str
    equipment_status: str
    interface_id: int | None
    ip_address: str | None
    is_primary: bool
    network_id: int | None
    vlan_id: int | None


class MappingRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def rows_for_site(self, site_id: int) -> list[MapRow]:
        """Équipements du site et interfaces situées dans un réseau du site.

        Un équipement sans site mais dont une interface est dans un réseau du site
        apparaît aussi : il fait bien partie de ce réseau.
        """
        rows = self._conn.execute(
            """
            SELECT e.id AS equipment_id, e.name AS equipment_name, e.type AS equipment_type,
                   e.status AS equipment_status, i.id AS interface_id, i.ip_address, i.ip_num,
                   COALESCE(i.is_primary, 0) AS is_primary, i.network_id, i.vlan_id
            FROM equipment e
            LEFT JOIN network_interface i ON i.equipment_id = e.id
            LEFT JOIN network n           ON n.id = i.network_id
            WHERE e.site_id = :site_id OR n.site_id = :site_id
            ORDER BY i.ip_num IS NULL, i.ip_num, e.name COLLATE NOCASE
            """,
            {"site_id": site_id},
        ).fetchall()
        return [
            MapRow(
                equipment_id=row["equipment_id"],
                equipment_name=row["equipment_name"],
                equipment_type=row["equipment_type"],
                equipment_status=row["equipment_status"],
                interface_id=row["interface_id"],
                ip_address=row["ip_address"],
                is_primary=bool(row["is_primary"]),
                network_id=row["network_id"],
                vlan_id=row["vlan_id"],
            )
            for row in rows
        ]

    def equipment_without_site(self) -> int:
        return self._conn.execute("SELECT count(*) FROM equipment WHERE site_id IS NULL").fetchone()[0]
