"""Représentation visuelle des types et statuts d'équipements (icônes, couleurs)."""

from PySide6.QtGui import QIcon

from network_manager.domain.models import EquipmentStatus, EquipmentType
from network_manager.ui import icons, theme

TYPE_ICONS = {
    EquipmentType.COMPUTER: "monitor",
    EquipmentType.SERVER: "server",
    EquipmentType.ROUTER: "router",
    EquipmentType.SWITCH: "ethernet-port",
    EquipmentType.FIREWALL: "shield",
    EquipmentType.PRINTER: "printer",
    EquipmentType.ACCESS_POINT: "wifi",
    EquipmentType.IP_PHONE: "phone",
    EquipmentType.OTHER: "cable",
}

# Les couleurs vives sont réservées aux statuts (cf. charte : sobre, sans effet décoratif).
STATUS_COLORS = {
    EquipmentStatus.ACTIVE: "#15803d",
    EquipmentStatus.INACTIVE: "#64748b",
    EquipmentStatus.MAINTENANCE: "#b45309",
    EquipmentStatus.OUT_OF_SERVICE: "#b91c1c",
    EquipmentStatus.TO_IDENTIFY: "#7c3aed",
}

_icon_cache: dict[EquipmentType, QIcon] = {}


def type_icon(equipment_type: EquipmentType) -> QIcon:
    """Icône du type (mise en cache : la vue la redemande à chaque affichage de cellule)."""
    if equipment_type not in _icon_cache:
        _icon_cache[equipment_type] = icons.icon(TYPE_ICONS[equipment_type], color=theme.TEXT_MUTED,
                                                 selected_color=theme.ACCENT, size=16)
    return _icon_cache[equipment_type]


def status_color(status: EquipmentStatus) -> str:
    return STATUS_COLORS[status]
