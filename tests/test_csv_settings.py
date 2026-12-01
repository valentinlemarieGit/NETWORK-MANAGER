"""Import / export CSV et opérations sur la base (sauvegarde)."""

import sqlite3

import pytest

from network_manager.domain.errors import ConflictError
from network_manager.domain.models import ChangeSource
from network_manager.domain.models import EquipmentStatus as S
from network_manager.domain.models import EquipmentType as T
from network_manager.services.csv_service import CsvFormatError
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput
from network_manager.services.network_service import NetworkInput


@pytest.fixture
def lan(services, albi):
    return services.networks.create(NetworkInput(site_id=albi.id, name="LAN", cidr="192.168.1.0/24"))


def _write(tmp_path, content: str, name="inventaire.csv"):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8-sig")
    return path


# ---------------------------------------------------------------- export

def test_export_then_reimport_roundtrip(services, albi, lan, tmp_path):
    services.equipment.create(
        EquipmentInput(name="SRV-01", type=T.SERVER, status=S.ACTIVE, site_id=albi.id, manufacturer="Dell"),
        InterfaceInput(name="eth0", ip_address="192.168.1.10", mac_address="00:1A:2B:00:00:10"))
    path = tmp_path / "export.csv"
    assert services.csv.export(path) == 1

    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM UTF-8 : Excel affiche correctement les accents
    text = raw.decode("utf-8-sig")
    assert text.splitlines()[0].startswith("nom;type;statut")
    assert "SRV-01;Serveur;Actif;Dell" in text

    # Réimporter le même fichier : chaque ligne est un doublon de la base.
    preview = services.csv.preview(path)
    assert preview.valid_rows == []
    assert any("déjà" in error for error in preview.rows[0].errors)


def test_template_is_importable(services, albi, tmp_path):
    path = tmp_path / "modele.csv"
    services.csv.write_template(path)
    preview = services.csv.preview(path)
    assert len(preview.rows) == 2 and len(preview.valid_rows) == 2


# ---------------------------------------------------------------- import

def test_preview_accepts_labels_codes_and_comma_separator(services, albi, lan, tmp_path):
    path = _write(tmp_path, "Nom,Type,Statut,Site,Adresse IP,Adresse MAC\n"
                            "PC-01,COMPUTER,actif,alb,192.168.1.20,aa-bb-cc-00-00-20\n"
                            "AP-01,Point d'accès Wi-Fi,,ALB,192.168.1.30,\n")
    preview = services.csv.preview(path)
    assert [row.ok for row in preview.rows] == [True, True]
    assert preview.rows[1].data.equipment.status == S.TO_IDENTIFY  # statut vide : « À identifier »


def test_preview_reports_errors_per_line(services, albi, lan, tmp_path):
    path = _write(tmp_path, "nom;type;site;adresse_ip;adresse_mac;numero_serie\n"
                            "OK-1;Serveur;ALB;192.168.1.10;00:1A:2B:00:00:10;S1\n"
                            ";Serveur;ALB;;;\n"
                            "X;Grille-pain;ALB;;;\n"
                            "Y;Serveur;PAR;;;\n"
                            "Z;Serveur;ALB;192.168.1.10;00-1A-2B-00-00-10;s1\n")
    rows = {row.line: row for row in services.csv.preview(path).rows}
    assert rows[2].ok
    assert rows[3].errors == ["nom : Le nom est obligatoire"]
    assert "type « Grille-pain » inconnu" in rows[4].errors
    assert "site « Y » inconnu" not in rows[5].errors and any("PAR" in e for e in rows[5].errors)
    duplicates = " ".join(rows[6].errors)
    assert "adresse MAC en double avec la ligne 2" in duplicates
    assert "numéro de série en double avec la ligne 2" in duplicates
    assert "adresse IP en double avec la ligne 2" in duplicates


def test_apply_imports_valid_rows_only_with_import_history(services, albi, lan, tmp_path):
    path = _write(tmp_path, "nom;type;site;adresse_ip\nPC-1;Ordinateur;ALB;192.168.1.21\nBAD;?;ALB;\n")
    preview = services.csv.preview(path)
    created, errors = services.csv.apply(preview)
    assert (created, errors) == (1, [])

    [pc] = services.equipment.list()
    assert pc.primary_interface.network_cidr == "192.168.1.0/24"  # réseau déduit de l'IP
    assert {h.source for h in services.equipment.history(pc.id)} == {ChangeSource.IMPORT}


@pytest.mark.parametrize(("content", "message"), [
    ("", "vide"),
    ("type;site\nServeur;ALB\n", "nom"),
])
def test_invalid_files(services, tmp_path, content, message):
    with pytest.raises(CsvFormatError, match=message):
        services.csv.preview(_write(tmp_path, content))


def test_non_utf8_file(services, tmp_path):
    path = tmp_path / "latin1.csv"
    path.write_bytes("nom;type\nImprimante été;Imprimante\n".encode("latin-1"))
    with pytest.raises(CsvFormatError, match="UTF-8"):
        services.csv.preview(path)


# ---------------------------------------------------------------- sauvegarde

def test_backup_creates_consistent_copy(services, albi, tmp_path):
    info = services.settings.info()
    assert info.schema_version >= 5
    target = services.settings.backup(tmp_path / "sauvegardes" / "copie.db")

    copy = sqlite3.connect(target)
    assert copy.execute("SELECT name FROM site").fetchone()[0] == "Site Albi"
    copy.close()


def test_backup_refuses_current_file(services):
    with pytest.raises(ConflictError):
        services.settings.backup(services.settings.database_path())
