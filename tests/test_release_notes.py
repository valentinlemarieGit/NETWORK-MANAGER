"""Texte des Releases : repris du CHANGELOG, et refus d'une version incohérente."""

import hashlib
import importlib.util
from pathlib import Path

import pytest

from network_manager import __version__

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("release_notes", ROOT / "tools" / "release_notes.py")
release_notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_notes)

CHANGELOG = """# Journal

## [Non publié]

- Pas encore sorti.

## [1.2.3] — 2026-12-22

### Ajouts

- **Nouveauté** de la 1.2.3.

## [1.2.2] — 2026-12-01

- Ancienne nouveauté.
"""


@pytest.fixture
def project(tmp_path):
    (tmp_path / "src/network_manager").mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n', encoding="utf-8")
    (tmp_path / "src/network_manager/__init__.py").write_text('__version__ = "1.2.3"\n', encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    archive = tmp_path / "NetworkManager-1.2.3-windows.zip"
    archive.write_bytes(b"archive")
    return tmp_path, archive


def test_notes_contain_only_this_version_and_the_real_digest(project):
    root, archive = project
    notes = release_notes.build_notes(root, "v1.2.3", archive)
    assert "**Nouveauté** de la 1.2.3" in notes
    assert "Ancienne nouveauté" not in notes and "Pas encore sorti" not in notes
    assert hashlib.sha256(b"archive").hexdigest().upper() in notes


@pytest.mark.parametrize("tag", ["1.2.3", "v1.2", "v1.2.3-beta", "main"])
def test_malformed_tags_are_refused(project, tag):
    root, archive = project
    with pytest.raises(release_notes.ReleaseError, match="invalide"):
        release_notes.build_notes(root, tag, archive)


@pytest.mark.parametrize("file, message", [
    ("pyproject.toml", "pyproject.toml indique"),
    ("src/network_manager/__init__.py", "__init__.py indique"),
    ("CHANGELOG.md", "CHANGELOG.md : section"),
])
def test_forgotten_version_number_blocks_the_release(project, file, message):
    root, archive = project
    path = root / file
    path.write_text(path.read_text(encoding="utf-8").replace("1.2.3", "1.2.2"), encoding="utf-8")
    with pytest.raises(release_notes.ReleaseError, match=message):
        release_notes.build_notes(root, "v1.2.3", archive)


def test_wrong_archive_is_refused(project):
    root, archive = project
    with pytest.raises(release_notes.ReleaseError, match="Archive inattendue"):
        release_notes.build_notes(root, "v1.2.3", archive.rename(root / "NetworkManager-1.2.2-windows.zip"))


def test_the_project_itself_is_consistent():
    """Le vrai dépôt : même numéro partout, et une section dans le CHANGELOG."""
    release_notes.check_versions(ROOT, __version__)
    assert release_notes.changelog_section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), __version__)
