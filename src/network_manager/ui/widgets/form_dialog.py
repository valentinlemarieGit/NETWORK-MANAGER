"""Fenêtre de formulaire générique : champs, messages d'erreur sous chaque champ, boutons.

Le formulaire ne valide rien lui-même : il transmet la saisie au service. Si le service
lève une ValidationError, chaque message est affiché sous le champ concerné et la fenêtre
reste ouverte. Une seule source de vérité pour les règles : le service.
"""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from network_manager.domain.errors import DomainError, ValidationError


class FormDialog(QDialog):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(540)

        self._field_errors: dict[str, QLabel] = {}
        self.general_error = QLabel(objectName="formError")
        self.general_error.setWordWrap(True)
        self.general_error.hide()

        self.form = QFormLayout()
        self.form.setVerticalSpacing(10)
        self.form.setHorizontalSpacing(16)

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
        layout.addLayout(self.form)
        layout.addWidget(buttons)

    def add_field(self, key: str, label: str, widget: QWidget, required: bool = False) -> QWidget:
        """Ajoute une ligne « libellé : champ » avec un message d'erreur caché en dessous."""
        container = QWidget()
        column = QVBoxLayout(container)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(3)
        column.addWidget(widget)
        error = QLabel(objectName="fieldError")
        error.setWordWrap(True)
        error.hide()
        column.addWidget(error)

        self._field_errors[key] = error
        self.form.addRow(f"{label} *" if required else label, container)
        return widget

    def add_row(self, widget: QWidget) -> None:
        """Ligne sans libellé (aide, aperçu de calcul…)."""
        self.form.addRow("", widget)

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
        for key, message in errors.items():
            label = self._field_errors.get(key)
            if label is None:
                unknown.append(message)
            else:
                label.setText(message)
                label.show()
        if unknown:
            self.general_error.setText("\n".join(unknown))
            self.general_error.show()
        # Les messages ajoutés changent la hauteur nécessaire : on recalcule la taille de la
        # fenêtre, sinon un message sur deux lignes chevaucherait le champ suivant.
        self.layout().activate()
        self.adjustSize()
