"""Scan ARP : pour chaque adresse IP, l'appareil présent répond-il, et avec quelle MAC ?

Rappel ARP (Address Resolution Protocol) : pour envoyer un paquet à 192.168.1.20 sur le
réseau local, un ordinateur diffuse « Qui a 192.168.1.20 ? » ; l'appareil concerné répond
« C'est moi, mon adresse MAC est AA:BB:… ». Presque tous les appareils répondent à ARP,
même ceux dont le pare-feu bloque le ping : c'est pourquoi le scan ARP est fiable en local.

Plusieurs « fournisseurs » de scan (pattern Strategy) :
- WindowsSendArpProvider : fonction SendARP de Windows, appelée via ctypes. Elle envoie une
  vraie requête ARP et ne demande NI droits administrateur NI pilote de capture (Npcap).
- LinuxArpCacheProvider : sous Linux, on provoque la résolution ARP par le système (en
  envoyant un datagramme UDP) puis on lit sa table ARP dans /proc/net/arp.
Le scanner interroge les adresses en parallèle (pool de threads) avec un nombre de
requêtes simultanées limité.
"""

from __future__ import annotations

import ctypes
import socket
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime
from ipaddress import IPv4Address
from pathlib import Path
from typing import Protocol

from network_manager.domain import mac

MAX_WORKERS = 64
DNS_WORKERS = 16


@dataclass(frozen=True)
class ArpReply:
    ip_address: str
    mac_address: str
    detected_at: str
    hostname: str | None = None
    ipv6: tuple[str, ...] = ()
    """Adresses IPv6 de la même MAC, lues dans la table des voisins du système (voir ndp.py)."""


class DiscoveryProvider(Protocol):
    """Interface commune : interroge UNE adresse et renvoie sa MAC, ou None sans réponse."""

    name: str

    def probe(self, address: IPv4Address) -> str | None: ...


class WindowsSendArpProvider:
    name = "ARP (Windows SendARP)"

    def __init__(self) -> None:
        # ctypes charge la bibliothèque système iphlpapi.dll et décrit la signature de SendARP :
        # DWORD SendARP(IPAddr DestIP, IPAddr SrcIP, PVOID pMacAddr, PULONG PhyAddrLen)
        self._send_arp = ctypes.windll.iphlpapi.SendARP  # type: ignore[attr-defined]
        self._send_arp.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        self._send_arp.restype = ctypes.c_uint32

    def probe(self, address: IPv4Address) -> str | None:
        # IPAddr attend les 4 octets dans l'ordre réseau ; sur un processeur x86 (« little
        # endian »), c'est l'entier lu octet par octet dans l'ordre inverse.
        destination = int.from_bytes(address.packed, "little")
        buffer = (ctypes.c_ubyte * 8)()
        length = ctypes.c_uint32(6)
        if self._send_arp(destination, 0, ctypes.byref(buffer), ctypes.byref(length)) != 0:
            return None  # pas de réponse (ERROR_BAD_NET_NAME) ou erreur
        if length.value != 6:
            return None
        try:
            return mac.normalize(bytes(buffer[:6]).hex())
        except ValueError:
            return None


class LinuxArpCacheProvider:
    name = "ARP (table du système Linux)"
    _ARP_TABLE = Path("/proc/net/arp")

    def probe(self, address: IPv4Address) -> str | None:
        # Un datagramme UDP vers un port quelconque oblige le système à résoudre l'adresse MAC.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            try:
                sock.sendto(b"", (str(address), 9))
            except OSError:
                return None
        time.sleep(1.0)
        for line in self._ARP_TABLE.read_text().splitlines()[1:]:
            fields = line.split()
            # Colonnes : IP, type matériel, flags (0x2 = résolue), MAC, masque, interface
            if len(fields) >= 4 and fields[0] == str(address) and fields[2] != "0x0":
                return mac.normalize(fields[3])
        return None


def default_provider() -> DiscoveryProvider:
    if sys.platform == "win32":
        return WindowsSendArpProvider()
    if sys.platform.startswith("linux"):
        return LinuxArpCacheProvider()
    raise RuntimeError("Le scan ARP n'est disponible que sous Windows et Linux pour le moment.")


def reverse_dns(ip_address: str) -> str | None:
    """Nom DNS associé à l'adresse (enregistrement PTR). Information indicative, pas garantie."""
    try:
        return socket.gethostbyaddr(ip_address)[0]
    except OSError:
        return None


ProgressCallback = Callable[[int, int], None]


def scan(addresses: list[IPv4Address], provider: DiscoveryProvider,
         progress: ProgressCallback | None = None, cancel: threading.Event | None = None,
         resolve_names: bool = True, workers: int = MAX_WORKERS) -> list[ArpReply]:
    """Interroge toutes les adresses en parallèle et renvoie les réponses, triées par IP.

    progress(fait, total) est appelé après chaque adresse ; cancel permet d'interrompre
    proprement (les requêtes en cours se terminent, les suivantes ne partent pas).
    """
    cancel = cancel or threading.Event()
    total = len(addresses)
    found: dict[IPv4Address, tuple[str, str]] = {}
    done = 0

    def task(address: IPv4Address) -> tuple[IPv4Address, str | None]:
        if cancel.is_set():
            return address, None
        return address, provider.probe(address)

    with ThreadPoolExecutor(max_workers=min(workers, MAX_WORKERS)) as pool:
        futures = [pool.submit(task, address) for address in addresses]
        for future in as_completed(futures):
            if future.cancelled():  # tâche annulée avant d'avoir démarré : pas de résultat à lire
                continue
            address, mac_address = future.result()
            if mac_address:
                found[address] = (mac_address, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
            done += 1
            if progress:
                progress(done, total)
            if cancel.is_set():
                for pending in futures:
                    pending.cancel()

    names: dict[IPv4Address, str | None] = {}
    if resolve_names and found and not cancel.is_set():
        with ThreadPoolExecutor(max_workers=DNS_WORKERS) as pool:
            names = dict(zip(found, pool.map(lambda a: reverse_dns(str(a)), found)))

    return [
        ArpReply(str(address), mac_address, detected_at, names.get(address))
        for address, (mac_address, detected_at) in sorted(found.items())
    ]
