import sqlite3

from network_manager.domain.models import NetworkInterface
from network_manager.repositories import NOW_SQL

_SELECT = """
SELECT i.*,
       e.name        AS equipment_name,
       n.cidr        AS network_cidr,
       n.name        AS network_name,
       v.vlan_number AS vlan_number,
       v.name        AS vlan_name
FROM network_interface i
JOIN equipment e    ON e.id = i.equipment_id
LEFT JOIN network n ON n.id = i.network_id
LEFT JOIN vlan v    ON v.id = i.vlan_id
"""


def to_interface(row: sqlite3.Row) -> NetworkInterface:
    return NetworkInterface(
        id=row["id"],
        equipment_id=row["equipment_id"],
        name=row["name"],
        mac_address=row["mac_address"],
        ip_address=row["ip_address"],
        network_id=row["network_id"],
        vlan_id=row["vlan_id"],
        is_primary=bool(row["is_primary"]),
        equipment_name=row["equipment_name"],
        network_cidr=row["network_cidr"],
        network_name=row["network_name"],
        vlan_number=row["vlan_number"],
        vlan_name=row["vlan_name"],
    )


class InterfaceRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def get(self, interface_id: int) -> NetworkInterface | None:
        row = self._conn.execute(_SELECT + " WHERE i.id = ?", (interface_id,)).fetchone()
        return to_interface(row) if row else None

    def list_for_equipment(self, equipment_id: int) -> list[NetworkInterface]:
        rows = self._conn.execute(
            _SELECT + " WHERE i.equipment_id = ? ORDER BY i.is_primary DESC, i.name COLLATE NOCASE",
            (equipment_id,),
        ).fetchall()
        return [to_interface(row) for row in rows]

    def list_for_network(self, network_id: int) -> list[NetworkInterface]:
        rows = self._conn.execute(_SELECT + " WHERE i.network_id = ? ORDER BY i.ip_num", (network_id,)).fetchall()
        return [to_interface(row) for row in rows]

    def list_in_range(self, start_ip: int, end_ip: int, site_id: int | None) -> list[NetworkInterface]:
        """Interfaces dont l'IP est dans la plage, pour un site donné (équipement du site ou réseau
        du site). Sans site, toutes les interfaces de la plage."""
        rows = self._conn.execute(
            _SELECT + """ WHERE i.ip_num BETWEEN :start AND :end
                          AND (:site_id IS NULL OR e.site_id = :site_id OR n.site_id = :site_id)
                          ORDER BY i.ip_num""",
            {"start": start_ip, "end": end_ip, "site_id": site_id},
        ).fetchall()
        return [to_interface(row) for row in rows]

    def find_by_mac(self, mac: str, exclude_id: int | None = None) -> NetworkInterface | None:
        row = self._conn.execute(
            _SELECT + " WHERE i.mac_address = ? AND i.id IS NOT ?", (mac, exclude_id)
        ).fetchone()
        return to_interface(row) if row else None

    def find_by_ip(self, ip_address: str) -> list[NetworkInterface]:
        rows = self._conn.execute(_SELECT + " WHERE i.ip_address = ? ORDER BY i.id", (ip_address,)).fetchall()
        return [to_interface(row) for row in rows]

    def find_by_ip_in_network(self, network_id: int, ip_num: int,
                              exclude_id: int | None = None) -> NetworkInterface | None:
        row = self._conn.execute(
            _SELECT + " WHERE i.network_id = ? AND i.ip_num = ? AND i.id IS NOT ?",
            (network_id, ip_num, exclude_id),
        ).fetchone()
        return to_interface(row) if row else None

    def insert(self, interface: NetworkInterface) -> int:
        cursor = self._conn.execute(
            """INSERT INTO network_interface
                   (equipment_id, name, mac_address, ip_address, ip_num, network_id, vlan_id, is_primary)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (interface.equipment_id, interface.name, interface.mac_address, interface.ip_address,
             interface.ip_num, interface.network_id, interface.vlan_id, int(interface.is_primary)),
        )
        return cursor.lastrowid

    def update(self, interface: NetworkInterface) -> None:
        self._conn.execute(
            f"""UPDATE network_interface
                SET name = ?, mac_address = ?, ip_address = ?, ip_num = ?, network_id = ?,
                    vlan_id = ?, is_primary = ?, updated_at = {NOW_SQL}
                WHERE id = ?""",
            (interface.name, interface.mac_address, interface.ip_address, interface.ip_num,
             interface.network_id, interface.vlan_id, int(interface.is_primary), interface.id),
        )

    def clear_primary(self, equipment_id: int) -> None:
        """Retire le statut « principale » : à faire AVANT d'en désigner une autre, sinon
        l'index unique uk_interface_primary refuserait deux interfaces principales."""
        self._conn.execute(
            "UPDATE network_interface SET is_primary = 0 WHERE equipment_id = ? AND is_primary = 1",
            (equipment_id,),
        )

    def set_primary(self, interface_id: int) -> None:
        self._conn.execute("UPDATE network_interface SET is_primary = 1 WHERE id = ?", (interface_id,))

    def delete(self, interface_id: int) -> None:
        self._conn.execute("DELETE FROM network_interface WHERE id = ?", (interface_id,))
