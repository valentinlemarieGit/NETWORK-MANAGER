"""Modèle de tableau générique (pattern Modèle / Vue de Qt).

Qt sépare les données (le modèle) de leur affichage (la vue, ici QTableView). La vue
interroge le modèle cellule par cellule via data(index, role) :
- DisplayRole : le texte à afficher ;
- SORT_ROLE   : la valeur utilisée pour trier (ex. l'entier d'une IP, pour que
                192.168.1.10 vienne après 192.168.1.9 et non après 192.168.1.1) ;
- FontRole, TextAlignmentRole : la mise en forme.
Ce modèle unique sert pour les sites, VLAN et réseaux : il suffit de décrire les colonnes.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QObject, Qt
from PySide6.QtGui import QColor, QFont, QIcon

SORT_ROLE = Qt.ItemDataRole.UserRole


@dataclass(frozen=True)
class Column:
    header: str
    value: Callable[[Any], Any]
    sort_key: Callable[[Any], Any] | None = None
    monospace: bool = False
    align_right: bool = False
    icon: Callable[[Any], QIcon | None] | None = None
    """Icône affichée devant le texte (DecorationRole)."""
    color: Callable[[Any], str | None] | None = None
    """Couleur du texte, ex. selon le statut (ForegroundRole)."""
    bold: bool = False
    empty: str = "—"
    """Texte affiché quand la valeur est vide."""


class ObjectTableModel(QAbstractTableModel):
    def __init__(self, columns: Sequence[Column], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._columns = list(columns)
        self._rows: list[Any] = []
        # Police à chasse fixe pour les adresses : les chiffres s'alignent d'une ligne à l'autre.
        self._monospace = QFont()
        self._monospace.setFamilies(["Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Menlo"])
        self._monospace.setStyleHint(QFont.StyleHint.Monospace)
        self._monospace.setPointSizeF(9.5)
        self._bold = QFont()
        self._bold.setBold(True)

    def set_rows(self, rows: Sequence[Any]) -> None:
        # beginResetModel / endResetModel préviennent la vue que tout le contenu change.
        self.beginResetModel()
        self._rows = list(rows)
        self.endResetModel()

    def row_object(self, row: int) -> Any:
        return self._rows[row]

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802 (nom imposé par Qt)
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._columns)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        obj = self._rows[index.row()]
        column = self._columns[index.column()]

        if role == Qt.ItemDataRole.DisplayRole:
            value = column.value(obj)
            return column.empty if value is None or value == "" else str(value)
        if role == SORT_ROLE:
            value = (column.sort_key or column.value)(obj)
            if value is None:
                return "" if column.sort_key is None else -1
            return value.lower() if isinstance(value, str) else value
        if role == Qt.ItemDataRole.FontRole:
            if column.monospace:
                return self._monospace
            if column.bold:
                return self._bold
            return None
        if role == Qt.ItemDataRole.DecorationRole and column.icon:
            return column.icon(obj)
        if role == Qt.ItemDataRole.ForegroundRole and column.color:
            color = column.color(obj)
            return QColor(color) if color else None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            horizontal = Qt.AlignmentFlag.AlignRight if column.align_right else Qt.AlignmentFlag.AlignLeft
            return horizontal | Qt.AlignmentFlag.AlignVCenter
        return None

    def headerData(self, section: int, orientation: Qt.Orientation,  # noqa: N802
                   role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self._columns[section].header
        return None
