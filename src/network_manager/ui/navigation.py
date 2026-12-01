"""Source unique des entrées de navigation : utilisée par la barre latérale et les pages."""

from dataclasses import dataclass


@dataclass(frozen=True)
class NavItem:
    key: str
    label: str
    icon: str
    phase: int
    """Phase du projet où le module sera développé."""
    summary: str
    """Description courte affichée tant que la page n'existe pas."""


NAV_ITEMS: tuple[NavItem, ...] = (
    NavItem("dashboard", "Dashboard", "layout-dashboard", 7,
            "Indicateurs et graphiques de synthèse de l'infrastructure."),
    NavItem("inventory", "Inventaire", "list", 4,
            "Équipements, interfaces réseau, fiches détaillées, recherche et filtres."),
    NavItem("discovery", "Network Discovery", "radar", 5,
            "Scan ARP du réseau local et import sélectif dans l'inventaire."),
    NavItem("sites", "Sites", "building-2", 3,
            "Implantations géographiques (Albi, Toulouse, Paris…)."),
    NavItem("networks", "Réseaux", "network", 3,
            "Réseaux et sous-réseaux en notation CIDR, passerelles et DNS."),
    NavItem("vlans", "VLAN", "tags", 3,
            "VLAN par site, renseignés manuellement."),
    NavItem("mapping", "Cartographie", "workflow", 6,
            "Vue logique : sites, réseaux, VLAN et équipements."),
    NavItem("interventions", "Interventions", "wrench", 8,
            "Historique des opérations réalisées sur les équipements."),
    NavItem("settings", "Paramètres", "settings", 9,
            "Emplacement de la base, sauvegarde, import et export CSV."),
)
