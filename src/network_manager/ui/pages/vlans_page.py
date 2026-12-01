from PySide6.QtWidgets import QHBoxLayout, QWidget

from network_manager.domain.models import Vlan
from network_manager.services import Services
from network_manager.ui.dialogs.vlan_dialog import VlanDialog
from network_manager.ui.widgets.crud_page import CrudPage
from network_manager.ui.widgets.site_filter import SiteFilter
from network_manager.ui.widgets.table_model import Column


class VlansPage(CrudPage):
    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        self._services = services
        self.site_filter = SiteFilter(services.sites)
        super().__init__(parent)
        self.site_filter.currentIndexChanged.connect(self.refresh)

    def columns(self) -> list[Column]:
        return [
            Column("Site", lambda v: v.site_name),
            Column("VLAN", lambda v: v.vlan_number, align_right=True),
            Column("Nom", lambda v: v.name),
            Column("Usage", lambda v: v.usage),
            Column("Réseaux", lambda v: v.network_count, align_right=True),
            Column("Description", lambda v: v.description),
        ]

    def add_toolbar_widgets(self, toolbar: QHBoxLayout) -> None:
        toolbar.addWidget(self.site_filter)

    def before_refresh(self) -> None:
        self.site_filter.reload()

    def fetch(self) -> list[Vlan]:
        return self._services.vlans.list(self.site_filter.site_id())

    def create_dialog(self, obj: Vlan | None) -> VlanDialog:
        return VlanDialog(self._services, obj, default_site_id=self.site_filter.site_id(), parent=self)

    def delete_object(self, obj: Vlan) -> None:
        self._services.vlans.delete(obj.id)

    def delete_warning(self, obj: Vlan) -> str:
        if obj.network_count:
            return f"{obj.network_count} réseau(x) seront détachés de ce VLAN (ils ne sont pas supprimés)."
        return ""

    def describe(self, obj: Vlan) -> str:
        return f"le VLAN {obj.vlan_number} ({obj.name}) du site {obj.site_name}"

    def empty_text(self) -> str:
        return ("Aucun VLAN pour ce filtre.\nLes VLAN sont saisis manuellement : un scan ARP "
                "ne permet pas de les découvrir.")
