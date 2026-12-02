"""Graphiques du tableau de bord (QtCharts), avec une mise en forme sobre et cohérente.

Choix de visualisation :
- répartitions (par site, type, VLAN, réseau) : barres horizontales triées, une seule
  couleur (une seule série, donc pas de légende), valeur écrite au bout de chaque barre,
  axe des valeurs masqué (les valeurs sont déjà lisibles) ;
- évolution des scans : courbes sur un seul axe (deux séries de même unité), légende,
  points visibles, info-bulle au survol.
Palette : deux premières couleurs de la palette catégorielle de référence, validées pour
la lisibilité, y compris pour les daltoniens (scripts de validation du skill dataviz).
"""

from __future__ import annotations

import math
from datetime import datetime

from PySide6.QtCharts import (
    QAbstractBarSeries,
    QBarCategoryAxis,
    QBarSet,
    QChart,
    QChartView,
    QDateTimeAxis,
    QHorizontalBarSeries,
    QLineSeries,
    QValueAxis,
)
from PySide6.QtCore import QDateTime, QMargins, QPointF, Qt
from PySide6.QtGui import QColor, QCursor, QFont, QPainter, QPen
from PySide6.QtWidgets import QLabel, QToolTip, QWidget

from network_manager.ui import theme

# Couleurs lues dans le thème (theme.CHART_1, CHART_2, CHART_INK…) : clair ou sombre.
MAX_LABEL_LENGTH = 30


def _font(size: float, bold: bool = False) -> QFont:
    font = QFont()
    font.setPointSizeF(size)
    font.setBold(bold)
    return font


def _base_chart() -> QChart:
    chart = QChart()
    chart.setBackgroundVisible(False)
    chart.setPlotAreaBackgroundVisible(False)
    chart.setMargins(QMargins(0, 0, 0, 0))
    chart.layout().setContentsMargins(0, 0, 0, 0)
    chart.setAnimationOptions(QChart.AnimationOption.NoAnimation)
    chart.legend().hide()
    return chart


def _style_axis(axis, grid: bool) -> None:
    axis.setLabelsColor(QColor(theme.CHART_MUTED))
    axis.setLabelsFont(_font(8.5))
    axis.setLinePenColor(QColor(theme.CHART_AXIS))
    axis.setGridLineVisible(grid)
    axis.setGridLineColor(QColor(theme.CHART_GRID))


def _view(chart: QChart, height: int) -> QChartView:
    view = QChartView(chart)
    view.setRenderHint(QPainter.RenderHint.Antialiasing)
    # Hauteur fixe : l'épaisseur des barres ne dépend pas de la hauteur du graphique voisin.
    view.setFixedHeight(height)
    view.setStyleSheet("background: transparent;")
    return view


def empty_chart(text: str = "Aucune donnée pour l'instant") -> QWidget:
    label = QLabel(text, objectName="emptyState")
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setMinimumHeight(120)
    return label


def _shorten(label: str) -> str:
    return label if len(label) <= MAX_LABEL_LENGTH else label[:MAX_LABEL_LENGTH - 1] + "…"


def bar_chart(items: list[tuple[str, int]], unit: str = "équipement(s)") -> QWidget:
    """Barres horizontales, la plus grande en haut."""
    if not items:
        return empty_chart()
    chart = _base_chart()
    # Une série horizontale dessine la première catégorie EN BAS : on inverse l'ordre.
    ordered = list(reversed(items))

    bars = QBarSet("")
    bars.setColor(QColor(theme.CHART_1))
    bars.setBorderColor(QColor(theme.CHART_1))
    bars.setLabelColor(QColor(theme.CHART_INK))
    bars.setLabelFont(_font(8.5, bold=True))
    bars.append([value for _, value in ordered])

    series = QHorizontalBarSeries()
    series.append(bars)
    # Largeur relative à la case de chaque catégorie : avec peu de catégories, les cases sont
    # hautes, on affine donc les barres pour garder une épaisseur constante à l'écran.
    series.setBarWidth(0.62 if len(items) >= 4 else max(0.3, 0.62 * len(items) / 4))
    series.setLabelsVisible(True)
    series.setLabelsPosition(QAbstractBarSeries.LabelsPosition.LabelsOutsideEnd)
    series.setLabelsFormat("@value")
    chart.addSeries(series)

    categories = QBarCategoryAxis()
    categories.append([_shorten(label) for label, _ in ordered])
    _style_axis(categories, grid=False)
    categories.setLabelsColor(QColor(theme.CHART_INK))
    chart.addAxis(categories, Qt.AlignmentFlag.AlignLeft)
    series.attachAxis(categories)

    values = QValueAxis()
    values.setRange(0, max(value for _, value in items) * 1.18)  # place pour l'étiquette de valeur
    values.setVisible(False)
    chart.addAxis(values, Qt.AlignmentFlag.AlignBottom)
    series.attachAxis(values)

    def show_tooltip(hovered: bool, index: int) -> None:
        if hovered:
            label, value = ordered[index]
            QToolTip.showText(QCursor.pos(), f"{label} : {value} {unit}")
        else:
            QToolTip.hideText()

    bars.hovered.connect(show_tooltip)
    # Hauteur minimale : en dessous, Qt n'a plus la place d'écrire les libellés (« … »).
    return _view(chart, max(150, 36 * len(items) + 24))


def _to_qdatetime(iso: str) -> QDateTime:
    moment = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
    return QDateTime.fromMSecsSinceEpoch(int(moment.timestamp() * 1000))


def scan_history_chart(history: list[tuple[str, int, int]]) -> QWidget:
    """Nombre d'appareils détectés à chaque scan, et combien étaient déjà inventoriés."""
    if not history:
        return empty_chart("Aucun scan terminé : lancez un scan depuis la page Network Discovery.")
    chart = _base_chart()

    detected = QLineSeries(name="Appareils détectés")
    known = QLineSeries(name="Dont déjà inventoriés")
    for series, color in ((detected, theme.CHART_1), (known, theme.CHART_2)):
        pen = QPen(QColor(color))
        pen.setWidthF(2)
        series.setPen(pen)
        series.setPointsVisible(True)
        series.setMarkerSize(7)
    points = []
    for iso, found, inventoried in history:
        x = float(_to_qdatetime(iso).toMSecsSinceEpoch())
        detected.append(QPointF(x, found))
        known.append(QPointF(x, inventoried))
        points.append(x)
    chart.addSeries(detected)
    chart.addSeries(known)

    time_axis = QDateTimeAxis()
    time_axis.setFormat("dd/MM")  # graduations régulières : l'heure n'y aurait pas de sens
    first, last = _to_qdatetime(history[0][0]), _to_qdatetime(history[-1][0])
    if first == last:  # un seul scan : on élargit la fenêtre d'une journée de chaque côté
        first, last = first.addDays(-1), last.addDays(1)
    else:
        margin = max(1, int((last.toMSecsSinceEpoch() - first.toMSecsSinceEpoch()) * 0.04 / 1000))
        first, last = first.addSecs(-margin), last.addSecs(margin)
    time_axis.setRange(first, last)
    time_axis.setTickCount(min(6, max(2, len(history))))
    _style_axis(time_axis, grid=False)
    chart.addAxis(time_axis, Qt.AlignmentFlag.AlignBottom)

    # Axe des valeurs : graduations entières (4 intervalles égaux).
    top = max(found for _, found, _ in history)
    y_max = max(4, 4 * math.ceil(top * 1.15 / 4))
    value_axis = QValueAxis()
    value_axis.setRange(0, y_max)
    value_axis.setTickCount(5)
    value_axis.setLabelFormat("%d")
    _style_axis(value_axis, grid=True)
    chart.addAxis(value_axis, Qt.AlignmentFlag.AlignLeft)

    for series in (detected, known):
        series.attachAxis(time_axis)
        series.attachAxis(value_axis)

        def show_tooltip(point: QPointF, state: bool, name=series.name()) -> None:
            if state:
                when = QDateTime.fromMSecsSinceEpoch(int(point.x())).toString("dd/MM/yyyy HH:mm")
                QToolTip.showText(QCursor.pos(), f"Scan du {when}\n{name} : {round(point.y())}")
            else:
                QToolTip.hideText()

        series.hovered.connect(show_tooltip)

    legend = chart.legend()
    legend.setVisible(True)
    legend.setAlignment(Qt.AlignmentFlag.AlignTop)
    legend.setFont(_font(9))
    legend.setLabelColor(QColor(theme.CHART_INK))
    return _view(chart, 260)
