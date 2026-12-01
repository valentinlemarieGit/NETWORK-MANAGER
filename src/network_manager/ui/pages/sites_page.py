from PySide6.QtWidgets import QWidget

from network_manager.domain.models import Site
from network_manager.services import Services
from network_manager.ui.dialogs.site_dialog import SiteDialog
from network_manager.ui.widgets.crud_page import CrudPage
from network_manager.ui.widgets.table_model import Column


class SitesPage(CrudPage):
    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        self._services = services  # avant super().__init__, qui appelle columns()
        super().__init__(parent)

    def columns(self) -> list[Column]:
        return [
            Column("Code", lambda s: s.code, monospace=True),
            Column("Nom", lambda s: s.name),
            Column("Adresse", lambda s: s.address),
            Column("Réseaux", lambda s: s.network_count, align_right=True),
            Column("VLAN", lambda s: s.vlan_count, align_right=True),
            Column("Équipements", lambda s: s.equipment_count, align_right=True),
            Column("Description", lambda s: s.description),
        ]

    def fetch(self) -> list[Site]:
        return self._services.sites.list()

    def create_dialog(self, obj: Site | None) -> SiteDialog:
        return SiteDialog(self._services.sites, obj, self)

    def delete_object(self, obj: Site) -> None:
        self._services.sites.delete(obj.id)

    def describe(self, obj: Site) -> str:
        return f"le site {obj.label}"

    def empty_text(self) -> str:
        return "Aucun site enregistré.\nCliquez sur « Ajouter » pour créer votre premier site."
