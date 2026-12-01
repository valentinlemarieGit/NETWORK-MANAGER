"""Identification du constructeur à partir de l'adresse MAC.

Les 3 premiers octets d'une MAC (OUI, Organizationally Unique Identifier) sont attribués
par l'IEEE à un fabricant : 00:1A:2B -> « Ayecom Technology Co., Ltd. ».
La base (resources/oui.tsv.gz) est générée par tools/update_oui.py.
"""

from __future__ import annotations

import gzip
from functools import cache
from importlib.resources import files

from network_manager.domain import mac

RANDOM_MAC_LABEL = "Adresse aléatoire"


@cache
def _database() -> dict[str, str]:
    """Chargée une seule fois, au premier besoin (environ 40 000 entrées en mémoire)."""
    path = files("network_manager").joinpath("resources", "oui.tsv.gz")
    with path.open("rb") as raw, gzip.open(raw, "rt", encoding="utf-8") as lines:
        return dict(line.rstrip("\n").split("\t", 1) for line in lines if "\t" in line)


def vendor(mac_address: str | None) -> str | None:
    """Constructeur de la carte réseau, ou None s'il est inconnu.

    Une adresse « administrée localement » (aléatoire) n'a pas de constructeur : son
    préfixe ne correspond à aucun fabricant, on l'indique explicitement.
    """
    if not mac_address:
        return None
    normalized = mac.normalize(mac_address)
    if mac.is_locally_administered(normalized):
        return RANDOM_MAC_LABEL
    return _database().get(normalized.replace(":", "")[:6])


def size() -> int:
    return len(_database())
