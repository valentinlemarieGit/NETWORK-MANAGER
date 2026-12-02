"""Voisins IPv6 : lecture de la « table des voisins » du système (NDP, l'équivalent IPv6 d'ARP).

Pourquoi ne pas scanner comme en IPv4 ?
Un réseau IPv6 /64 contient 18 446 744 073 709 551 616 adresses : impossible de les essayer
une par une. En revanche, le système mémorise les voisins avec lesquels il a échangé
récemment (Neighbor Discovery Protocol, RFC 4861) : adresse IPv6 -> adresse MAC.
On lit cette table, sans rien envoyer sur le réseau, puis on rattache chaque adresse IPv6
à l'appareil détecté en IPv4 qui a la même MAC.

Limite : seuls les appareils qui ont communiqué récemment en IPv6 avec ce PC y figurent
(la box, presque toujours ; les autres appareils, selon leur activité).
"""

from __future__ import annotations

import ctypes
import logging
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from ipaddress import IPv6Address

log = logging.getLogger(__name__)

AF_INET6 = 23  # valeur Windows
# États NDP retenus : le voisin a répondu récemment ou est configuré de façon permanente.
# (0 injoignable, 1 incomplet, 2 sonde en cours, 3 délai, 4 périmé, 5 joignable, 6 permanent)
USABLE_STATES = {3, 4, 5, 6}


@dataclass(frozen=True)
class Ipv6Neighbor:
    address: str
    mac_address: str


NeighborsProvider = Callable[[], list[Ipv6Neighbor]]


def _keep(address: IPv6Address, mac_address: str) -> bool:
    """Écarte les adresses de groupe, les MAC nulles et les MAC multicast (33:33:…)."""
    if address.is_multicast or address.is_unspecified or address.is_loopback:
        return False
    first = int(mac_address[:2], 16)
    return mac_address != "00:00:00:00:00:00" and not first & 1


# ---------------------------------------------------------------- Windows : GetIpNetTable2

class _SockaddrIn6(ctypes.Structure):
    _fields_ = [("family", ctypes.c_ushort), ("port", ctypes.c_ushort), ("flowinfo", ctypes.c_ulong),
                ("addr", ctypes.c_ubyte * 16), ("scope_id", ctypes.c_ulong)]


class _SockaddrInet(ctypes.Union):
    _fields_ = [("ipv6", _SockaddrIn6), ("family", ctypes.c_ushort), ("raw", ctypes.c_ubyte * 28)]


class _MibIpnetRow2(ctypes.Structure):
    """Une ligne de la table des voisins (structure MIB_IPNET_ROW2 de netioapi.h, 88 octets)."""

    _fields_ = [("address", _SockaddrInet), ("interface_index", ctypes.c_ulong),
                ("interface_luid", ctypes.c_ulonglong), ("physical_address", ctypes.c_ubyte * 32),
                ("physical_address_length", ctypes.c_ulong), ("state", ctypes.c_int),
                ("flags", ctypes.c_ubyte), ("reachability_time", ctypes.c_ulong)]


class _MibIpnetTable2(ctypes.Structure):
    _fields_ = [("count", ctypes.c_ulong), ("rows", _MibIpnetRow2 * 1)]


def windows_neighbors() -> list[Ipv6Neighbor]:
    """Table des voisins IPv6 de Windows (API GetIpNetTable2 d'iphlpapi.dll, sans droits administrateur)."""
    iphlpapi = ctypes.windll.iphlpapi  # type: ignore[attr-defined]
    table = ctypes.POINTER(_MibIpnetTable2)()
    status = iphlpapi.GetIpNetTable2(AF_INET6, ctypes.byref(table))
    if status != 0:
        raise OSError(f"GetIpNetTable2 a échoué (code {status})")
    try:
        count = table.contents.count
        rows = ctypes.cast(ctypes.addressof(table.contents.rows), ctypes.POINTER(_MibIpnetRow2 * count)).contents
        neighbors = []
        for row in rows:
            if row.state not in USABLE_STATES or row.physical_address_length != 6:
                continue
            address = IPv6Address(bytes(row.address.ipv6.addr))
            mac_address = ":".join(f"{b:02X}" for b in row.physical_address[:6])
            if _keep(address, mac_address):
                neighbors.append(Ipv6Neighbor(address.compressed, mac_address))
        return neighbors
    finally:
        iphlpapi.FreeMibTable(table)


# ---------------------------------------------------------------- Linux : ip -6 neigh

def linux_neighbors() -> list[Ipv6Neighbor]:
    """« fe80::1 dev eth0 lladdr aa:bb:cc:dd:ee:ff router REACHABLE » -> voisin."""
    output = subprocess.run(["ip", "-6", "neigh", "show"], capture_output=True, text=True, timeout=5).stdout
    neighbors = []
    for line in output.splitlines():
        parts = line.split()
        if "lladdr" not in parts or parts[-1] in ("FAILED", "INCOMPLETE"):
            continue
        address = IPv6Address(parts[0].split("%")[0])
        mac_address = parts[parts.index("lladdr") + 1].upper()
        if _keep(address, mac_address):
            neighbors.append(Ipv6Neighbor(address.compressed, mac_address))
    return neighbors


def read_neighbors() -> list[Ipv6Neighbor]:
    """Voisins IPv6 du système. En cas de problème, liste vide : l'IPv6 est un complément,
    il ne doit jamais faire échouer un scan IPv4."""
    try:
        if sys.platform == "win32":
            return windows_neighbors()
        if sys.platform.startswith("linux"):
            return linux_neighbors()
    except Exception as exc:  # noqa: BLE001
        log.warning("Lecture de la table des voisins IPv6 impossible : %s", exc)
    return []


def by_mac(neighbors: list[Ipv6Neighbor]) -> dict[str, list[str]]:
    """MAC -> adresses IPv6 (publiques et privées d'abord, locales au lien fe80:: ensuite)."""
    grouped: dict[str, list[str]] = {}
    for neighbor in neighbors:
        addresses = grouped.setdefault(neighbor.mac_address, [])
        if neighbor.address not in addresses:
            addresses.append(neighbor.address)
    return {mac: sorted(addresses, key=lambda a: (IPv6Address(a).is_link_local, a))
            for mac, addresses in grouped.items()}
