import sqlite3

from network_manager.domain.models import Site
from network_manager.repositories import NOW_SQL

_SELECT = """
SELECT s.*,
       (SELECT count(*) FROM network n WHERE n.site_id = s.id) AS network_count,
       (SELECT count(*) FROM vlan v WHERE v.site_id = s.id)    AS vlan_count,
       (SELECT count(*) FROM equipment e WHERE e.site_id = s.id) AS equipment_count
FROM site s
"""


def _to_site(row: sqlite3.Row) -> Site:
    return Site(
        id=row["id"],
        code=row["code"],
        name=row["name"],
        address=row["address"],
        description=row["description"],
        notes=row["notes"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        network_count=row["network_count"],
        vlan_count=row["vlan_count"],
        equipment_count=row["equipment_count"],
    )


class SiteRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def list_all(self) -> list[Site]:
        rows = self._conn.execute(_SELECT + " ORDER BY s.name COLLATE NOCASE").fetchall()
        return [_to_site(row) for row in rows]

    def get(self, site_id: int) -> Site | None:
        row = self._conn.execute(_SELECT + " WHERE s.id = ?", (site_id,)).fetchone()
        return _to_site(row) if row else None

    def code_exists(self, code: str, exclude_id: int | None = None) -> bool:
        # « id IS NOT ? » avec None devient « id IS NOT NULL » : toutes les lignes sont comparées.
        sql = "SELECT 1 FROM site WHERE code = ? AND id IS NOT ?"
        return self._conn.execute(sql, (code, exclude_id)).fetchone() is not None

    def name_exists(self, name: str, exclude_id: int | None = None) -> bool:
        sql = "SELECT 1 FROM site WHERE name = ? COLLATE NOCASE AND id IS NOT ?"
        return self._conn.execute(sql, (name, exclude_id)).fetchone() is not None

    def insert(self, site: Site) -> int:
        cursor = self._conn.execute(
            "INSERT INTO site (code, name, address, description, notes) VALUES (?, ?, ?, ?, ?)",
            (site.code, site.name, site.address, site.description, site.notes),
        )
        return cursor.lastrowid

    def update(self, site: Site) -> None:
        self._conn.execute(
            f"""UPDATE site
                SET code = ?, name = ?, address = ?, description = ?, notes = ?, updated_at = {NOW_SQL}
                WHERE id = ?""",
            (site.code, site.name, site.address, site.description, site.notes, site.id),
        )

    def delete(self, site_id: int) -> None:
        self._conn.execute("DELETE FROM site WHERE id = ?", (site_id,))
