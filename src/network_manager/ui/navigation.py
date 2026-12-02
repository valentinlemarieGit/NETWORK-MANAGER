"""Source unique des entrées de navigation : utilisée par la barre latérale et les pages."""

from dataclasses import dataclass


@dataclass(frozen=True)
class NavItem:
    key: str
    label: str
    icon: str


NAV_ITEMS: tuple[NavItem, ...] = (
    NavItem("dashboard", "Dashboard", "layout-dashboard"),
    NavItem("inventory", "Inventaire", "list"),
    NavItem("discovery", "Network Discovery", "radar"),
    NavItem("sites", "Sites", "building-2"),
    NavItem("networks", "Réseaux", "network"),
    NavItem("vlans", "VLAN", "tags"),
    NavItem("mapping", "Cartographie", "workflow"),
    NavItem("interventions", "Interventions", "wrench"),
    NavItem("transfer", "Import / Export", "arrow-down-up"),
    NavItem("settings", "Paramètres", "settings"),
)
