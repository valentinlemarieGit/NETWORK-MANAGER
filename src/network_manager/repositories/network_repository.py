# Annotations évaluées plus tard : sans cela, « list[...] » écrit dans la classe désignerait
# la méthode list() définie plus haut, et non le type list.
from __future__ import annotations

import sqlite3

from network_manager.domain.models import Network
from network_manager.repositories import NOW_SQL

_SELECT = """
SELECT n.*,
       s.name        AS site_name,
       v.vlan_number AS vlan_number,
       v.name        AS vlan_name,
       p.cidr        AS parent_cidr,
       (SELECT count(*) FROM network c WHERE c.parent_id = n.id) AS child_count,
       (SELECT count(*) FROM network_interface i WHERE i.network_id = n.id) AS interface_count
FROM network n
JOIN site s           ON s.id = n.site_id
LEFT JOIN vlan v      ON v.id = n.vlan_id
LEFT JOIN network p   ON p.id = n.parent_id
"""


def _to_network(row: sqlite3.Row) -> Network:
    dns = row["dns_servers"]
    return Network(
        id=row["id"],
        site_id=row["site_id"],
        name=row["name"],
        cidr=row["cidr"],
        vlan_id=row["vlan_id"],
        parent_id=row["parent_id"],
        gateway=row["gateway"],
        dns_servers=[part.strip() for part in dns.split(",")] if dns else [],
        description=row["description"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        site_name=row["site_name"],
        vlan_number=row["vlan_number"],
        vlan_name=row["vlan_name"],
        parent_cidr=row["parent_cidr"],
        child_count=row["child_count"],
        interface_count=row["interface_count"],
    )


def _range_columns(network: Network) -> tuple[int, int, int]:
    """Plage d'adresses en entiers : 192.168.1.0/24 -> (3232235776, 3232236031, 24)."""
    net = network.ip_network
    return int(net.network_address), int(net.broadcast_address), net.prefixlen


class NetworkRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def list(self, site_id: int | None = None) -> list[Network]:
        rows = self._conn.execute(
            _SELECT
            + " WHERE (? IS NULL OR n.site_id = ?)"
            + " ORDER BY s.name COLLATE NOCASE, n.start_ip, n.prefix_length",
            (site_id, site_id),
        ).fetchall()
        return [_to_network(row) for row in rows]

    def get(self, network_id: int) -> Network | None:
        row = self._conn.execute(_SELECT + " WHERE n.id = ?", (network_id,)).fetchone()
        return _to_network(row) if row else None

    def find_containing(self, ip_num: int, site_id: int | None = None) -> list[Network]:
        """Réseaux dont la plage contient l'adresse, du plus précis (/24) au plus large (/16).

        C'est ici que le stockage en entiers prend tout son sens : une simple comparaison,
        accélérée par l'index (site_id, start_ip, end_ip).
        """
        rows = self._conn.execute(
            _SELECT
            + " WHERE ? BETWEEN n.start_ip AND n.end_ip AND (? IS NULL OR n.site_id = ?)"
            + " ORDER BY n.prefix_length DESC",
            (ip_num, site_id, site_id),
        ).fetchall()
        return [_to_network(row) for row in rows]

    def insert(self, network: Network) -> int:
        start_ip, end_ip, prefix = _range_columns(network)
        cursor = self._conn.execute(
            """INSERT INTO network (site_id, vlan_id, parent_id, name, cidr, start_ip, end_ip,
                                   prefix_length, gateway, dns_servers, description)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (network.site_id, network.vlan_id, network.parent_id, network.name, network.cidr,
             start_ip, end_ip, prefix, network.gateway, ", ".join(network.dns_servers) or None,
             network.description),
        )
        return cursor.lastrowid

    def update(self, network: Network) -> None:
        start_ip, end_ip, prefix = _range_columns(network)
        self._conn.execute(
            f"""UPDATE network
                SET site_id = ?, vlan_id = ?, parent_id = ?, name = ?, cidr = ?, start_ip = ?,
                    end_ip = ?, prefix_length = ?, gateway = ?, dns_servers = ?, description = ?,
                    updated_at = {NOW_SQL}
                WHERE id = ?""",
            (network.site_id, network.vlan_id, network.parent_id, network.name, network.cidr,
             start_ip, end_ip, prefix, network.gateway, ", ".join(network.dns_servers) or None,
             network.description, network.id),
        )

    def delete(self, network_id: int) -> None:
        self._conn.execute("DELETE FROM network WHERE id = ?", (network_id,))
