"""Exports PDF : cartographie d'un site et fiche d'un équipement.

Qt sait « peindre » dans un fichier PDF comme sur l'écran : QPdfWriter est une surface de
dessin (QPaintDevice). La cartographie est donc rendue avec le même code que la vue, et la
fiche équipement est mise en page en HTML simple (QTextDocument), que Qt sait paginer.
Les exports utilisent toujours la palette claire, adaptée à l'impression.
"""

from __future__ import annotations

import re
from datetime import datetime
from html import escape
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument
from PySide6.QtWidgets import QGraphicsScene

from network_manager import APP_NAME, __version__
from network_manager.services import Services
from network_manager.services.mapping_service import GroupBy
from network_manager.ui import theme
from network_manager.ui.formatting import format_datetime

SCREEN_RESOLUTION = 96
"""Résolution « logique » de la carte : celle de l'écran. Les éléments de la carte donnent leurs
polices en points ; avec la même résolution qu'à l'écran, textes et cadres gardent leurs proportions.
Le PDF reste vectoriel (net à tout zoom) : la résolution n'est qu'une unité de coordonnées."""


def safe_filename(text: str) -> str:
    """Nom de fichier proposé, sans les caractères interdits par Windows."""
    return re.sub(r'[\\/:*?"<>|]+', "-", text).strip(" .-") or "export"


def _writer(path: str | Path, title: str, landscape: bool) -> QPdfWriter:
    writer = QPdfWriter(str(path))
    writer.setTitle(title)
    writer.setCreator(f"{APP_NAME} {__version__}")
    writer.setResolution(SCREEN_RESOLUTION)
    orientation = QPageLayout.Orientation.Landscape if landscape else QPageLayout.Orientation.Portrait
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), orientation,
                                     QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter))
    return writer


def export_scene(scene: QGraphicsScene, path: str | Path, title: str, subtitle: str = "") -> Path:
    """Une page A4 paysage : titre, sous-titre, puis la carte réduite pour tenir dans la page."""
    writer = _writer(path, title, landscape=True)
    painter = QPainter(writer)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    page = QRectF(painter.viewport())
    dpi = writer.resolution() / 72  # conversion des tailles de police (points) en pixels d'impression

    title_font = QFont()
    title_font.setPixelSize(int(16 * dpi))
    title_font.setBold(True)
    painter.setFont(title_font)
    painter.setPen(QColor("#0f172a"))
    painter.drawText(QRectF(0, 0, page.width(), 24 * dpi), Qt.AlignmentFlag.AlignLeft, title)

    small = QFont()
    small.setPixelSize(int(9 * dpi))
    painter.setFont(small)
    painter.setPen(QColor("#64748b"))
    footer = f"{subtitle}  ·  exporté le {datetime.now():%d/%m/%Y %H:%M} avec {APP_NAME}".strip(" ·")
    painter.drawText(QRectF(0, 24 * dpi, page.width(), 16 * dpi), Qt.AlignmentFlag.AlignLeft, footer)

    target = QRectF(0, 46 * dpi, page.width(), page.height() - 46 * dpi)
    source = scene.itemsBoundingRect().adjusted(-10, -10, 10, 10)
    with theme.light_palette():  # même en mode sombre, la carte est imprimée sur fond blanc
        scene.render(painter, target, source, Qt.AspectRatioMode.KeepAspectRatio)
    painter.end()
    return Path(path)


def map_title(services: Services, site_id: int | None, group_by: GroupBy = GroupBy.NETWORK) -> tuple[str, str]:
    """Titre et sous-titre d'un export de cartographie."""
    if site_id is None:
        return "Cartographie – vue générale", f"{len(services.sites.list())} site(s)"
    by = "VLAN" if group_by == GroupBy.VLAN else "réseau"
    return f"Cartographie – {services.sites.get(site_id).name}", f"Regroupement par {by}"


def export_map(services: Services, path: str | Path, site_id: int | None = None,
               group_by: GroupBy = GroupBy.NETWORK) -> Path:
    """Exporte la cartographie sans passer par l'écran : vue générale (tous les sites) ou un site.

    La carte est construite dans une scène « hors écran » avec le même code que la page
    Cartographie, sur une largeur adaptée à une page A4 paysage.
    """
    from network_manager.ui.mapping.layout import build_overview_scene, build_site_scene  # évite un import circulaire

    scene = QGraphicsScene()
    if site_id is None:
        build_overview_scene(scene, services.mapping.overview(), lambda _site: None, available_width=1200)
    else:
        build_site_scene(scene, services.mapping.site_map(site_id, group_by), lambda _equipment: None,
                         available_width=1200)
    title, subtitle = map_title(services, site_id, group_by)
    return export_scene(scene, path, title, subtitle)


def equipment_html(services: Services, equipment_id: int) -> str:
    """Fiche d'un équipement en HTML simple (QTextDocument gère un sous-ensemble de HTML 4)."""
    e = services.equipment.get(equipment_id)
    timeline = services.interventions.timeline(equipment_id)

    def row(label: str, value) -> str:
        return f"<tr><td class='k'>{escape(label)}</td><td>{escape(str(value)) if value else '—'}</td></tr>"

    interfaces = "".join(
        f"<tr><td>{'★ ' if i.is_primary else ''}{escape(i.name)}</td><td>{escape(i.ip_address or '—')}</td>"
        f"<td>{escape(i.mac_address or '—')}</td><td>{'<br>'.join(map(escape, i.ipv6_addresses)) or '—'}</td>"
        f"<td>{escape(i.network_cidr or '—')}</td>"
        f"<td>{escape(i.vlan_label or '—')}</td></tr>"
        for i in e.interfaces
    ) or "<tr><td colspan='6'>Aucune interface</td></tr>"

    cables = "".join(
        f"<tr><td>{escape(port)}</td><td>{escape(name or '?')}</td><td>{escape(remote)}</td></tr>"
        for _id, port, remote, name in sorted(
            (link.other_end(equipment_id) for link in services.topology.links_for_equipment(equipment_id)),
            key=lambda c: c[1])
    )
    cables_section = (
        "<h2>Câbles détectés (LLDP)</h2><table width='100%'><tr><th>Port</th><th>Équipement voisin</th>"
        f"<th>Port du voisin</th></tr>{cables}</table>" if cables else "")

    def when(moment: str) -> str:
        return format_datetime(moment) if "T" in moment else f"{moment[8:10]}/{moment[5:7]}/{moment[:4]}"

    history = "".join(
        f"<tr><td>{when(t.moment)}</td><td>{'Intervention' if t.kind == 'intervention' else 'Modification'}</td>"
        f"<td>{escape(t.title)}</td><td>{escape(t.detail).replace(chr(10), '<br>')}</td><td>{escape(t.origin)}</td></tr>"
        for t in timeline
    ) or "<tr><td colspan='5'>Aucun événement</td></tr>"

    return f"""
    <html><head><style>
      body {{ font-family: 'Segoe UI', sans-serif; font-size: 9pt; color: #0f172a; }}
      h1 {{ font-size: 16pt; margin: 0; }}
      h2 {{ font-size: 11pt; margin: 14px 0 4px 0; color: #2563eb; }}
      .muted {{ color: #64748b; }}
      table {{ border-collapse: collapse; width: 100%; }}
      th {{ text-align: left; color: #64748b; border-bottom: 1px solid #cbd5e1; padding: 3px 6px; }}
      td {{ padding: 3px 6px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
      td.k {{ color: #64748b; width: 30%; }}
    </style></head><body>
      <h1>{escape(e.name)}</h1>
      <p class='muted'>{escape(e.type.label)} · {escape(e.status.label)}{' · ' + escape(e.site_name) if e.site_name else ''}
         — fiche éditée le {datetime.now():%d/%m/%Y %H:%M}</p>
      <h2>Identification et localisation</h2>
      <table width='100%'>
        {row('Type', e.type.label)}{row('Statut', e.status.label)}{row('Constructeur', e.manufacturer)}
        {row('Modèle', e.model)}{row('N° de série', e.serial_number)}{row('Site', e.site_name)}
        {row('Emplacement', e.location)}{row('Ajouté le', format_datetime(e.created_at))}
        {row('Dernière détection', format_datetime(e.last_seen_at) if e.last_seen_at else None)}
      </table>
      <h2>Interfaces réseau</h2>
      <table width='100%'><tr><th>Nom</th><th>Adresse IP</th><th>Adresse MAC</th><th>IPv6</th><th>Réseau</th><th>VLAN</th></tr>{interfaces}</table>
      {cables_section}
      <h2>Description et commentaires</h2>
      <p>{escape(e.description or '') or '—'}</p><p>{escape(e.comments or '')}</p>
      <h2>Historique</h2>
      <table width='100%'><tr><th>Date</th><th></th><th>Événement</th><th>Détail</th><th>Origine</th></tr>{history}</table>
    </body></html>"""


def export_equipment(services: Services, equipment_id: int, path: str | Path) -> Path:
    """Fiche équipement en A4 portrait, sur autant de pages que nécessaire."""
    e = services.equipment.get(equipment_id)
    writer = _writer(path, f"Fiche équipement – {e.name}", landscape=False)
    document = QTextDocument()
    document.setHtml(equipment_html(services, equipment_id))
    document.setPageSize(QSizeF(writer.pageLayout().paintRectPoints().size()))
    document.print_(writer)
    return Path(path)
