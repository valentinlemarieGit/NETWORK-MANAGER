from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from network_manager.domain.models import Equipment, EquipmentStatus, EquipmentType, NetworkInterface
from network_manager.repositories import NOW_SQL
from network_manager.repositories.interface_repository import split_ipv6

# Liste : chaque équipement avec son interface principale (LEFT JOIN : un équipement
# sans interface apparaît quand même, avec des colonnes d'interface à NULL).
_SELECT = """
SELECT e.*,
       s.name        AS site_name,
       i.id          AS if_id,
       i.name        AS if_name,
       i.mac_address AS if_mac,
       i.ip_address  AS if_ip,
       i.network_id  AS if_network_id,
       i.vlan_id     AS if_vlan_id,
       n.cidr        AS if_network_cidr,
       n.name        AS if_network_name,
       v.vlan_number AS if_vlan_number,
       v.name        AS if_vlan_name,
       (SELECT group_concat(x.address, ' ') FROM interface_ipv6 x WHERE x.interface_id = i.id) AS if_ipv6,
       (SELECT count(*) FROM network_interface x WHERE x.equipment_id = e.id) AS interface_count
FROM equipment e
LEFT JOIN site s              ON s.id = e.site_id
LEFT JOIN network_interface i ON i.equipment_id = e.id AND i.is_primary = 1
LEFT JOIN network n           ON n.id = i.network_id
LEFT JOIN vlan v              ON v.id = i.vlan_id
"""


@dataclass
class EquipmentFilter:
    """Critères de filtrage de l'inventaire (None = pas de filtre sur ce critère)."""

    site_id: int | None = None
    network_id: int | None = None
    vlan_id: int | None = None
    type: EquipmentType | None = None
    status: EquipmentStatus | None = None


def _to_equipment(row: sqlite3.Row) -> Equipment:
    primary = None
    if row["if_id"] is not None:
        primary = NetworkInterface(
            id=row["if_id"],
            equipment_id=row["id"],
            name=row["if_name"],
            mac_address=row["if_mac"],
            ip_address=row["if_ip"],
            network_id=row["if_network_id"],
            vlan_id=row["if_vlan_id"],
            is_primary=True,
            equipment_name=row["name"],
            network_cidr=row["if_network_cidr"],
            network_name=row["if_network_name"],
            vlan_number=row["if_vlan_number"],
            vlan_name=row["if_vlan_name"],
            ipv6_addresses=split_ipv6(row["if_ipv6"]),
        )
    return Equipment(
        id=row["id"],
        name=row["name"],
        type=EquipmentType(row["type"]),
        status=EquipmentStatus(row["status"]),
        manufacturer=row["manufacturer"],
        model=row["model"],
        serial_number=row["serial_number"],
        site_id=row["site_id"],
        location=row["location"],
        description=row["description"],
        comments=row["comments"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        last_seen_at=row["last_seen_at"],
        site_name=row["site_name"],
        primary_interface=primary,
        interface_count=row["interface_count"],
    )


class EquipmentRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def list(self, criteria: EquipmentFilter | None = None) -> list[Equipment]:
        c = criteria or EquipmentFilter()
        # Le filtre réseau / VLAN porte sur TOUTES les interfaces (EXISTS), pas seulement la principale.
        sql = _SELECT + """
            WHERE (:site_id IS NULL OR e.site_id = :site_id)
              AND (:type IS NULL OR e.type = :type)
              AND (:status IS NULL OR e.status = :status)
              AND (:network_id IS NULL OR EXISTS (SELECT 1 FROM network_interface x
                                                  WHERE x.equipment_id = e.id AND x.network_id = :network_id))
              AND (:vlan_id IS NULL OR EXISTS (SELECT 1 FROM network_interface x
                                               WHERE x.equipment_id = e.id AND x.vlan_id = :vlan_id))
            ORDER BY e.name COLLATE NOCASE
        """
        params = {
            "site_id": c.site_id,
            # str() : accepte un membre d'énumération comme une simple chaîne « SERVER ».
            "type": str(c.type) if c.type else None,
            "status": str(c.status) if c.status else None,
            "network_id": c.network_id,
            "vlan_id": c.vlan_id,
        }
        return [_to_equipment(row) for row in self._conn.execute(sql, params).fetchall()]

    def get(self, equipment_id: int) -> Equipment | None:
        row = self._conn.execute(_SELECT + " WHERE e.id = ?", (equipment_id,)).fetchone()
        return _to_equipment(row) if row else None

    def find_by_serial(self, serial: str, exclude_id: int | None = None) -> Equipment | None:
        row = self._conn.execute(
            _SELECT + " WHERE e.serial_number = ? COLLATE NOCASE AND e.id IS NOT ?", (serial, exclude_id)
        ).fetchone()
        return _to_equipment(row) if row else None

    def insert(self, equipment: Equipment) -> int:
        cursor = self._conn.execute(
            """INSERT INTO equipment (name, type, status, manufacturer, model, serial_number,
                                     site_id, location, description, comments)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            self._values(equipment),
        )
        return cursor.lastrowid

    def update(self, equipment: Equipment) -> None:
        self._conn.execute(
            f"""UPDATE equipment
                SET name = ?, type = ?, status = ?, manufacturer = ?, model = ?, serial_number = ?,
                    site_id = ?, location = ?, description = ?, comments = ?, updated_at = {NOW_SQL}
                WHERE id = ?""",
            (*self._values(equipment), equipment.id),
        )

    def delete(self, equipment_id: int) -> None:
        self._conn.execute("DELETE FROM equipment WHERE id = ?", (equipment_id,))

    def mark_seen(self, equipment_id: int, seen_at: str) -> None:
        """Date de dernière détection : on ne garde que la plus récente."""
        self._conn.execute(
            "UPDATE equipment SET last_seen_at = ? WHERE id = ? AND (last_seen_at IS NULL OR last_seen_at < ?)",
            (seen_at, equipment_id, seen_at),
        )

    @staticmethod
    def _values(e: Equipment) -> tuple:
        return (e.name, e.type.value, e.status.value, e.manufacturer, e.model, e.serial_number,
                e.site_id, e.location, e.description, e.comments)
