"""Fenêtre principale : barre latérale de navigation, en-tête et zone de pages."""

from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from network_manager import APP_NAME, __version__
from network_manager.ui import icons, theme
from network_manager.ui.navigation import NAV_ITEMS
from network_manager.ui.pages.placeholder_page import PlaceholderPage


class MainWindow(QMainWindow):
    """Structure :

    ┌──────────┬──────────────────────────────┐
    │ sidebar  │ header (titre de la page)    │
    │ (liste)  ├──────────────────────────────┤
    │          │ pages (QStackedWidget)       │
    ├──────────┴──────────────────────────────┤
    │ barre d'état : chemin de la base        │
    └─────────────────────────────────────────┘

    QStackedWidget empile toutes les pages et n'en montre qu'une : changer de page
    revient à changer l'index affiché, sans recréer les widgets (l'état est conservé).
    """

    def __init__(self, database_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 800)
        self.setMinimumSize(960, 600)

        self.navigation = self._build_navigation()
        self.page_title = QLabel(objectName="pageTitle")
        self.pages = QStackedWidget()
        for item in NAV_ITEMS:
            self.pages.addWidget(PlaceholderPage(item))

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())
        layout.addWidget(self._build_content(), stretch=1)
        self.setCentralWidget(central)

        self.statusBar().addWidget(QLabel(f"Base de données : {database_path}"))
        self.statusBar().addPermanentWidget(QLabel(f"v{__version__}"))

        # Signal/slot : quand la ligne sélectionnée change, Qt appelle _show_page.
        self.navigation.currentRowChanged.connect(self._show_page)
        self.navigation.setCurrentRow(0)

    # ------------------------------------------------------------------ construction

    def _build_navigation(self) -> QListWidget:
        navigation = QListWidget(objectName="navigation")
        navigation.setIconSize(QSize(18, 18))
        for item in NAV_ITEMS:
            row = QListWidgetItem(icons.icon(item.icon), item.label)
            row.setSizeHint(QSize(0, 38))
            navigation.addItem(row)
        return navigation

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame(objectName="sidebar")
        sidebar.setFixedWidth(230)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 16, 12, 12)

        brand = QLabel(f"  {APP_NAME}", objectName="brand")
        brand_icon = QLabel()
        brand_icon.setPixmap(icons.pixmap("network", theme.ACCENT, 22))
        brand_row = QHBoxLayout()
        brand_row.addWidget(brand_icon)
        brand_row.addWidget(brand, stretch=1)

        layout.addLayout(brand_row)
        layout.addWidget(self.navigation, stretch=1)
        return sidebar

    def _build_content(self) -> QWidget:
        header = QFrame(objectName="header")
        header.setFixedHeight(56)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 0, 24, 0)
        header_layout.addWidget(self.page_title)

        content = QWidget(objectName="content")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addWidget(self.pages, stretch=1)
        return content

    # ------------------------------------------------------------------ comportement

    def _show_page(self, index: int) -> None:
        if index < 0:
            return
        self.pages.setCurrentIndex(index)
        self.page_title.setText(NAV_ITEMS[index].label)
