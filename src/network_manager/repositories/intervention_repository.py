from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from network_manager.domain.models import EquipmentType, Intervention, InterventionResult, InterventionType
from network_manager.repositories import NOW_SQL

_SELECT = """
SELECT iv.*, e.name AS equipment_name, e.type AS equipment_type, s.name AS site_name
FROM intervention iv
JOIN equipment e ON e.id = iv.equipment_id
LEFT JOIN site s ON s.id = e.site_id
"""


@dataclass
class InterventionFilter:
    equipment_id: int | None = None
    site_id: int | None = None
    type: InterventionType | None = None
    result: InterventionResult | None = None


def _to_intervention(row: sqlite3.Row) -> Intervention:
    return Intervention(
        id=row["id"],
        equipment_id=row["equipment_id"],
        performed_on=row["performed_on"],
        type=InterventionType(row["type"]),
        description=row["description"],
        result=InterventionResult(row["result"]),
        technician=row["technician"],
        comments=row["comments"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        equipment_name=row["equipment_name"],
        equipment_type=EquipmentType(row["equipment_type"]),
        site_name=row["site_name"],
    )


class InterventionRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def list(self, criteria: InterventionFilter | None = None) -> list[Intervention]:
        c = criteria or InterventionFilter()
        rows = self._conn.execute(
            _SELECT + """
            WHERE (:equipment_id IS NULL OR iv.equipment_id = :equipment_id)
              AND (:site_id IS NULL OR e.site_id = :site_id)
              AND (:type IS NULL OR iv.type = :type)
              AND (:result IS NULL OR iv.result = :result)
            ORDER BY iv.performed_on DESC, iv.id DESC
            """,
            {"equipment_id": c.equipment_id, "site_id": c.site_id,
             "type": str(c.type) if c.type else None, "result": str(c.result) if c.result else None},
        ).fetchall()
        return [_to_intervention(row) for row in rows]

    def get(self, intervention_id: int) -> Intervention | None:
        row = self._conn.execute(_SELECT + " WHERE iv.id = ?", (intervention_id,)).fetchone()
        return _to_intervention(row) if row else None

    def exists(self, i: Intervention) -> bool:
        row = self._conn.execute(
            """SELECT 1 FROM intervention
               WHERE equipment_id = ? AND performed_on = ? AND type = ? AND description = ?""",
            (i.equipment_id, i.performed_on, i.type.value, i.description),
        ).fetchone()
        return row is not None

    def technicians(self) -> list[str]:
        """Noms déjà saisis, pour l'autocomplétion du formulaire."""
        rows = self._conn.execute(
            "SELECT DISTINCT technician FROM intervention WHERE technician IS NOT NULL ORDER BY technician COLLATE NOCASE"
        ).fetchall()
        return [row[0] for row in rows]

    def insert(self, i: Intervention) -> int:
        cursor = self._conn.execute(
            """INSERT INTO intervention (equipment_id, performed_on, type, description, technician, result, comments)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (i.equipment_id, i.performed_on, i.type.value, i.description, i.technician, i.result.value, i.comments),
        )
        return cursor.lastrowid

    def update(self, i: Intervention) -> None:
        self._conn.execute(
            f"""UPDATE intervention
                SET equipment_id = ?, performed_on = ?, type = ?, description = ?, technician = ?,
                    result = ?, comments = ?, updated_at = {NOW_SQL}
                WHERE id = ?""",
            (i.equipment_id, i.performed_on, i.type.value, i.description, i.technician, i.result.value,
             i.comments, i.id),
        )

    def delete(self, intervention_id: int) -> None:
        self._conn.execute("DELETE FROM intervention WHERE id = ?", (intervention_id,))
