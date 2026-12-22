"""Tests de la page Cartographie (pytest-qt)."""

from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.network_service import NetworkInput
from network_manager.ui.mapping.items import EquipmentNode, GroupFrame, SiteCard, SiteFrame
from network_manager.ui.pages.mapping_page import MappingPage
from network_manager.ui.widgets import combo


def _items(page, kind):
    return [item for item in page.view.scene().items() if isinstance(item, kind)]


def _populate(services, site):
    services.networks.create(NetworkInput(site_id=site.id, name="LAN", cidr="192.168.1.0/24"))
    services.equipment.create(EquipmentInput(name="PC-01", type=T.COMPUTER, status=S.ACTIVE, site_id=site.id),
                              InterfaceInput(ip_address="192.168.1.10"))
    services.equipment.create(EquipmentInput(name="PRN-01", type=T.PRINTER, status=S.ACTIVE, site_id=site.id),
                              InterfaceInput(ip_address="192.168.1.20"))


def test_global_view_shows_one_card_per_site(qtbot, services, albi, toulouse):
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.show()
    assert len(_items(page, SiteCard)) == 2
    assert page.back_button.isHidden()


def test_clicking_a_site_opens_its_map(qtbot, services, albi):
    _populate(services, albi)
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.show()

    page.show_site(albi.id)
    qtbot.waitUntil(lambda: combo.value(page.site_choice) == albi.id)  # action reportée (QTimer)

    assert len(_items(page, SiteFrame)) == 1
    assert [g.group.title for g in _items(page, GroupFrame)] == ["192.168.1.0/24  ·  LAN"]
    assert sorted(n.node.name for n in _items(page, EquipmentNode)) == ["PC-01", "PRN-01"]


def test_type_filter_on_site_map(qtbot, services, albi):
    _populate(services, albi)
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.show()
    combo.select(page.site_choice, albi.id)
    combo.select(page.type_choice, T.PRINTER)
    assert [n.node.name for n in _items(page, EquipmentNode)] == ["PRN-01"]


def test_zoom_limits(qtbot, services, albi):
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.show()
    for _ in range(30):
        page.view.zoom_by(1.2)
    assert page.view.zoom_level() <= 2.5


def test_toolbar_buttons_never_overlap(qtbot, qapp, tmp_path, services, albi):
    """Régression : sur une seule ligne, les listes et les boutons se chevauchaient sous ~1 500 px.
    Mesuré avec le thème de l'application : ses polices et ses marges fixent la taille des boutons."""
    from PySide6.QtWidgets import QComboBox, QPushButton

    from network_manager.ui import theme
    from network_manager.ui.main_window import MainWindow

    previous_style = qapp.styleSheet()
    theme.apply(qapp)

    window = MainWindow(tmp_path / "test.db", services)
    qtbot.addWidget(window)
    window.show()
    window.show_page("mapping")
    page = window.pages.currentWidget()
    combo.select(page.site_choice, albi.id)  # vue d'un site : tous les boutons sont visibles

    def check_no_overlap():
        controls = [w for w in page.findChildren(QPushButton) + page.findChildren(QComboBox)
                    if w.isVisible() and not w.isAncestorOf(page.view) and page.view not in (w, w.parentWidget())]
        rects = [(w, w.geometry().translated(w.parentWidget().mapTo(page, w.parentWidget().rect().topLeft())))
                 for w in controls if w.parentWidget() is not None]
        rects = [(w, r) for w, r in rects if r.bottom() < page.view.mapTo(page, page.view.rect().topLeft()).y()]
        assert len(rects) >= 10
        for i, (a, ra) in enumerate(rects):
            for b, rb in rects[i + 1:]:
                assert not ra.intersects(rb), (page.window().width(),
                                               a.text() if hasattr(a, "text") else a.currentText(),
                                               b.text() if hasattr(b, "text") else b.currentText())

    for width in (1024, 1280, 1380):  # 1024 = largeur minimale de la fenêtre
        window.resize(width, 700)
        qtbot.wait(20)
        # Qt replace les contrôles en plusieurs passes : sur une machine chargée, 20 ms ne suffisent
        # pas toujours. Un vrai chevauchement, lui, persiste et fait échouer le test.
        qtbot.waitUntil(check_no_overlap, timeout=3000)
    qapp.setStyleSheet(previous_style)


def test_legend_wraps_instead_of_being_cut(qtbot, services, albi):
    page = MappingPage(services)
    qtbot.addWidget(page)
    page.resize(700, 600)
    page.show()
    qtbot.wait(20)
    assert page.legend.wordWrap()
    assert page.legend.height() >= page.legend.heightForWidth(page.legend.width())  # rien n'est rogné
    assert "câble&nbsp;détecté" in page.legend.text()
