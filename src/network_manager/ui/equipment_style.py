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

# Rôle de couleur de chaque statut (la valeur exacte dépend du thème clair ou sombre).
# Les couleurs vives sont réservées aux statuts (cf. charte : sobre, sans effet décoratif).
STATUS_ROLES = {
    EquipmentStatus.ACTIVE: "SUCCESS",
    EquipmentStatus.INACTIVE: "NEUTRAL",
    EquipmentStatus.MAINTENANCE: "WARNING",
    EquipmentStatus.OUT_OF_SERVICE: "DANGER",
    EquipmentStatus.TO_IDENTIFY: "VIOLET",
}

_icon_cache: dict[tuple[EquipmentType, bool], QIcon] = {}


def type_icon(equipment_type: EquipmentType) -> QIcon:
    """Icône du type (mise en cache par thème : la vue la redemande à chaque affichage de cellule)."""
    key = (equipment_type, theme.is_dark())
    if key not in _icon_cache:
        _icon_cache[key] = icons.icon(TYPE_ICONS[equipment_type], size=16)
    return _icon_cache[key]


def status_color(status: EquipmentStatus) -> str:
    return getattr(theme, STATUS_ROLES[status])
