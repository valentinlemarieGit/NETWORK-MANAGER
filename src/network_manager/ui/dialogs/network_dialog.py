from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QPlainTextEdit, QWidget

from network_manager.domain import ip
from network_manager.domain.models import Network
from network_manager.services import Services
from network_manager.services.network_service import NetworkInput
from network_manager.ui.widgets import combo
from network_manager.ui.widgets.form_dialog import FormDialog


class NetworkDialog(FormDialog):
    def __init__(self, services: Services, network: Network | None = None,
                 default_site_id: int | None = None, parent: QWidget | None = None) -> None:
        super().__init__("Modifier le réseau" if network else "Nouveau réseau", parent)
        self._services = services
        self._network = network
        self.saved: Network | None = None

        self.site = self.add_field("site_id", "Site", QComboBox(), required=True)
        combo.fill(
            self.site,
            [("Choisir un site…", None)] + [(site.label, site.id) for site in services.sites.list()],
            selected=network.site_id if network else default_site_id,
        )

        self.name = self.add_field("name", "Nom", QLineEdit(placeholderText="Réseau administratif"), required=True)
        self.cidr = self.add_field("cidr", "Adresse réseau", QLineEdit(placeholderText="192.168.1.0/24"), required=True)

        # Aperçu calculé en direct pendant la saisie de l'adresse CIDR.
        self.preview = QLabel(objectName="muted")
        self.preview.setWordWrap(True)
        self.add_row(self.preview)

        self.vlan = self.add_field("vlan_id", "VLAN", QComboBox())
        self.parent_network = self.add_field("parent_id", "Réseau parent", QComboBox())
        self.gateway = self.add_field("gateway", "Passerelle", QLineEdit())
        self.dns = self.add_field("dns_servers", "Serveurs DNS", QLineEdit(placeholderText="192.168.1.1, 8.8.8.8"))
        self.description = self.add_field("description", "Description", QPlainTextEdit())
        self.description.setFixedHeight(72)

        if network:
            self.name.setText(network.name)
            self.cidr.setText(network.cidr)
            self.gateway.setText(network.gateway or "")
            self.dns.setText(", ".join(network.dns_servers))
            self.description.setPlainText(network.description or "")

        # Les listes VLAN et réseau parent dépendent du site choisi.
        self.site.currentIndexChanged.connect(self._reload_site_choices)
        self.cidr.textChanged.connect(self._update_preview)
        self._reload_site_choices()
        self._update_preview()

    def _reload_site_choices(self) -> None:
        site_id = combo.value(self.site)
        vlans = self._services.vlans.list(site_id) if site_id is not None else []
        networks = self._services.networks.list(site_id) if site_id is not None else []
        own_id = self._network.id if self._network else None

        combo.fill(
            self.vlan,
            [("— Aucun —", None)] + [(vlan.label, vlan.id) for vlan in vlans],
            selected=self._network.vlan_id if self._network else None,
        )
        combo.fill(
            self.parent_network,
            [("— Aucun (réseau principal) —", None)]
            + [(f"{n.cidr} – {n.name}", n.id) for n in networks if n.id != own_id],
            selected=self._network.parent_id if self._network else None,
        )

    def _update_preview(self) -> None:
        if not self.cidr.text().strip():
            self.preview.setText("Saisissez une adresse au format CIDR, ex. 192.168.1.0/24")
            self.gateway.setPlaceholderText("192.168.1.1")
            return
        try:
            info = ip.describe(ip.parse_network(self.cidr.text()))
        except ValueError as exc:
            self.preview.setText(str(exc))
            return
        self.preview.setText(
            f"Masque {info.netmask}  ·  hôtes {info.first_host} à {info.last_host}  ·  "
            f"{info.usable_hosts:,} adresse(s) utilisable(s)".replace(",", " ")
        )
        self.gateway.setPlaceholderText(str(info.first_host))

    def save(self) -> None:
        data = NetworkInput(
            site_id=combo.value(self.site),
            name=self.name.text(),
            cidr=self.cidr.text(),
            vlan_id=combo.value(self.vlan),
            parent_id=combo.value(self.parent_network),
            gateway=self.gateway.text(),
            dns_servers=self.dns.text(),
            description=self.description.toPlainText(),
        )
        if self._network:
            self.saved = self._services.networks.update(self._network.id, data)
        else:
            self.saved = self._services.networks.create(data)
