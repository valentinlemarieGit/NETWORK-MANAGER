"""Paramètres de l'application : simples couples clé / valeur texte."""

from __future__ import annotations

import sqlite3


class SettingRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def get(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM app_setting WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set(self, key: str, value: str) -> None:
        # « UPSERT » : insère la clé, ou met à jour sa valeur si elle existe déjà.
        self._conn.execute(
            "INSERT INTO app_setting (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def delete(self, key: str) -> None:
        self._conn.execute("DELETE FROM app_setting WHERE key = ?", (key,))
