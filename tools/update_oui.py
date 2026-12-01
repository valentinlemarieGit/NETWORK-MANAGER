"""Convertit le registre OUI de l'IEEE (oui.csv) en fichier compact pour l'application.

Usage (le site de l'IEEE refuse parfois les clients automatisés : téléchargez oui.csv
avec un navigateur depuis https://standards-oui.ieee.org/oui/oui.csv) :

    uv run python tools/update_oui.py chemin/vers/oui.csv

Résultat : src/network_manager/resources/oui.tsv.gz, une ligne « AABBCC<TAB>Constructeur »
par préfixe, triée et compressée (environ 4 Mo -> moins de 1 Mo).
"""

import csv
import gzip
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "src" / "network_manager" / "resources" / "oui.tsv.gz"


def main(source: str) -> None:
    entries: dict[str, str] = {}
    with open(source, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            prefix = row["Assignment"].strip().upper()
            name = " ".join(row["Organization Name"].split())
            if len(prefix) == 6 and name:
                entries[prefix] = name

    with gzip.open(TARGET, "wt", encoding="utf-8", compresslevel=9) as out:
        for prefix in sorted(entries):
            out.write(f"{prefix}\t{entries[prefix]}\n")
    print(f"{len(entries)} préfixes écrits dans {TARGET} ({TARGET.stat().st_size // 1024} Ko)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
