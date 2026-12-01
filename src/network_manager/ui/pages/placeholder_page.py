"""Page temporaire affichée pour les modules pas encore développés."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from network_manager.ui import icons
from network_manager.ui.navigation import NavItem


class PlaceholderPage(QWidget):
    def __init__(self, item: NavItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        card = QFrame(objectName="card")
        # Largeur fixe : un QLabel avec retour à la ligne (setWordWrap) ne peut calculer
        # sa hauteur correctement que si la largeur de son conteneur est connue.
        card.setFixedWidth(460)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(32, 32, 32, 32)
        card_layout.setSpacing(8)

        picture = QLabel()
        picture.setPixmap(icons.pixmap("construction", "#94a3b8", 32))
        picture.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel(f"{item.label} arrive bientôt", objectName="cardTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        summary = QLabel(item.summary, objectName="muted")
        summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        summary.setWordWrap(True)

        phase = QLabel(f"Prévu en phase {item.phase}", objectName="muted")
        phase.setAlignment(Qt.AlignmentFlag.AlignCenter)

        for widget in (picture, title, summary, phase):
            card_layout.addWidget(widget)

        layout = QVBoxLayout(self)
        layout.addStretch(1)
        layout.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(2)
