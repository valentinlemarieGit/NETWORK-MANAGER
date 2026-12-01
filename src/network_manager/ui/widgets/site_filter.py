"""Liste déroulante « Tous les sites / Site X » utilisée pour filtrer les pages."""

from PySide6.QtWidgets import QComboBox, QWidget

from network_manager.services.site_service import SiteService
from network_manager.ui.widgets import combo


class SiteFilter(QComboBox):
    def __init__(self, sites: SiteService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._sites = sites
        self.setMinimumWidth(200)
        self.reload()

    def reload(self) -> None:
        """Recharge la liste des sites en conservant la sélection courante."""
        items = [("Tous les sites", None)] + [(site.label, site.id) for site in self._sites.list()]
        combo.fill(self, items, selected=self.currentData())

    def site_id(self) -> int | None:
        return self.currentData()
