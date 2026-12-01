from PySide6.QtWidgets import QCheckBox, QWidget

from network_manager.domain.models import Equipment, NetworkInterface
from network_manager.services import Services
from network_manager.ui.dialogs.interface_fields import InterfaceFields
from network_manager.ui.widgets.form_dialog import FormDialog


class InterfaceDialog(FormDialog):
    def __init__(self, services: Services, equipment: Equipment, interface: NetworkInterface | None = None,
                 parent: QWidget | None = None) -> None:
        title = "Modifier l'interface" if interface else f"Nouvelle interface – {equipment.name}"
        super().__init__(title, parent)
        self._services = services
        self._equipment = equipment
        self._interface = interface
        self.saved: NetworkInterface | None = None

        self.fields = InterfaceFields(self, services, equipment.site_id, interface)
        self.primary = self.add_field("is_primary", "Principale", QCheckBox("Interface affichée dans l'inventaire"))
        if interface is None:
            # La première interface d'un équipement devient principale d'office.
            self.primary.setChecked(not equipment.interfaces)
        else:
            self.primary.setChecked(interface.is_primary)
            if interface.is_primary:
                self.primary.setEnabled(False)
                self.primary.setToolTip("Pour changer, désignez une autre interface comme principale.")

    def save(self) -> None:
        data = self.fields.to_input(is_primary=self.primary.isChecked())
        if self._interface:
            self.saved = self._services.equipment.update_interface(self._interface.id, data)
        else:
            self.saved = self._services.equipment.add_interface(self._equipment.id, data)
