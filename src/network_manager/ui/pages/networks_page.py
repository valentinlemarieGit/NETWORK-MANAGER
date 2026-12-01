from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from network_manager.domain import ip
from network_manager.domain.models import Network, NetworkInterface
from network_manager.services import Services
from network_manager.ui.dialogs.network_dialog import NetworkDialog
from network_manager.ui.widgets.crud_page import CrudPage
from network_manager.ui.widgets.site_filter import SiteFilter
from network_manager.ui.widgets.table_model import Column


def _ip_sort_key(address: str | None) -> int:
    """Trie les adresses IP numériquement : 192.168.1.9 avant 192.168.1.10."""
    return int(ip.parse_address(address)) if address else -1


class NetworkDetails(QFrame):
    """Panneau de droite : caractéristiques calculées du réseau sélectionné."""

    FIELDS = (
        ("cidr", "Notation CIDR"),
        ("netmask", "Masque"),
        ("broadcast", "Diffusion"),
        ("range", "Plage d'hôtes"),
        ("usable", "Hôtes utilisables"),
        ("gateway", "Passerelle"),
        ("dns", "DNS"),
        ("vlan", "VLAN"),
        ("parent", "Réseau parent"),
        ("children", "Sous-réseaux"),
        ("equipment", "Équipements"),
    )
    MAX_LISTED_EQUIPMENT = 12

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, objectName="card")
        self.setFixedWidth(290)

        self.title = QLabel(objectName="cardTitle")
        self.title.setWordWrap(True)
        self.subtitle = QLabel(objectName="muted")
        self.subtitle.setWordWrap(True)

        form = QFormLayout()
        form.setVerticalSpacing(8)
        self.values: dict[str, QLabel] = {}
        for key, label in self.FIELDS:
            value = QLabel(objectName="detailValue")
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.values[key] = value
            form.addRow(QLabel(label, objectName="muted"), value)
        self.form_container = QWidget()
        self.form_container.setLayout(form)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(6)
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        layout.addSpacing(8)
        layout.addWidget(self.form_container)
        layout.addStretch()
        self.show_network(None)

    def show_network(self, network: Network | None, interfaces: list[NetworkInterface] | None = None) -> None:
        if network is None:
            self.title.setText("Détails du réseau")
            self.subtitle.setText("Sélectionnez un réseau pour afficher ses caractéristiques.")
            self.form_container.hide()
            return

        info = ip.describe(network.ip_network)
        self.title.setText(network.name)
        self.subtitle.setText(network.site_name or "")
        values = {
            "cidr": network.cidr,
            "netmask": str(info.netmask),
            "broadcast": str(info.broadcast) if info.broadcast else "—",
            "range": f"{info.first_host}\n→ {info.last_host}",
            "usable": f"{info.usable_hosts:,}".replace(",", " "),
            "gateway": network.gateway or "—",
            "dns": "\n".join(network.dns_servers) or "—",
            "vlan": network.vlan_label or "—",
            "parent": network.parent_cidr or "—",
            "children": str(network.child_count),
            "equipment": self._equipment_text(interfaces or []),
        }
        for key, text in values.items():
            self.values[key].setText(text)
        self.form_container.show()

    def _equipment_text(self, interfaces: list[NetworkInterface]) -> str:
        """« 192.168.1.1  RTR-01 » par ligne, triées par adresse IP."""
        if not interfaces:
            return "Aucun"
        lines = [f"{i.ip_address or '—':<15} {i.equipment_name}" for i in interfaces[:self.MAX_LISTED_EQUIPMENT]]
        if len(interfaces) > self.MAX_LISTED_EQUIPMENT:
            lines.append(f"… et {len(interfaces) - self.MAX_LISTED_EQUIPMENT} autre(s)")
        return "\n".join(lines)


class NetworksPage(CrudPage):
    def __init__(self, services: Services, parent: QWidget | None = None) -> None:
        self._services = services
        self.site_filter = SiteFilter(services.sites)
        self.details = NetworkDetails()
        super().__init__(parent)
        self.site_filter.currentIndexChanged.connect(self.refresh)

    def columns(self) -> list[Column]:
        # Le masque, le parent et le reste des calculs sont visibles dans le panneau de détails :
        # le tableau garde l'essentiel pour rester lisible sans défilement horizontal.
        return [
            Column("Site", lambda n: n.site_name),
            # « ↳ » signale visuellement un sous-réseau.
            Column("Nom", lambda n: f"↳ {n.name}" if n.parent_id else n.name, sort_key=lambda n: n.name.lower()),
            Column("Adresse réseau", lambda n: n.cidr, monospace=True,
                   sort_key=lambda n: int(n.ip_network.network_address) * 64 + n.ip_network.prefixlen),
            Column("VLAN", lambda n: n.vlan_label, sort_key=lambda n: n.vlan_number),
            Column("Passerelle", lambda n: n.gateway, monospace=True, sort_key=lambda n: _ip_sort_key(n.gateway)),
        ]

    def add_toolbar_widgets(self, toolbar: QHBoxLayout) -> None:
        toolbar.addWidget(self.site_filter)

    def side_panel(self) -> QWidget:
        return self.details

    def before_refresh(self) -> None:
        self.site_filter.reload()

    def selection_changed(self, obj: Network | None) -> None:
        interfaces = self._services.equipment.interfaces_in_network(obj.id) if obj else None
        self.details.show_network(obj, interfaces)

    def delete_warning(self, obj: Network) -> str:
        if obj.interface_count:
            return (f"{obj.interface_count} interface(s) d'équipement seront détachées de ce réseau "
                    "(les équipements et leurs adresses IP sont conservés).")
        return ""

    def fetch(self) -> list[Network]:
        return self._services.networks.list(self.site_filter.site_id())

    def create_dialog(self, obj: Network | None) -> NetworkDialog:
        return NetworkDialog(self._services, obj, default_site_id=self.site_filter.site_id(), parent=self)

    def delete_object(self, obj: Network) -> None:
        self._services.networks.delete(obj.id)

    def describe(self, obj: Network) -> str:
        return f"le réseau {obj.cidr} ({obj.name})"

    def empty_text(self) -> str:
        return "Aucun réseau pour ce filtre.\nCliquez sur « Ajouter » pour déclarer un réseau (ex. 192.168.1.0/24)."
