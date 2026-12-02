"""Actions CSV communes : exporter, importer (avec aperçu), enregistrer le modèle.

Les équipements et les interventions restent deux fichiers DISTINCTS, chacun avec son propre
service et ses propres colonnes. Ce module décrit chaque fichier (CsvKind) et regroupe les
fenêtres de dialogue, pour que les pages Inventaire, Interventions et Import / Export
proposent exactement le même comportement.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from network_manager.domain.errors import DomainError
from network_manager.services import Services
from network_manager.ui.dialogs.csv_import_dialog import EQUIPMENT_COLUMNS, INTERVENTION_COLUMNS, CsvImportDialog

FILTER = "Fichiers CSV (*.csv)"


@dataclass(frozen=True)
class CsvKind:
    key: str
    """Attribut du service dans Services : « csv » ou « intervention_csv »."""
    plural: str
    """Pour les titres : « équipements »."""
    export_name: str
    template_name: str
    columns: list
    exported: str
    """Message après export, avec {count} et {path}."""
    imported: str


EQUIPMENT = CsvKind(
    "csv", "équipements", "equipements.csv", "modele-equipements.csv", EQUIPMENT_COLUMNS,
    "{count} équipement(s) exporté(s) dans {path}", "{count} équipement(s) importé(s) depuis {path}")
INTERVENTIONS = CsvKind(
    "intervention_csv", "interventions", "interventions.csv", "modele-interventions.csv", INTERVENTION_COLUMNS,
    "{count} intervention(s) exportée(s) dans {path}", "{count} intervention(s) importée(s) depuis {path}")


def export(parent: QWidget, services: Services, kind: CsvKind, **criteria) -> str | None:
    """Demande le fichier, exporte, et renvoie le message à afficher (None si annulé)."""
    path, _ = QFileDialog.getSaveFileName(parent, f"Exporter les {kind.plural}", kind.export_name, FILTER)
    if not path:
        return None
    count = getattr(services, kind.key).export(path, **criteria)
    return kind.exported.format(count=count, path=path)


def save_template(parent: QWidget, services: Services, kind: CsvKind) -> str | None:
    path, _ = QFileDialog.getSaveFileName(parent, f"Modèle CSV des {kind.plural}", kind.template_name, FILTER)
    if not path:
        return None
    getattr(services, kind.key).write_template(path)
    return f"Modèle enregistré : {path}"


def import_file(parent: QWidget, services: Services, kind: CsvKind) -> str | None:
    """Choix du fichier, aperçu ligne par ligne, puis import des lignes valides.
    Renvoie le message à afficher si au moins une ligne a été importée."""
    path, _ = QFileDialog.getOpenFileName(parent, f"Importer des {kind.plural}", "", f"{FILTER};;Tous (*)")
    if not path:
        return None
    service = getattr(services, kind.key)
    try:
        preview = service.preview(path)
    except DomainError as exc:
        QMessageBox.warning(parent, "Fichier illisible", str(exc))
        return None
    dialog = CsvImportDialog(preview, kind.columns, service.apply, f"Importer des {kind.plural} (CSV)", parent)
    dialog.exec()
    return kind.imported.format(count=dialog.created, path=path) if dialog.created else None
