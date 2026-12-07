"""Sauvegarde imposée avant chaque import, et restauration d'une sauvegarde."""

import sqlite3

import pytest

from network_manager import demo
from network_manager.db import open_database
from network_manager.db.migrations import load_migrations, migrate
from network_manager.discovery.arp import ArpReply
from network_manager.domain.models import EquipmentType as T
from network_manager.services import Services, backup_service
from network_manager.services.backup_service import BackupError, Reason
from network_manager.services.discovery_service import ScanRecord
from network_manager.services.equipment_service import EquipmentInput
from network_manager.ui.dialogs.csv_import_dialog import EQUIPMENT_COLUMNS, CsvImportDialog
from network_manager.ui.dialogs.import_dialog import ImportDialog
from network_manager.ui.dialogs.restore_dialog import RestoreDialog
from network_manager.ui.main_window import MainWindow


def _add(services, name, site=None):
    return services.equipment.create(EquipmentInput(name=name, type=T.SERVER, site_id=site.id if site else None))


def _names(services):
    return {e.name for e in services.equipment.list()}


def _csv(tmp_path, text="nom;type\nSRV-NEW;Serveur\n"):
    path = tmp_path / "import.csv"
    path.write_text(text, encoding="utf-8")
    return path


def _block_backups(services):
    """Un fichier à la place du dossier : toute écriture de sauvegarde échoue réellement."""
    services.backups.folder().write_text("occupé", encoding="utf-8")


def _scan_rows(services):
    now = "2026-12-07T10:00:00Z"
    scan = services.discovery.record_scan(ScanRecord(
        cidr="192.168.1.0/24", method="Simulation", started_at=now, finished_at=now, addresses_scanned=254,
        replies=[ArpReply("192.168.1.20", "3C:52:82:00:00:20", now), ArpReply("192.168.1.30", "3C:52:82:00:00:30", now)]))
    return services.discovery.rows(scan.id)


# ---------------------------------------------------------------- sauvegarde imposée

def test_equipment_csv_import_saves_the_state_before_it(services, tmp_path):
    _add(services, "SRV-OLD")
    assert services.csv.apply(services.csv.preview(_csv(tmp_path))) == (1, [])
    [backup] = services.backups.list()
    assert backup.reason == Reason.EQUIPMENT_CSV and backup.equipment == 1  # l'état AVANT l'import
    assert len(services.equipment.list()) == 2


def test_intervention_csv_import_is_saved_too(services, tmp_path):
    _add(services, "SRV-OLD")
    path = _csv(tmp_path, "equipement;date;type;description;resultat\nSRV-OLD;2026-12-01;Maintenance;Test;Réussie\n")
    preview = services.intervention_csv.preview(path)
    assert preview.valid_rows, preview.rows[0].errors
    services.intervention_csv.apply(preview)
    [backup] = services.backups.list()
    assert (backup.reason, backup.interventions) == (Reason.INTERVENTION_CSV, 0)


def test_nothing_is_saved_when_no_row_is_valid(services, tmp_path):
    services.csv.apply(services.csv.preview(_csv(tmp_path, "nom;type\n;Serveur\n")))
    assert services.backups.list() == []


def test_csv_import_is_blocked_when_the_backup_fails(qtbot, services, tmp_path):
    preview = services.csv.preview(_csv(tmp_path))
    _block_backups(services)
    dialog = CsvImportDialog(preview, EQUIPMENT_COLUMNS, services.csv.apply)
    qtbot.addWidget(dialog)
    dialog.submit()
    assert "Import annulé" in dialog.error_label.text()
    assert dialog.created == 0 and _names(services) == set()


def test_discovery_import_makes_one_backup_for_the_batch(qtbot, services):
    dialog = ImportDialog(services, _scan_rows(services), None)
    qtbot.addWidget(dialog)
    dialog.submit()
    assert dialog.done_count == 2
    assert [(b.reason, b.equipment) for b in services.backups.list()] == [(Reason.DISCOVERY, 0)]


def test_discovery_import_is_blocked_when_the_backup_fails(qtbot, services):
    dialog = ImportDialog(services, _scan_rows(services), None)
    qtbot.addWidget(dialog)
    _block_backups(services)
    dialog.submit()
    assert dialog.done_count == 0 and _names(services) == set()
    assert "Import annulé" in dialog.error_label.text()


def test_only_old_import_backups_are_pruned(services, monkeypatch):
    monkeypatch.setattr(backup_service, "KEEP_IMPORT_BACKUPS", 2)
    manual, safety = services.backups.create(Reason.MANUAL), services.backups.create(Reason.RESTORE)
    for _ in range(4):
        latest = services.backups.before_import(Reason.EQUIPMENT_CSV)
    assert manual.exists() and safety.exists() and latest.exists()
    assert sum(b.reason == Reason.EQUIPMENT_CSV for b in services.backups.list()) == 2


def test_backups_made_in_the_same_second_do_not_overwrite_each_other(services):
    assert len({services.backups.create(Reason.MANUAL) for _ in range(4)}) == 4
    assert len(services.backups.list()) == 4


def test_failed_manual_backup_keeps_the_previous_file(services, tmp_path, monkeypatch):
    target = services.settings.backup(tmp_path / "copie.db")
    before = target.read_bytes()

    def fail(conn):
        raise BackupError("endommagé")

    monkeypatch.setattr(backup_service, "_check_integrity", fail)
    with pytest.raises(BackupError):
        services.settings.backup(target)
    assert target.read_bytes() == before
    assert not list(tmp_path.glob("*.tmp"))


# ---------------------------------------------------------------- restauration

def test_restore_replaces_data_and_can_be_undone(services):
    _add(services, "AVANT")
    backup = services.backups.create(Reason.MANUAL)
    content = backup.read_bytes()
    _add(services, "APRES")

    previous = services.backups.restore(backup)
    assert _names(services) == {"AVANT"}
    assert backup.read_bytes() == content  # la sauvegarde n'est pas modifiée
    assert not list(services.backups.folder().glob("*.tmp*"))
    _add(services, "TOUJOURS-UTILISABLE")

    services.backups.restore(previous)  # annulation
    assert _names(services) == {"AVANT", "APRES"}


def test_restored_data_is_on_disk(tmp_path):
    path = tmp_path / "base.db"
    conn = open_database(path)
    services = Services.create(conn)
    _add(services, "AVANT")
    backup = services.backups.create(Reason.MANUAL)
    _add(services, "APRES")
    services.backups.restore(backup)
    conn.close()
    conn = open_database(path)
    assert _names(Services.create(conn)) == {"AVANT"}
    conn.close()


def test_older_schema_is_upgraded_without_touching_the_backup(services, tmp_path):
    old = tmp_path / "ancienne é#1.db"  # caractères spéciaux dans le nom
    conn = sqlite3.connect(old)
    migrate(conn, load_migrations()[:5])
    conn.execute("INSERT INTO equipment (name, type) VALUES ('VIEUX', 'SERVER')")
    conn.commit()
    conn.close()

    services.backups.restore(old)
    assert _names(services) == {"VIEUX"}
    assert services.settings.info().schema_version == load_migrations()[-1].version
    assert services.backups.inspect(old).schema_version == 5


def _foreign_file(tmp_path):
    path = tmp_path / "autre.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE t (x)")
    conn.commit()
    conn.close()
    return path


def _newer_file(tmp_path):
    path = tmp_path / "future.db"
    open_database(path).close()
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version = 999")
    conn.close()
    return path


def _text_file(tmp_path):
    path = tmp_path / "texte.db"
    path.write_text("ceci n'est pas une base " * 100, encoding="utf-8")
    return path


@pytest.mark.parametrize("make, message", [
    (_foreign_file, "n'est pas une base Network Manager"),
    (_newer_file, "version plus récente"),
    (_text_file, "n'est pas une sauvegarde lisible"),
    (lambda tmp_path: tmp_path / "absente.db", "n'est pas une sauvegarde lisible"),
])
def test_unusable_files_are_refused_and_change_nothing(services, tmp_path, make, message):
    _add(services, "INTACT")
    path = make(tmp_path)
    with pytest.raises(BackupError, match=message):
        services.backups.restore(path)
    assert _names(services) == {"INTACT"}
    assert services.backups.list() == []
    assert not (tmp_path / "absente.db").exists()


def test_restore_is_cancelled_when_the_current_base_cannot_be_saved(services, tmp_path, monkeypatch):
    backup = services.settings.backup(tmp_path / "copie.db")
    _add(services, "INTACT")

    def fail(reason):
        raise BackupError("disque plein")

    monkeypatch.setattr(services.backups, "create", fail)
    with pytest.raises(BackupError, match="disque plein"):
        services.backups.restore(backup)
    assert _names(services) == {"INTACT"}


def test_demo_and_real_data_are_never_mixed(services, tmp_path, monkeypatch):
    real = services.settings.backup(tmp_path / "reelle.db")
    conn = demo.open_demo_database(tmp_path / "demo" / "network-manager.db")
    demo_services = Services.create(conn)
    demo_backup = demo_services.backups.create(Reason.MANUAL)
    with pytest.raises(BackupError, match="vient de la démonstration"):
        services.backups.restore(demo_backup)
    with pytest.raises(BackupError, match="dans la démonstration"):
        demo_services.backups.restore(real)
    conn.close()
    demo.open_demo_database(tmp_path / "demo" / "network-manager.db").close()
    assert not demo_backup.exists()  # la démo repart de zéro, sauvegardes comprises


# ---------------------------------------------------------------- interface

def test_restore_from_settings_reloads_every_page(qtbot, services, tmp_path, monkeypatch):
    _add(services, "AVANT")
    services.backups.create(Reason.MANUAL)
    _add(services, "APRES")
    window = MainWindow(tmp_path / "test.db", services)
    qtbot.addWidget(window)
    window.show()
    window.show_page("settings")
    old_page = window.pages.currentWidget()

    texts = []
    monkeypatch.setattr(RestoreDialog, "confirm", lambda self, text: texts.append(text) or True)

    def choose_first(dialog):
        assert not dialog.restore_button.isEnabled()
        dialog.table.selectRow(0)
        dialog.restore_button.click()

    monkeypatch.setattr(RestoreDialog, "exec", choose_first)
    old_page.restore()
    qtbot.waitUntil(lambda: window.pages.currentWidget() is not old_page)

    assert "2 équipement(s)" in texts[0] and "1 équipement(s)" in texts[0]
    assert _names(services) == {"AVANT"}
    assert window.page_title.text() == "Paramètres"
    assert window.pages.count() == window.navigation.count()
    assert "Sauvegarde restaurée" in window.statusBar().currentMessage()


def test_refusing_the_confirmation_changes_nothing(qtbot, services, monkeypatch):
    services.backups.create(Reason.MANUAL)
    _add(services, "INTACT")
    monkeypatch.setattr(RestoreDialog, "confirm", lambda self, text: False)
    dialog = RestoreDialog(services)
    qtbot.addWidget(dialog)
    dialog.table.selectRow(0)
    dialog.restore_button.click()
    assert dialog.chosen is None and _names(services) == {"INTACT"}


def test_restore_during_a_scan_drops_the_scan(qtbot, services, tmp_path):
    """Un scan lancé avant la restauration ne doit rien écrire dans la base restaurée."""
    import time
    from ipaddress import IPv4Address, IPv4Network

    class Slow:
        name = "Simulation"

        def probe(self, address):
            time.sleep(0.02)
            return "3C:52:82:00:00:20" if address == IPv4Address("192.168.1.1") else None

    window = MainWindow(tmp_path / "test.db", services)
    qtbot.addWidget(window)
    window.show_page("discovery")
    page = window.pages.currentWidget()
    page._provider_factory, page._resolve_names, page._neighbors_provider = Slow, False, lambda: []
    page._launch(IPv4Network("192.168.1.0/24"), None, None, scheduled=False)
    window._stop_pages()
    window.reload_pages()
    window._stop_pages()  # un second arrêt (fermeture) est sans effet
    qtbot.wait(100)
    assert services.discovery.latest_scan() is None
