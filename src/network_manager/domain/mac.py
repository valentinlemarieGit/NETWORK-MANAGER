"""Adresses MAC (identifiant matériel d'une carte réseau, 48 bits = 6 octets).

Une même adresse s'écrit de plusieurs façons selon les systèmes :
  Windows : AA-BB-CC-DD-EE-FF   Linux : aa:bb:cc:dd:ee:ff   Cisco : aabb.ccdd.eeff
On la normalise en AA:BB:CC:DD:EE:FF pour pouvoir comparer et détecter les doublons.

Deux bits du premier octet ont une signification :
- bit 0 (« multicast ») : 1 = adresse de groupe, jamais celle d'une carte réseau ;
- bit 1 (« locally administered ») : 1 = adresse fixée par logiciel et non par le fabricant.
  C'est le cas des adresses ALÉATOIRES des smartphones et de Windows (confidentialité) :
  elles peuvent changer, on ne peut donc pas s'y fier pour identifier un appareil.
"""

import re

_HEX_ONLY = re.compile(r"^[0-9A-F]{12}$")


def normalize(text: str) -> str:
    """« aa-bb-cc-dd-ee-ff », « aabb.ccdd.eeff »… -> « AA:BB:CC:DD:EE:FF »."""
    value = (text or "").strip().upper()
    digits = re.sub(r"[:\-.\s]", "", value)
    if not _HEX_ONLY.match(digits):
        raise ValueError(f"Adresse MAC invalide : « {text.strip()} » (ex. AA:BB:CC:DD:EE:FF)")
    mac = ":".join(digits[i:i + 2] for i in range(0, 12, 2))
    if is_multicast(mac):
        raise ValueError(f"{mac} est une adresse de groupe (multicast), pas celle d'une carte réseau")
    return mac


def first_octet(mac: str) -> int:
    return int(mac[:2], 16)


def is_multicast(mac: str) -> bool:
    return bool(first_octet(mac) & 0b01)


def is_locally_administered(mac: str) -> bool:
    """Vrai pour une adresse aléatoire ou fixée par logiciel (non attribuée par le fabricant)."""
    return bool(first_octet(mac) & 0b10)


def oui(mac: str) -> str:
    """Les 3 premiers octets identifient le fabricant (OUI), ex. « AA:BB:CC »."""
    return mac[:8]
