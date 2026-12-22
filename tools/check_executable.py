"""Essaie l'archive Windows comme le ferait un utilisateur : décompresser, lancer, fermer.

    uv run python tools/check_executable.py dist/NetworkManager-0.2.3-windows.zip

L'exécutable est lancé en mode démonstration, dans un dossier de données temporaire. Le script
vérifie que la fenêtre reste ouverte, que la base de démonstration est complète et que
l'application s'arrête proprement. Il détecte un fichier oublié par PyInstaller, que les tests
(lancés depuis le code source) ne peuvent pas voir.
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from contextlib import closing
from pathlib import Path

START_TIMEOUT = 60
READY = "Base de démonstration créée"
STOPPED = "Arrêt de l'application"


def check(archive: Path) -> None:
    # ignore_cleanup_errors : Windows peut garder un fichier verrouillé quelques instants.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        with zipfile.ZipFile(archive) as content:
            content.extractall(folder)
        data = Path(folder) / "donnees"
        log = data / "logs" / "network-manager.log"
        process = subprocess.Popen([Path(folder) / "NetworkManager" / "NetworkManager.exe", "--demo"],
                                   env=os.environ | {"NETWORK_MANAGER_DATA_DIR": str(data)})
        try:
            _wait(process, lambda: log.exists() and READY in log.read_text(encoding="utf-8"), log)
            time.sleep(5)  # la fenêtre se construit après la base : elle doit rester ouverte
            if process.poll() is not None:
                raise RuntimeError(f"L'application s'est arrêtée (code {process.returncode})\n{_tail(log)}")
            with closing(sqlite3.connect(data / "demo" / "network-manager.db")) as conn:
                equipment = conn.execute("SELECT count(*) FROM equipment").fetchone()[0]
            if equipment == 0:
                raise RuntimeError("La base de démonstration est vide")
            # Sans /F, taskkill demande la fermeture de la fenêtre, comme un clic sur la croix.
            subprocess.run(["taskkill", "/PID", str(process.pid)], check=True, capture_output=True)
            code = process.wait(timeout=20)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        text = log.read_text(encoding="utf-8")
        if code != 0 or STOPPED not in text or " ERROR " in text:
            raise RuntimeError(f"Arrêt anormal (code {code})\n{_tail(log)}")
        print(f"{archive.name} : démarrage, démonstration ({equipment} équipements) et arrêt corrects")


def _wait(process: subprocess.Popen, ready, log: Path) -> None:
    deadline = time.monotonic() + START_TIMEOUT
    while not ready():
        if process.poll() is not None:
            raise RuntimeError(f"L'application n'a pas démarré (code {process.returncode})\n{_tail(log)}")
        if time.monotonic() > deadline:
            raise RuntimeError(f"Pas de démarrage après {START_TIMEOUT} s\n{_tail(log)}")
        time.sleep(0.5)


def _tail(log: Path) -> str:
    return "\n".join(log.read_text(encoding="utf-8").splitlines()[-15:]) if log.exists() else "(aucun journal)"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        sys.exit("Usage : check_executable.py <archive.zip>")
    check(Path(sys.argv[1]))
