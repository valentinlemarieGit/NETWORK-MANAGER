"""Placement des objets sur la carte (calcul des positions).

Algorithme volontairement simple et prévisible, « en rangées » :
- dans un groupe, les équipements sont rangés en grille (jusqu'à 4 colonnes) ;
- les groupes sont placés de gauche à droite et passent à la ligne quand la largeur
  maximale est atteinte (comme des mots dans un paragraphe).
La carte reste ainsi lisible et identique d'un affichage à l'autre.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtWidgets import QGraphicsScene

from network_manager.services.mapping_service import SiteMap, SiteOverview
from network_manager.ui.mapping.items import (
    NODE_HEIGHT,
    NODE_WIDTH,
    EquipmentNode,
    GroupFrame,
    SiteCard,
    SiteFrame,
)

GAP = 12
GROUP_PADDING = 16
GROUP_SPACING = 20
MAX_NODE_COLUMNS = 4
DEFAULT_ROW_WIDTH = 1500
MIN_ROW_WIDTH = 560
SITE_PADDING = 24


def _group_size(node_count: int) -> tuple[int, float, float]:
    columns = max(1, min(MAX_NODE_COLUMNS, node_count))
    rows = max(1, math.ceil(node_count / columns))
    width = GROUP_PADDING * 2 + columns * NODE_WIDTH + (columns - 1) * GAP
    height = GroupFrame.HEADER + rows * NODE_HEIGHT + (rows - 1) * GAP + GROUP_PADDING
    return columns, width, height


def build_site_scene(scene: QGraphicsScene, site_map: SiteMap, on_open_equipment: Callable[[int], None],
                     available_width: float = DEFAULT_ROW_WIDTH) -> None:
    """Dessine un site : cadre du site, groupes (réseaux ou VLAN), équipements.

    available_width : largeur visible à l'écran. Les groupes passent à la ligne avant de la
    dépasser, pour que la carte s'affiche à 100 % sans devoir dézoomer (texte lisible).
    """
    max_row_width = max(MIN_ROW_WIDTH, available_width - SITE_PADDING)
    origin_x, origin_y = SITE_PADDING, SiteFrame.HEADER
    x, y, row_height, content_width = origin_x, origin_y, 0.0, 0.0

    for group in site_map.groups:
        columns, width, height = _group_size(len(group.nodes))
        if x > origin_x and x + width > max_row_width:  # passage à la ligne
            x, y, row_height = origin_x, y + row_height + GROUP_SPACING, 0.0

        frame = GroupFrame(group, width, height)
        frame.setPos(x, y)
        scene.addItem(frame)
        for index, node in enumerate(group.nodes):
            item = EquipmentNode(node, on_open_equipment)
            # Les équipements sont « enfants » du cadre : leurs positions sont relatives au cadre.
            item.setParentItem(frame)
            item.setPos(GROUP_PADDING + (index % columns) * (NODE_WIDTH + GAP),
                        GroupFrame.HEADER + (index // columns) * (NODE_HEIGHT + GAP))

        x += width + GROUP_SPACING
        row_height = max(row_height, height)
        content_width = max(content_width, x - GROUP_SPACING)

    if not site_map.groups:
        content_width, row_height = 420, 40
    site_width = max(content_width + SITE_PADDING, 460)
    site_height = y + row_height + SITE_PADDING

    by = "réseau" if site_map.group_by == "NETWORK" else "VLAN"
    subtitle = f"{site_map.equipment_count} équipement(s) · regroupés par {by}"
    if not site_map.groups:
        subtitle = "Aucun réseau ni équipement enregistré sur ce site"
    scene.addItem(SiteFrame(site_map.site.label, subtitle, site_width, site_height))


def build_overview_scene(scene: QGraphicsScene, overviews: list[SiteOverview],
                         on_open_site: Callable[[int], None], available_width: float = DEFAULT_ROW_WIDTH) -> None:
    """Vue globale : une carte par site, rangées en grille (autant de colonnes que la largeur permet)."""
    columns = max(1, int((available_width + 24) // (SiteCard.WIDTH + 24)))
    column_heights = [0.0] * columns
    for overview in overviews:
        card = SiteCard(overview, on_open_site)
        # Chaque carte va dans la colonne la moins haute (rangement « en briques »).
        column = column_heights.index(min(column_heights))
        card.setPos(column * (SiteCard.WIDTH + 24), column_heights[column])
        scene.addItem(card)
        column_heights[column] += card.boundingRect().height() + 24
