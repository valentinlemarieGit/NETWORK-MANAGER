"""Champs de saisie d'une interface réseau.

Ils sont utilisés à deux endroits : dans le formulaire de création d'un équipement
(interface principale) et dans le formulaire d'interface de la fiche équipement. Plutôt
que de dupliquer ce code, on le regroupe dans une classe de « composition » qui ajoute
ses champs à n'importe quel FormDialog.
"""

from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit

from network_manager.domain import ip, mac
from network_manager.domain.models import NetworkInterface
from network_manager.services import Services
from network_manager.services.equipment_service import DEFAULT_INTERFACE_NAME, InterfaceInput
from network_manager.ui.widgets import combo
from network_manager.ui.widgets.form_dialog import FormDialog


class InterfaceFields:
    def __init__(self, dialog: FormDialog, services: Services, site_id: int | None,
                 interface: NetworkInterface | None = None, column: int = 0, prefix: str = "") -> None:
        self._services = services
        self._site_id = site_id
        self._interface = interface

        self.name = dialog.add_field(prefix + "name", "Nom de l'interface",
                                     QLineEdit(placeholderText="eth0, LAN, Wi-Fi…"), column=column)
        self.ip = dialog.add_field(prefix + "ip_address", "Adresse IP",
                                   QLineEdit(placeholderText="192.168.1.10"), column=column)
        self.ip_hint = QLabel(objectName="muted")
        self.ip_hint.setWordWrap(True)
        dialog.add_row(self.ip_hint, column)

        self.mac = dialog.add_field(prefix + "mac_address", "Adresse MAC",
                                    QLineEdit(placeholderText="AA:BB:CC:DD:EE:FF"), column=column)
        self.mac_hint = QLabel(objectName="warningHint")
        self.mac_hint.setWordWrap(True)
        self.mac_hint.hide()
        dialog.add_row(self.mac_hint, column)

        self.ipv6 = dialog.add_field(prefix + "ipv6_addresses", "Adresses IPv6",
                                     QLineEdit(placeholderText="facultatif · ex. 2a01:cb00::10, fe80::1"),
                                     column=column)
        self.ipv6_hint = QLabel(objectName="muted")
        self.ipv6_hint.setWordWrap(True)
        dialog.add_row(self.ipv6_hint, column)

        self.network = dialog.add_field(prefix + "network_id", "Réseau", QComboBox(), column=column)
        self.vlan = dialog.add_field(prefix + "vlan_id", "VLAN", QComboBox(), column=column)

        self.name.setText(interface.name if interface else DEFAULT_INTERFACE_NAME)
        if interface:
            self.ip.setText(interface.ip_address or "")
            self.mac.setText(interface.mac_address or "")
            self.ipv6.setText(", ".join(interface.ipv6_addresses))

        self._reload_choices()
        self.ip.textChanged.connect(self._update_hints)
        self.mac.textChanged.connect(self._update_hints)
        self.ipv6.textChanged.connect(self._update_hints)
        self.network.currentIndexChanged.connect(self._update_hints)
        self._update_hints()

    def set_site(self, site_id: int | None) -> None:
        """Le site de l'équipement a changé : les réseaux et VLAN proposés changent aussi."""
        self._site_id = site_id
        self._reload_choices()
        self._update_hints()

    def to_input(self, is_primary: bool = False) -> InterfaceInput:
        return InterfaceInput(
            name=self.name.text(),
            ip_address=self.ip.text(),
            mac_address=self.mac.text(),
            network_id=combo.value(self.network),
            vlan_id=combo.value(self.vlan),
            is_primary=is_primary,
            ipv6_addresses=self.ipv6.text(),
        )

    def _reload_choices(self) -> None:
        networks = self._services.networks.list(self._site_id)
        vlans = self._services.vlans.list(self._site_id)
        # Sans site, on affiche tous les réseaux : on précise alors leur site dans le libellé.
        show_site = self._site_id is None

        selected_network = combo.value(self.network) if self.network.count() else (
            self._interface.network_id if self._interface else None)
        selected_vlan = combo.value(self.vlan) if self.vlan.count() else (
            self._interface.vlan_id if self._interface else None)

        combo.fill(
            self.network,
            [("Détection automatique (selon l'IP)", None)]
            + [(f"{n.label} ({n.site_name})" if show_site else n.label, n.id) for n in networks],
            selected=selected_network,
        )
        combo.fill(
            self.vlan,
            [("Selon le réseau", None)]
            + [(f"{v.label} ({v.site_name})" if show_site else v.label, v.id) for v in vlans],
            selected=selected_vlan,
        )

    def _update_hints(self) -> None:
        # Aide IP : quel réseau sera associé automatiquement ?
        text = self.ip.text().strip()
        if not text:
            self.ip_hint.setText("Le réseau est déduit automatiquement de l'adresse IP.")
        elif combo.value(self.network) is not None:
            self.ip_hint.setText("")
        else:
            try:
                ip.parse_address(text)
            except ValueError:
                self.ip_hint.setText("")
            else:
                network = self._services.equipment.detect_network(text, self._site_id)
                if network is None:
                    self.ip_hint.setText("Aucun réseau enregistré ne contient cette adresse.")
                else:
                    vlan = f" · VLAN {network.vlan_label}" if network.vlan_label else ""
                    self.ip_hint.setText(f"Réseau détecté : {network.label}{vlan}")

        # Aide IPv6 : nature de chaque adresse (une interface en a souvent plusieurs).
        try:
            addresses = ip.parse_ipv6_list(self.ipv6.text())
        except ValueError:
            addresses = []
        self.ipv6_hint.setText(
            " · ".join(f"{a} : {ip.ipv6_kind(a)}" for a in addresses) if addresses else
            "Plusieurs adresses possibles, séparées par des virgules.")

        # Aide MAC : avertir des adresses aléatoires, peu fiables pour identifier un appareil.
        try:
            normalized = mac.normalize(self.mac.text()) if self.mac.text().strip() else None
        except ValueError:
            normalized = None
        if normalized and mac.is_locally_administered(normalized):
            self.mac_hint.setText("Adresse MAC aléatoire ou administrée localement : "
                                  "elle peut changer (smartphones, Windows…).")
            self.mac_hint.show()
        else:
            self.mac_hint.hide()
