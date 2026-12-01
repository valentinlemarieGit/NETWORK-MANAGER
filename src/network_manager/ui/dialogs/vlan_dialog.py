from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QSpinBox, QWidget

from network_manager.domain.models import Vlan
from network_manager.services import Services
from network_manager.services.vlan_service import USAGE_SUGGESTIONS, VlanInput
from network_manager.ui.widgets import combo
from network_manager.ui.widgets.form_dialog import FormDialog


class VlanDialog(FormDialog):
    def __init__(self, services: Services, vlan: Vlan | None = None,
                 default_site_id: int | None = None, parent: QWidget | None = None) -> None:
        super().__init__("Modifier le VLAN" if vlan else "Nouveau VLAN", parent)
        self._services = services
        self._vlan = vlan
        self.saved: Vlan | None = None

        self.site = self.add_field("site_id", "Site", QComboBox(), required=True)
        combo.fill(
            self.site,
            [("Choisir un site…", None)] + [(site.label, site.id) for site in services.sites.list()],
            selected=vlan.site_id if vlan else default_site_id,
        )

        self.number = self.add_field("vlan_number", "Numéro", QSpinBox(), required=True)
        self.number.setRange(1, 4094)
        self.number.setValue(vlan.vlan_number if vlan else 10)

        self.name = self.add_field("name", "Nom", QLineEdit(placeholderText="Administration"), required=True)

        # Liste modifiable : des propositions, mais l'utilisateur peut saisir un autre usage.
        self.usage = self.add_field("usage", "Usage", QComboBox(editable=True))
        self.usage.addItems(("",) + USAGE_SUGGESTIONS)

        self.description = self.add_field("description", "Description", QPlainTextEdit())
        self.description.setFixedHeight(72)

        if vlan:
            self.name.setText(vlan.name)
            self.usage.setCurrentText(vlan.usage or "")
            self.description.setPlainText(vlan.description or "")

    def save(self) -> None:
        data = VlanInput(
            site_id=combo.value(self.site),
            vlan_number=self.number.value(),
            name=self.name.text(),
            usage=self.usage.currentText(),
            description=self.description.toPlainText(),
        )
        if self._vlan:
            self.saved = self._services.vlans.update(self._vlan.id, data)
        else:
            self.saved = self._services.vlans.create(data)
