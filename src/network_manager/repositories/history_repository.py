from __future__ import annotations

import sqlite3

from network_manager.domain.models import ChangeSource, HistoryEntry


class HistoryRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def insert(self, equipment_id: int, field: str, old_value: str | None, new_value: str | None,
               source: ChangeSource) -> None:
        self._conn.execute(
            "INSERT INTO equipment_history (equipment_id, field, old_value, new_value, source) VALUES (?, ?, ?, ?, ?)",
            (equipment_id, field, old_value, new_value, source.value),
        )

    def list_for_equipment(self, equipment_id: int) -> list[HistoryEntry]:
        rows = self._conn.execute(
            "SELECT * FROM equipment_history WHERE equipment_id = ? ORDER BY changed_at DESC, id DESC",
            (equipment_id,),
        ).fetchall()
        return [
            HistoryEntry(row["id"], row["equipment_id"], row["changed_at"], row["field"], row["old_value"],
                         row["new_value"], ChangeSource(row["source"]))
            for row in rows
        ]
