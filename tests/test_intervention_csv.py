"""Import / export CSV des interventions (fichier distinct de l'inventaire)."""

import pytest

from network_manager.domain.models import EquipmentType as T
from network_manager.domain.models import InterventionResult as R
from network_manager.domain.models import InterventionType as IT
from network_manager.repositories.intervention_repository import InterventionFilter
from network_manager.services.csv_format import CsvFormatError
from network_manager.services.equipment_service import EquipmentInput
from network_manager.services.intervention_csv_service import parse_date
from network_manager.services.intervention_service import InterventionInput

HEADER = "equipement;site;numero_serie;date;type;description;technicien;resultat;commentaires\n"


@pytest.fixture
def inventory(services, albi, toulouse):
    """Deux équipements portent le même nom (un par site) : le cas ambigu à gérer."""
    create = services.equipment.create
    return {
        "srv": create(EquipmentInput(name="SRV-FICHIERS", type=T.SERVER, site_id=albi.id, serial_number="SN-1")),
        "pc_alb": create(EquipmentInput(name="PC-01", type=T.COMPUTER, site_id=albi.id, serial_number="SN-2")),
        "pc_tls": create(EquipmentInput(name="PC-01", type=T.COMPUTER, site_id=toulouse.id, serial_number="SN-3")),
    }


def _write(tmp_path, body: str):
    path = tmp_path / "interventions.csv"
    path.write_text(HEADER + body, encoding="utf-8-sig")
    return path


def _errors(services, path):
    return {row.line: row.errors for row in services.intervention_csv.preview(path).rows}


@pytest.mark.parametrize(("text", "expected"), [
    ("2026-11-28", "2026-11-28"), ("28/11/2026", "2026-11-28"), (" 01/02/2026 ", "2026-02-01"),
    ("31/02/2026", None), ("hier", None), ("", None),
])
def test_parse_date(text, expected):
    assert parse_date(text) == expected


def test_export_then_import_into_another_database(services, inventory, tmp_path, db):
    services.interventions.create(InterventionInput(
        inventory["srv"].id, "2026-11-28", IT.MAINTENANCE, "Mise à jour du firmware", R.SUCCESS, "Camille"))
    services.interventions.create(InterventionInput(
        inventory["pc_tls"].id, "2026-11-29", IT.INCIDENT, "Écran noir", R.PENDING, comments="à suivre"))
    path = tmp_path / "export.csv"
    assert services.intervention_csv.export(path) == 2

    text = path.read_bytes().decode("utf-8-sig")
    assert text.splitlines()[0] == HEADER.strip()
    assert "PC-01;TLS;SN-3;2026-11-29;Incident réseau;Écran noir;;En cours / planifiée;à suivre" in text

    # Réimporter dans la même base : tout est déjà enregistré.
    assert all("déjà enregistrée" in " ".join(row.errors) for row in services.intervention_csv.preview(path).rows)

    # Supprimer les interventions puis réimporter : elles reviennent, rattachées au bon équipement.
    db.execute("DELETE FROM intervention")
    db.commit()
    preview = services.intervention_csv.preview(path)
    assert services.intervention_csv.apply(preview) == (2, [])
    pc_tls = services.interventions.list(InterventionFilter(equipment_id=inventory["pc_tls"].id))
    assert [(i.description, i.result) for i in pc_tls] == [("Écran noir", R.PENDING)]


def test_export_respects_filters(services, inventory, albi, tmp_path):
    services.interventions.create(InterventionInput(inventory["srv"].id, "2026-11-28", IT.MAINTENANCE, "A"))
    services.interventions.create(InterventionInput(inventory["pc_tls"].id, "2026-11-28", IT.MAINTENANCE, "B"))
    assert services.intervention_csv.export(tmp_path / "alb.csv", InterventionFilter(site_id=albi.id)) == 1


def test_equipment_reference_must_be_unambiguous(services, inventory, tmp_path):
    path = _write(tmp_path,
                  "PC-01;;;2026-11-28;Maintenance;Ambigu;;;\n"          # 2 : deux PC-01
                  "PC-01;TLS;;2026-11-28;Maintenance;Par site;;;\n"     # 3 : levé par le site
                  "pc-01;;SN-2;2026-11-28;Maintenance;Par série;;;\n"   # 4 : levé par le n° de série
                  "IMPRIMANTE;;;2026-11-28;Maintenance;Inconnu;;;\n"    # 5 : introuvable
                  "PC-01;PAR;;2026-11-28;Maintenance;Mauvais site;;;\n")  # 6 : site inconnu
    errors = _errors(services, path)
    assert "2 équipements s'appellent « PC-01 »" in errors[2][0]
    assert errors[3] == [] and errors[4] == []
    assert "introuvable" in errors[5][0]
    assert "site « PAR » inconnu" in errors[6][0]


def test_row_errors_are_all_reported(services, inventory, tmp_path):
    path = _write(tmp_path, "SRV-FICHIERS;;;32/13/2026;Peinture;;;Bof;\n")
    errors = " ".join(_errors(services, path)[2])
    assert "date « 32/13/2026 » invalide" in errors
    assert "type « Peinture » inconnu" in errors
    assert "résultat « Bof » inconnu" in errors


def test_labels_codes_and_defaults(services, inventory, tmp_path):
    path = _write(tmp_path, "SRV-FICHIERS;ALB;;28/11/2026;IP_CHANGE;Nouvelle IP;;;\n"
                            "SRV-FICHIERS;ALB;;2026-11-30;Remplacement d'équipement;Disque;;planifiée;\n")
    rows = services.intervention_csv.preview(path).rows
    assert [row.ok for row in rows] == [True, True]
    assert rows[0].data.result == R.SUCCESS          # résultat vide : « Réussie »
    assert rows[1].data.result == R.PENDING          # « planifiée » accepté
    assert rows[1].data.type == IT.REPLACEMENT


def test_description_is_required_by_the_same_rules_as_the_form(services, inventory, tmp_path):
    path = _write(tmp_path, "SRV-FICHIERS;;;2026-11-28;Maintenance;   ;;;\n")
    assert _errors(services, path)[2] == ["description : Décrivez l'intervention"]


def test_duplicates_inside_the_file(services, inventory, tmp_path):
    line = "SRV-FICHIERS;;;2026-11-28;Maintenance;Firmware;;;\n"
    path = _write(tmp_path, line + line.replace("2026-11-28", "28/11/2026"))
    assert _errors(services, path)[3] == ["intervention en double avec la ligne 2"]


def test_template_is_importable_once_equipment_exists(services, inventory, albi, tmp_path):
    services.equipment.create(EquipmentInput(name="RTR-ALB-01", type=T.ROUTER, site_id=albi.id))
    path = tmp_path / "modele.csv"
    services.intervention_csv.write_template(path)
    assert len(services.intervention_csv.preview(path).valid_rows) == 2


def test_missing_required_column(services, tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("equipement;date\nSRV;2026-11-28\n", encoding="utf-8-sig")
    with pytest.raises(CsvFormatError, match="type, description"):
        services.intervention_csv.preview(path)
