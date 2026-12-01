"""Aides pour les listes déroulantes (QComboBox) qui associent un libellé à un identifiant."""

from collections.abc import Iterable
from typing import Any

from PySide6.QtWidgets import QComboBox


def fill(combo: QComboBox, items: Iterable[tuple[str, Any]], selected: Any = None) -> None:
    """Remplit la liste avec des couples (libellé, valeur) et sélectionne « selected ».

    blockSignals évite de déclencher les réactions « sélection modifiée » pendant le
    remplissage (sinon chaque ajout provoquerait un rechargement inutile).
    """
    combo.blockSignals(True)
    combo.clear()
    for label, value in items:
        combo.addItem(label, value)
    select(combo, selected)
    combo.blockSignals(False)


def select(combo: QComboBox, value: Any) -> None:
    for index in range(combo.count()):
        if combo.itemData(index) == value:
            combo.setCurrentIndex(index)
            return
    combo.setCurrentIndex(0 if combo.count() else -1)


def value(combo: QComboBox) -> Any:
    return combo.currentData()
