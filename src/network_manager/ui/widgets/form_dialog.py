"""Fenêtre de formulaire générique : champs, messages d'erreur sous chaque champ, boutons.

Le formulaire ne valide rien lui-même : il transmet la saisie au service. Si le service
lève une ValidationError, chaque message est affiché sous le champ concerné et la fenêtre
reste ouverte. Une seule source de vérité pour les règles : le service.
"""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from network_manager.domain.errors import DomainError, ValidationError


class FormDialog(QDialog):
    def __init__(self, title: str, parent: QWidget | None = None, columns: int = 1) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(540 if columns == 1 else 900)

        self._field_errors: dict[str, QLabel] = {}
        self._field_widgets: dict[str, QWidget] = {}
        self.general_error = QLabel(objectName="formError")
        self.general_error.setWordWrap(True)
        self.general_error.hide()

        # Un formulaire peut avoir plusieurs colonnes côte à côte (un QFormLayout par colonne).
        self.forms: list[QFormLayout] = []
        columns_layout = QHBoxLayout()
        columns_layout.setSpacing(28)
        for _ in range(columns):
            form = QFormLayout()
            form.setVerticalSpacing(10)
            form.setHorizontalSpacing(16)
            self.forms.append(form)
            # Un espace extensible sous chaque colonne : la plus courte reste en haut au lieu
            # de répartir ses lignes sur toute la hauteur de la plus longue.
            column_layout = QVBoxLayout()
            column_layout.addLayout(form)
            column_layout.addStretch()
            columns_layout.addLayout(column_layout, stretch=1)
        self.form = self.forms[0]

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Enregistrer")
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primaryButton")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Annuler")
        buttons.accepted.connect(self.submit)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(14)
        layout.addWidget(self.general_error)
        layout.addLayout(columns_layout)
        layout.addWidget(buttons)

    def add_field(self, key: str, label: str, widget: QWidget, required: bool = False, column: int = 0) -> QWidget:
        """Ajoute une ligne « libellé : champ » avec un message d'erreur caché en dessous."""
        container = QWidget()
        stack = QVBoxLayout(container)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(3)
        stack.addWidget(widget)
        error = QLabel(objectName="fieldError")
        error.setWordWrap(True)
        error.hide()
        stack.addWidget(error)

        self._field_errors[key] = error
        self._field_widgets[key] = widget
        self.forms[column].addRow(f"{label} *" if required else label, container)
        return widget

    def add_row(self, widget: QWidget, column: int = 0) -> None:
        """Ligne sans libellé (aide, aperçu de calcul…)."""
        self.forms[column].addRow("", widget)

    def add_section(self, title: str, column: int = 0) -> None:
        """Titre de section à l'intérieur d'une colonne."""
        self.forms[column].addRow(QLabel(title, objectName="sectionTitle"))

    def field_error(self, key: str) -> str | None:
        label = self._field_errors.get(key)
        return label.text() if label is not None and not label.isHidden() else None

    def submit(self) -> None:
        self._clear_errors()
        try:
            self.save()
        except ValidationError as exc:
            self._show_errors(exc.errors)
            return
        except DomainError as exc:
            self.general_error.setText(str(exc))
            self.general_error.show()
            return
        self.accept()

    def save(self) -> None:
        """À implémenter : construit la saisie et appelle le service (create ou update)."""
        raise NotImplementedError

    def _clear_errors(self) -> None:
        self.general_error.hide()
        for label in self._field_errors.values():
            label.hide()

    def _show_errors(self, errors: dict[str, str]) -> None:
        unknown = []
        first_widget = None
        for key, message in errors.items():
            label = self._field_errors.get(key)
            if label is None:
                unknown.append(message)
            else:
                label.setText(message)
                label.show()
                first_widget = first_widget or self._field_widgets.get(key)
        if unknown:
            self.general_error.setText("\n".join(unknown))
            self.general_error.show()
        if first_widget is not None:
            first_widget.setFocus()  # le curseur va directement sur le premier champ à corriger
        # Les messages ajoutés changent la hauteur nécessaire : on recalcule la taille de la
        # fenêtre, sinon un message sur deux lignes chevaucherait le champ suivant.
        self.layout().activate()
        self.adjustSize()
