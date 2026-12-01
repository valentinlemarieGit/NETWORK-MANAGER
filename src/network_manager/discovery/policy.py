"""Règles de sécurité du scan : QUOI a-t-on le droit d'interroger ?

1. Uniquement des plages privées (RFC 1918) : jamais d'adresses Internet.
2. Uniquement le réseau local d'une interface de la machine : ARP ne fonctionne que sur le
   même segment de niveau 2. Pour une adresse située derrière un routeur, le système
   ferait une requête ARP vers la PASSERELLE, et on obtiendrait l'adresse MAC du routeur
   pour toutes les adresses : des résultats faux. On refuse donc ces plages.
3. Taille limitée (/22 = 1 022 adresses au plus) pour garder un scan court et discret.
"""

from __future__ import annotations

from collections.abc import Iterable
from ipaddress import IPv4Address, IPv4Network

from network_manager.domain import ip

# Plages réservées aux réseaux privés (RFC 1918).
PRIVATE_RANGES = (
    IPv4Network("10.0.0.0/8"),
    IPv4Network("172.16.0.0/12"),
    IPv4Network("192.168.0.0/16"),
)
MAX_PREFIX_LENGTH = 22
MAX_HOSTS = 2 ** (32 - MAX_PREFIX_LENGTH) - 2


class ScanNotAllowed(ValueError):
    """La plage demandée ne respecte pas les règles de scan."""


def is_private(network: IPv4Network) -> bool:
    return any(network.subnet_of(private) for private in PRIVATE_RANGES)


def validate(cidr: str, local_networks: Iterable[IPv4Network]) -> IPv4Network:
    """Vérifie la plage demandée et renvoie le réseau à scanner, ou lève ScanNotAllowed."""
    try:
        network = ip.parse_network(cidr)
    except ValueError as exc:
        raise ScanNotAllowed(str(exc)) from exc

    if not is_private(network):
        raise ScanNotAllowed(
            f"{network} n'est pas une plage privée (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16) : "
            "seuls les réseaux locaux peuvent être scannés."
        )
    if network.prefixlen < MAX_PREFIX_LENGTH:
        raise ScanNotAllowed(
            f"Plage trop large ({network.num_addresses} adresses) : /{MAX_PREFIX_LENGTH} maximum, "
            f"soit {MAX_HOSTS} adresses."
        )
    local_networks = list(local_networks)
    if not any(network.subnet_of(local) for local in local_networks):
        known = ", ".join(str(n) for n in local_networks) or "aucun"
        raise ScanNotAllowed(
            f"{network} n'est pas un réseau local de cette machine (réseaux locaux : {known}). "
            "Le scan ARP ne voit que le segment réseau auquel l'ordinateur est directement relié."
        )
    return network


def hosts(network: IPv4Network) -> list[IPv4Address]:
    """Adresses à interroger : toutes sauf l'adresse de réseau et de diffusion."""
    return list(network.hosts())
