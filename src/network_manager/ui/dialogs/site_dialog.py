from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

from network_manager.domain.models import Site
from network_manager.services.site_service import SiteInput, SiteService
from network_manager.ui.widgets.form_dialog import FormDialog


class SiteDialog(FormDialog):
    def __init__(self, service: SiteService, site: Site | None = None, parent: QWidget | None = None) -> None:
        super().__init__("Modifier le site" if site else "Nouveau site", parent)
        self._service = service
        self._site = site
        self.saved: Site | None = None

        self.code = self.add_field("code", "Code", QLineEdit(placeholderText="ALB", maxLength=20), required=True)
        self.name = self.add_field("name", "Nom", QLineEdit(placeholderText="Site Albi"), required=True)
        self.address = self.add_field("address", "Adresse", QLineEdit(placeholderText="12 rue de la République, 81000 Albi"))
        self.description = self.add_field("description", "Description", QPlainTextEdit())
        self.notes = self.add_field("notes", "Informations complémentaires", QPlainTextEdit())
        for editor in (self.description, self.notes):
            editor.setFixedHeight(72)

        if site:
            self.code.setText(site.code)
            self.name.setText(site.name)
            self.address.setText(site.address or "")
            self.description.setPlainText(site.description or "")
            self.notes.setPlainText(site.notes or "")

    def save(self) -> None:
        data = SiteInput(
            code=self.code.text(),
            name=self.name.text(),
            address=self.address.text(),
            description=self.description.toPlainText(),
            notes=self.notes.toPlainText(),
        )
        if self._site:
            self.saved = self._service.update(self._site.id, data)
        else:
            self.saved = self._service.create(data)
