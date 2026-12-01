"""Interfaces réseau de la machine locale (cartes Ethernet, Wi-Fi…)."""

from __future__ import annotations

import socket
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Interface, IPv4Network

import psutil

from network_manager.discovery import policy


@dataclass(frozen=True)
class LocalInterface:
    name: str
    address: IPv4Address
    netmask: IPv4Address
    mac_address: str | None
    is_up: bool

    @property
    def network(self) -> IPv4Network:
        """Réseau de l'interface : 192.168.1.15 / 255.255.255.0 -> 192.168.1.0/24."""
        return IPv4Interface(f"{self.address}/{self.netmask}").network

    @property
    def suggested_range(self) -> IPv4Network:
        """Plage proposée par défaut : le réseau de l'interface, ramené à un /24 autour de
        l'adresse si le réseau dépasse la taille maximale autorisée pour un scan."""
        if self.network.prefixlen >= policy.MAX_PREFIX_LENGTH:
            return self.network
        return IPv4Interface(f"{self.address}/24").network

    @property
    def scannable(self) -> bool:
        return self.is_up and policy.is_private(self.network)

    @property
    def label(self) -> str:
        return f"{self.name} — {self.address}/{self.network.prefixlen}"


def list_local_interfaces() -> list[LocalInterface]:
    """Interfaces IPv4 actives, hors boucle locale (127.x) et adresses automatiques (169.254.x)."""
    stats = psutil.net_if_stats()
    result = []
    for name, addresses in psutil.net_if_addrs().items():
        mac_address = next((a.address for a in addresses if a.family == psutil.AF_LINK), None)
        for item in addresses:
            if item.family != socket.AF_INET or not item.netmask:
                continue
            address = IPv4Address(item.address)
            if address.is_loopback or address.is_link_local:
                continue
            result.append(LocalInterface(
                name=name,
                address=address,
                netmask=IPv4Address(item.netmask),
                mac_address=mac_address.replace("-", ":").upper() if mac_address else None,
                is_up=bool(stats.get(name) and stats[name].isup),
            ))
    # Interfaces utilisables en premier
    return sorted(result, key=lambda i: (not i.scannable, i.name.lower()))
