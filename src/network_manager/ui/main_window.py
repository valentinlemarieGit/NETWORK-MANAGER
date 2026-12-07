"""Fenêtre principale : barre latérale de navigation, en-tête et zone de pages."""

from pathlib import Path

from PySide6.QtCore import QSize, QTimer
from PySide6.QtWidgets import (
    QApplication,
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
from network_manager import demo
from network_manager.services import Services
from network_manager.ui import icons, theme
from network_manager.ui.navigation import NAV_ITEMS, NavItem
from network_manager.ui.pages.dashboard_page import DashboardPage
from network_manager.ui.pages.discovery_page import DiscoveryPage
from network_manager.ui.pages.interventions_page import InterventionsPage
from network_manager.ui.pages.inventory_page import InventoryPage
from network_manager.ui.pages.mapping_page import MappingPage
from network_manager.ui.pages.networks_page import NetworksPage
from network_manager.ui.pages.settings_page import SettingsPage
from network_manager.ui.pages.transfer_page import ImportExportPage
from network_manager.ui.pages.sites_page import SitesPage
from network_manager.ui.pages.vlans_page import VlansPage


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

    def __init__(self, database_path: Path, services: Services, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 800)
        self.setMinimumSize(1024, 640)
        self._services = services

        self.navigation = self._build_navigation()
        self.page_title = QLabel(objectName="pageTitle")
        self.pages = QStackedWidget()
        for item in NAV_ITEMS:
            self.pages.addWidget(self._create_page(item))

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())
        layout.addWidget(self._build_content(), stretch=1)
        self.setCentralWidget(central)

        self.demo_mode = demo.is_demo(services)
        if self.demo_mode:
            self.setWindowTitle(f"{APP_NAME} — DÉMONSTRATION")
            self.statusBar().addWidget(QLabel(
                "Mode démonstration : données fictives, recréées à chaque lancement. "
                "Votre base habituelle n'est pas utilisée.", objectName="warningHint"))
        else:
            self.statusBar().addWidget(QLabel(f"Base de données : {database_path}"))
        self.statusBar().addPermanentWidget(QLabel(f"v{__version__}"))

        # Signal/slot : quand la ligne sélectionnée change, Qt appelle _show_page.
        self.navigation.currentRowChanged.connect(self._show_page)
        self.navigation.setCurrentRow(0)

    # ------------------------------------------------------------------ construction

    def _create_page(self, item: NavItem) -> QWidget:
        """Associe chaque entrée du menu à sa page."""
        page_classes = {
            "dashboard": DashboardPage,
            "inventory": InventoryPage,
            "discovery": DiscoveryPage,
            "sites": SitesPage,
            "networks": NetworksPage,
            "vlans": VlansPage,
            "mapping": MappingPage,
            "interventions": InterventionsPage,
            "transfer": ImportExportPage,
            "settings": SettingsPage,
        }
        page = page_classes[item.key](self._services)
        # Signaux optionnels : message pour la barre d'état, navigation vers une autre page.
        if hasattr(page, "message"):
            page.message.connect(lambda text: self.statusBar().showMessage(text, 5000))
        if hasattr(page, "navigate"):
            page.navigate.connect(self.show_page)
        if hasattr(page, "restoring"):
            page.restoring.connect(self._stop_pages)
            # Reporté après la fin du signal : la page Paramètres va elle-même être remplacée.
            page.restored.connect(lambda text: QTimer.singleShot(0, self, lambda: self.reload_pages(text)))
        if hasattr(page, "new_devices"):
            page.new_devices.connect(lambda count, key=item.key: self.flag_page(key, count))
        return page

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

    def closeEvent(self, event) -> None:  # noqa: N802 (nom imposé par Qt)
        """Avant de fermer : chaque page qui a un travail en cours (scan) l'arrête proprement."""
        self._stop_pages()
        super().closeEvent(event)

    def _stop_pages(self) -> None:
        for index in range(self.pages.count()):
            shutdown = getattr(self.pages.widget(index), "shutdown", None)
            if shutdown:
                shutdown()

    def reload_pages(self, message: str = "") -> None:
        """Recrée toutes les pages : après une restauration, aucune ne doit garder d'anciennes données."""
        current = self.navigation.currentRow()
        while self.pages.count():
            page = self.pages.widget(0)
            self.pages.removeWidget(page)
            page.deleteLater()
        for index, item in enumerate(NAV_ITEMS):
            self.navigation.item(index).setText(item.label)  # efface un éventuel compteur
            self.pages.addWidget(self._create_page(item))
        self._show_page(current)
        if message:
            self.statusBar().showMessage(message, 10000)

    def show_page(self, key: str) -> None:
        """Affiche la page de navigation « key » (ex. depuis un bouton du tableau de bord)."""
        index = next(i for i, item in enumerate(NAV_ITEMS) if item.key == key)
        self.navigation.setCurrentRow(index)

    def flag_page(self, key: str, count: int) -> None:
        """Signale un événement sur une page qui n'est pas affichée : compteur dans le menu
        (« Network Discovery (3) ») et icône de l'application qui clignote dans la barre des tâches."""
        index = next(i for i, item in enumerate(NAV_ITEMS) if item.key == key)
        if self.navigation.currentRow() == index:
            return  # la page est déjà sous les yeux de l'utilisateur
        self.navigation.item(index).setText(f"{NAV_ITEMS[index].label} ({count})")
        QApplication.alert(self)

    def _show_page(self, index: int) -> None:
        if index < 0:
            return
        self.pages.setCurrentIndex(index)
        self.page_title.setText(NAV_ITEMS[index].label)
        self.navigation.item(index).setText(NAV_ITEMS[index].label)  # la page est vue : compteur effacé
