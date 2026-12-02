"""Calculs d'adressage IPv4, basés sur le module standard « ipaddress ».

Rappels :
- 192.168.1.0/24 : les 24 premiers bits identifient le réseau, les 8 derniers l'hôte.
- Masque /24 = 255.255.255.0 ; 2^(32-24) = 256 adresses.
- La première adresse (192.168.1.0) désigne le réseau, la dernière (192.168.1.255) est
  la diffusion (broadcast) : il reste 254 adresses utilisables pour les hôtes.
- Cas particuliers : /31 (liaison point à point, RFC 3021) a 2 adresses utilisables,
  /32 désigne une seule machine.
"""

import ipaddress
import re
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network, IPv6Address

MIN_PREFIX_LENGTH = 8


def parse_network(text: str) -> IPv4Network:
    """Convertit « 192.168.1.0/24 » en objet réseau, avec des messages d'erreur explicites."""
    value = (text or "").strip()
    if not value:
        raise ValueError("Adresse réseau obligatoire (ex. 192.168.1.0/24)")
    if "/" not in value:
        raise ValueError("Précisez la longueur du masque (ex. 192.168.1.0/24)")
    try:
        network = IPv4Network(value, strict=True)
    except ipaddress.NetmaskValueError as exc:
        raise ValueError("Masque invalide (ex. /24 ou /255.255.255.0)") from exc
    except ValueError as exc:
        # strict=True refuse « 192.168.1.15/24 » (bits d'hôte non nuls). On calcule
        # le bon réseau pour le suggérer à l'utilisateur.
        try:
            corrected = IPv4Network(value, strict=False)
        except ValueError:
            raise ValueError("Notation CIDR invalide (ex. 192.168.1.0/24)") from exc
        raise ValueError(f"{value} désigne un hôte, pas un réseau : utilisez {corrected}") from exc

    if network.prefixlen < MIN_PREFIX_LENGTH:
        raise ValueError(f"Réseau trop large : masque /{MIN_PREFIX_LENGTH} minimum")
    return network


def parse_address(text: str) -> IPv4Address:
    value = (text or "").strip()
    try:
        return IPv4Address(value)
    except ValueError as exc:
        raise ValueError(f"Adresse IPv4 invalide : « {value} »") from exc


def parse_address_list(text: str) -> list[str]:
    """« 192.168.1.1, 8.8.8.8 » -> ["192.168.1.1", "8.8.8.8"] (séparateurs : virgule,
    point-virgule ou espace ; doublons supprimés, ordre conservé)."""
    addresses: list[str] = []
    for part in re.split(r"[,;\s]+", (text or "").strip()):
        if part:
            address = str(parse_address(part))
            if address not in addresses:
                addresses.append(address)
    return addresses


MAX_IPV6_PER_INTERFACE = 10


def parse_ipv6(text: str) -> IPv6Address:
    """Adresse IPv6 attribuable à une interface. L'éventuel « %interface » (zone) est ignoré."""
    value = (text or "").strip().split("%")[0]
    try:
        address = IPv6Address(value)
    except ValueError as exc:
        try:
            IPv4Address(value)
        except ValueError:
            raise ValueError(f"Adresse IPv6 invalide : « {value} »") from exc
        raise ValueError(f"{value} est une adresse IPv4 : saisissez-la dans le champ « Adresse IP »") from exc
    if address.is_multicast:
        raise ValueError(f"{address} est une adresse de groupe (multicast), pas celle d'une interface")
    if address.is_unspecified or address.is_loopback:
        raise ValueError(f"{address} ne peut pas être attribuée à une interface")
    if address.ipv4_mapped:
        raise ValueError(f"{address} est une adresse IPv4 écrite en IPv6 : saisissez {address.ipv4_mapped}")
    return address


def parse_ipv6_list(text: str) -> list[str]:
    """« 2a01:cb00::10, fe80::1 » -> ["2a01:cb00::10", "fe80::1"] : forme courte normalisée,
    doublons supprimés, ordre conservé (séparateurs : virgule, point-virgule, espace, retour à la ligne)."""
    addresses: list[str] = []
    for part in re.split(r"[,;\s]+", (text or "").strip()):
        if part:
            address = parse_ipv6(part).compressed
            if address not in addresses:
                addresses.append(address)
    if len(addresses) > MAX_IPV6_PER_INTERFACE:
        raise ValueError(f"{MAX_IPV6_PER_INTERFACE} adresses IPv6 au maximum par interface")
    return addresses


def ipv6_kind(address: str) -> str:
    """Nature d'une adresse IPv6, pour l'affichage."""
    value = IPv6Address(address)
    if value.is_link_local:
        return "locale au lien"
    if value in ipaddress.IPv6Network("fc00::/7"):
        return "privée (ULA)"
    return "publique"


def is_link_local_v6(address: str) -> bool:
    """fe80::/10 : valable uniquement sur le segment local. Deux appareils de deux réseaux
    différents peuvent avoir la même : on ne la considère donc jamais comme un doublon."""
    return IPv6Address(address).is_link_local


def is_usable_host(address: IPv4Address, network: IPv4Network) -> bool:
    """Vrai si l'adresse peut être attribuée à un hôte de ce réseau."""
    if address not in network:
        return False
    if network.prefixlen >= 31:
        return True
    return address not in (network.network_address, network.broadcast_address)


@dataclass(frozen=True)
class NetworkInfo:
    network: IPv4Network
    netmask: IPv4Address
    broadcast: IPv4Address | None
    first_host: IPv4Address
    last_host: IPv4Address
    usable_hosts: int

    @property
    def total_addresses(self) -> int:
        return self.network.num_addresses


def describe(network: IPv4Network) -> NetworkInfo:
    """Calcule les caractéristiques affichées pour un réseau."""
    if network.prefixlen == 32:
        address = network.network_address
        return NetworkInfo(network, network.netmask, None, address, address, 1)
    if network.prefixlen == 31:
        return NetworkInfo(network, network.netmask, None,
                           network.network_address, network.broadcast_address, 2)
    return NetworkInfo(
        network=network,
        netmask=network.netmask,
        broadcast=network.broadcast_address,
        first_host=network.network_address + 1,
        last_host=network.broadcast_address - 1,
        usable_hosts=network.num_addresses - 2,
    )
