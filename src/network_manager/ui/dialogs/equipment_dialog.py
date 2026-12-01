from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QWidget

from network_manager.domain.models import Equipment, EquipmentStatus, EquipmentType
from network_manager.services import Services
from network_manager.services.equipment_service import EquipmentInput
from network_manager.ui.dialogs.interface_fields import InterfaceFields
from network_manager.ui.equipment_style import type_icon
from network_manager.ui.widgets import combo
from network_manager.ui.widgets.form_dialog import FormDialog


class EquipmentDialog(FormDialog):
    """Formulaire d'équipement sur deux colonnes.

    En création, il contient aussi l'interface principale (IP, MAC, réseau, VLAN) : c'est le
    cas le plus courant, saisi en une fois. Les interfaces suivantes se gèrent depuis la fiche.
    """

    def __init__(self, services: Services, equipment: Equipment | None = None,
                 default_site_id: int | None = None, parent: QWidget | None = None) -> None:
        super().__init__("Modifier l'équipement" if equipment else "Nouvel équipement", parent, columns=2)
        self._services = services
        self._equipment = equipment
        self.saved: Equipment | None = None
        site_id = equipment.site_id if equipment else default_site_id

        # ---- colonne de gauche : identification
        self.add_section("Identification", column=0)
        self.name = self.add_field("name", "Nom", QLineEdit(placeholderText="SRV-FICHIERS"), required=True)
        self.type = self.add_field("type", "Type", QComboBox(), required=True)
        for equipment_type in EquipmentType:
            self.type.addItem(type_icon(equipment_type), equipment_type.label, equipment_type)
        self.status = self.add_field("status", "Statut", QComboBox(), required=True)
        for status in EquipmentStatus:
            self.status.addItem(status.label, status)
        self.manufacturer = self.add_field("manufacturer", "Constructeur", QLineEdit(placeholderText="Dell, Cisco, HP…"))
        self.model = self.add_field("model", "Modèle", QLineEdit())
        self.serial = self.add_field("serial_number", "Numéro de série", QLineEdit())
        self.description = self.add_field("description", "Description", QPlainTextEdit())
        self.description.setFixedHeight(64)

        # ---- colonne de droite : localisation, interface principale, commentaires
        self.add_section("Localisation", column=1)
        self.site = self.add_field("site_id", "Site", QComboBox(), column=1)
        combo.fill(self.site, [("— Aucun site —", None)] + [(s.label, s.id) for s in services.sites.list()],
                   selected=site_id)
        self.location = self.add_field("location", "Emplacement", QLineEdit(placeholderText="Baie 2, bureau 104…"),
                                       column=1)

        self.interface: InterfaceFields | None = None
        if equipment is None:
            self.add_section("Interface principale", column=1)
            self.interface = InterfaceFields(self, services, site_id, column=1, prefix="interface.")
            self.site.currentIndexChanged.connect(lambda: self.interface.set_site(combo.value(self.site)))

        self.add_section("Notes", column=1)
        self.comments = self.add_field("comments", "Commentaires", QPlainTextEdit(), column=1)
        self.comments.setFixedHeight(64)

        if equipment:
            self.name.setText(equipment.name)
            combo.select(self.type, equipment.type)
            combo.select(self.status, equipment.status)
            self.manufacturer.setText(equipment.manufacturer or "")
            self.model.setText(equipment.model or "")
            self.serial.setText(equipment.serial_number or "")
            self.location.setText(equipment.location or "")
            self.description.setPlainText(equipment.description or "")
            self.comments.setPlainText(equipment.comments or "")
        else:
            combo.select(self.status, EquipmentStatus.ACTIVE)

    def save(self) -> None:
        data = EquipmentInput(
            name=self.name.text(),
            type=combo.value(self.type),
            status=combo.value(self.status),
            manufacturer=self.manufacturer.text(),
            model=self.model.text(),
            serial_number=self.serial.text(),
            site_id=combo.value(self.site),
            location=self.location.text(),
            description=self.description.toPlainText(),
            comments=self.comments.toPlainText(),
        )
        if self._equipment:
            self.saved = self._services.equipment.update(self._equipment.id, data)
        else:
            self.saved = self._services.equipment.create(data, self.interface.to_input(is_primary=True))
