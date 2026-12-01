"""Page générique « liste + recherche + Ajouter / Modifier / Supprimer ».

Les pages Sites, VLAN et Réseaux héritent de cette classe et ne décrivent que ce qui
leur est propre (colonnes, chargement, formulaire, suppression). C'est le pattern
« Template Method » : la classe de base fixe le déroulement, les sous-classes
remplissent les étapes.
"""

import logging
from typing import Any

from PySide6.QtCore import QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from network_manager.domain.errors import DomainError
from network_manager.ui.widgets.form_dialog import FormDialog
from network_manager.ui.widgets.table_model import SORT_ROLE, Column, ObjectTableModel

log = logging.getLogger(__name__)


class CrudPage(QWidget):
    message = Signal(str)
    """Émis après une action réussie ; la fenêtre principale l'affiche dans la barre d'état."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.model = ObjectTableModel(self.columns(), self)
        # Le proxy s'intercale entre le modèle et la vue : il trie et filtre sans
        # modifier les données d'origine.
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)  # -1 : la recherche porte sur toutes les colonnes
        self.proxy.setSortRole(SORT_ROLE)

        self.search = QLineEdit(placeholderText="Rechercher…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(280)
        self.search.textChanged.connect(self.proxy.setFilterFixedString)

        self.add_button = QPushButton("Ajouter", objectName="primaryButton")
        self.edit_button = QPushButton("Modifier")
        self.delete_button = QPushButton("Supprimer", objectName="dangerButton")
        self.add_button.clicked.connect(self.add)
        self.edit_button.clicked.connect(self.edit)
        self.delete_button.clicked.connect(self.delete)

        self.extra_buttons = self.action_buttons()

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.search)
        self.add_toolbar_widgets(toolbar)
        toolbar.addStretch()
        for button in (*self.extra_buttons, self.add_button, self.edit_button, self.delete_button):
            toolbar.addWidget(button)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(-1, Qt.SortOrder.AscendingOrder)  # ordre fourni par le service
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
        self.table.doubleClicked.connect(self._on_double_click)
        self.table.selectionModel().selectionChanged.connect(self._on_selection_changed)

        self.empty_label = QLabel(objectName="emptyState")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.table)
        self.stack.addWidget(self.empty_label)

        card = QFrame(objectName="card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(12)
        card_layout.addLayout(toolbar)
        filters = self.filter_bar()
        if filters is not None:
            card_layout.addWidget(filters)
        card_layout.addWidget(self.stack)

        body = QHBoxLayout(self)
        body.setContentsMargins(24, 20, 24, 20)
        body.setSpacing(16)
        body.addWidget(card, stretch=1)
        side = self.side_panel()
        if side is not None:
            body.addWidget(side)

        self._update_buttons()

    # ------------------------------------------------------------------ à implémenter

    def columns(self) -> list[Column]:
        raise NotImplementedError

    def fetch(self) -> list[Any]:
        """Charge les objets à afficher (appel au service)."""
        raise NotImplementedError

    def create_dialog(self, obj: Any | None) -> FormDialog:
        """Formulaire de création (obj None) ou de modification."""
        raise NotImplementedError

    def delete_object(self, obj: Any) -> None:
        raise NotImplementedError

    def describe(self, obj: Any) -> str:
        """Désignation lisible, ex. « le site ALB – Site Albi »."""
        raise NotImplementedError

    def empty_text(self) -> str:
        return "Aucun élément. Cliquez sur « Ajouter » pour commencer."

    # ------------------------------------------------------------------ points d'extension

    def add_toolbar_widgets(self, toolbar: QHBoxLayout) -> None:
        """Permet d'ajouter des filtres à côté de la recherche."""

    def side_panel(self) -> QWidget | None:
        """Panneau optionnel affiché à droite du tableau."""
        return None

    def filter_bar(self) -> QWidget | None:
        """Ligne de filtres optionnelle, sous la barre d'outils."""
        return None

    def action_buttons(self) -> list[QPushButton]:
        """Boutons supplémentaires placés avant « Ajouter » (activés selon la sélection)."""
        return []

    def activate(self, obj: Any) -> None:
        """Action du double-clic : modifier par défaut (l'inventaire ouvre la fiche)."""
        self._open_dialog(obj)

    def before_refresh(self) -> None:
        """Appelé avant chaque rechargement (ex. mettre à jour la liste des sites d'un filtre)."""

    def selection_changed(self, obj: Any | None) -> None:
        """Appelé quand la ligne sélectionnée change."""

    def delete_warning(self, obj: Any) -> str:
        """Conséquences de la suppression à signaler en plus (ex. réseaux détachés)."""
        return ""

    # ------------------------------------------------------------------ comportement commun

    def showEvent(self, event) -> None:  # noqa: N802 (nom imposé par Qt)
        """Chaque fois que la page devient visible, on recharge : les données ont pu changer
        sur une autre page (ex. un site créé doit apparaître dans le filtre des réseaux)."""
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        previous = self.selected()
        self.before_refresh()
        rows = self.fetch()
        self.model.set_rows(rows)
        self.empty_label.setText(self.empty_text())
        self.stack.setCurrentWidget(self.table if rows else self.empty_label)
        self.table.resizeColumnsToContents()
        if previous is not None:
            self.select_id(previous.id)
        self._on_selection_changed()

    def selected(self) -> Any | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        return self.model.row_object(self.proxy.mapToSource(rows[0]).row())

    def select_id(self, object_id: int) -> None:
        for proxy_row in range(self.proxy.rowCount()):
            source_row = self.proxy.mapToSource(self.proxy.index(proxy_row, 0)).row()
            if self.model.row_object(source_row).id == object_id:
                self.table.selectRow(proxy_row)
                return

    def add(self) -> None:
        self._open_dialog(None)

    def edit(self) -> None:
        obj = self.selected()
        if obj is not None:
            self._open_dialog(obj)

    def delete(self) -> None:
        obj = self.selected()
        if obj is None:
            return
        text = f"Supprimer {self.describe(obj)} ?"
        warning = self.delete_warning(obj)
        if warning:
            text += f"\n\n{warning}"
        if not self.confirm(text):
            return
        try:
            self.delete_object(obj)
        except DomainError as exc:
            QMessageBox.warning(self, "Suppression impossible", str(exc))
            return
        self.refresh()
        self.message.emit(f"Supprimé : {self.describe(obj)}")

    def confirm(self, text: str) -> bool:
        """Boîte de confirmation avec des boutons explicites (plutôt que « Oui / Non »)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Confirmer la suppression")
        box.setText(text)
        box.setInformativeText("Cette action est définitive.")
        delete_button = box.addButton("Supprimer", QMessageBox.ButtonRole.DestructiveRole)
        cancel_button = box.addButton("Annuler", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel_button)
        box.exec()
        return box.clickedButton() is delete_button

    def _open_dialog(self, obj: Any | None) -> None:
        dialog = self.create_dialog(obj)
        if dialog.exec() != FormDialog.DialogCode.Accepted:
            return
        self.refresh()
        saved = getattr(dialog, "saved", None)
        if saved is not None:
            self.select_id(saved.id)
            self.message.emit(f"Enregistré : {self.describe(saved)}")

    def _on_double_click(self, *args) -> None:
        obj = self.selected()
        if obj is not None:
            self.activate(obj)

    def _on_selection_changed(self, *args) -> None:
        self._update_buttons()
        self.selection_changed(self.selected())

    def _update_buttons(self) -> None:
        has_selection = self.selected() is not None
        for button in (*self.extra_buttons, self.edit_button, self.delete_button):
            button.setEnabled(has_selection)
