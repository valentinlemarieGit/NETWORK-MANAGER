"""Prépare le texte d'une Release GitHub à partir du CHANGELOG (utilisé par GitHub Actions).

    uv run python tools/release_notes.py v0.2.3 dist/NetworkManager-0.2.3-windows.zip notes.md

Le script REFUSE de continuer (et la Release n'est donc pas publiée) si le numéro du tag n'est
pas le même partout (pyproject.toml, __init__.py, nom de l'archive), ou si le CHANGELOG n'a
pas de section pour cette version. L'empreinte SHA-256 est calculée sur l'archive réelle.
"""

from __future__ import annotations

import hashlib
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ReleaseError(Exception):
    """La version n'est pas prête à être publiée."""


def changelog_section(changelog: str, version: str) -> str:
    """Contenu de « ## [version] — date », jusqu'à la version précédente."""
    match = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog, re.MULTILINE | re.DOTALL)
    if match is None or not match[1].strip():
        raise ReleaseError(f"CHANGELOG.md : section « ## [{version}] — date » absente ou vide")
    return match[1].strip()


def check_versions(root: Path, version: str) -> None:
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    init = (root / "src/network_manager/__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "(.+)"', init, re.MULTILINE)
    for name, found in (("pyproject.toml", project), ("__init__.py", match[1] if match else None)):
        if found != version:
            raise ReleaseError(f"{name} indique la version {found}, le tag la version {version}")


def build_notes(root: Path, tag: str, archive: Path) -> str:
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ReleaseError(f"Tag « {tag} » invalide : la forme attendue est v0.2.3")
    version = tag[1:]
    check_versions(root, version)
    if archive.name != f"NetworkManager-{version}-windows.zip":
        raise ReleaseError(f"Archive inattendue : {archive.name}")
    section = changelog_section((root / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest().upper()
    return f"""Outil de bureau Windows pour inventorier, découvrir et cartographier une infrastructure réseau : \
local, sans serveur ni base de données à installer.

## Essayer en 1 minute

Téléchargez `{archive.name}`, décompressez, lancez `NetworkManager.exe`, puis \
**Paramètres → Lancer la démonstration** : une base fictive complète s'ouvre dans une seconde \
fenêtre, sans toucher à vos données.

## Nouveautés de la {version}

{section}

## À savoir

- Une base existante est mise à jour automatiquement si nécessaire : faites une copie avant \
(Paramètres → Sauvegarder une copie).
- L'exécutable n'est pas signé : Windows SmartScreen peut afficher un avertissement \
(« Informations complémentaires » puis « Exécuter quand même »).

Empreinte SHA-256 de l'archive :
`{digest}`
"""


def main() -> None:
    sys.stderr.reconfigure(encoding="utf-8")
    if len(sys.argv) != 4:
        sys.exit("Usage : release_notes.py <tag> <archive.zip> <notes.md>")
    try:
        notes = build_notes(ROOT, sys.argv[1], Path(sys.argv[2]))
    except (ReleaseError, OSError) as exc:
        sys.exit(f"Release refusée. {exc}")
    Path(sys.argv[3]).write_text(notes, encoding="utf-8")


if __name__ == "__main__":
    main()
