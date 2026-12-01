from network_manager import paths


def test_data_dir_can_be_overridden(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.DATA_DIR_ENV, str(tmp_path))
    assert paths.data_dir() == tmp_path
    assert paths.database_path() == tmp_path / "network-manager.db"
    assert paths.logs_dir() == tmp_path / "logs"
