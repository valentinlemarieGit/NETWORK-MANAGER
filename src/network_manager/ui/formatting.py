"""Mise en forme des valeurs pour l'affichage."""

from datetime import datetime


def format_datetime(value: str | None) -> str:
    """« 2026-12-01T10:10:31Z » (UTC, tel qu'enregistré) -> « 01/12/2026 11:10 » (heure locale)."""
    if not value:
        return "—"
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    return moment.astimezone().strftime("%d/%m/%Y %H:%M")


def format_size(size: int) -> str:
    return f"{size / 1024:.0f} Ko" if size < 1024 * 1024 else f"{size / 1024 / 1024:.1f} Mo"
