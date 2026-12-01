"""Tests des calculs d'adressage IPv4."""

from ipaddress import IPv4Address, IPv4Network

import pytest

from network_manager.domain import ip


def test_parse_network_accepts_cidr_and_dotted_mask():
    assert ip.parse_network(" 192.168.1.0/24 ") == IPv4Network("192.168.1.0/24")
    assert ip.parse_network("10.0.0.0/255.255.0.0") == IPv4Network("10.0.0.0/16")


def test_parse_network_suggests_network_address_for_host_address():
    with pytest.raises(ValueError, match="utilisez 192.168.1.0/24"):
        ip.parse_network("192.168.1.15/24")


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("", "obligatoire"),
        ("192.168.1.0", "longueur du masque"),
        ("192.168.1.0/33", "Masque invalide"),
        ("300.1.1.0/24", "CIDR invalide"),
        ("10.0.0.0/7", "trop large"),
    ],
)
def test_parse_network_rejects_invalid_values(value, message):
    with pytest.raises(ValueError, match=message):
        ip.parse_network(value)


def test_parse_address_list_splits_and_deduplicates():
    assert ip.parse_address_list("192.168.1.1, 8.8.8.8;8.8.8.8  1.1.1.1") == [
        "192.168.1.1", "8.8.8.8", "1.1.1.1",
    ]
    assert ip.parse_address_list("   ") == []
    with pytest.raises(ValueError, match="invalide"):
        ip.parse_address_list("8.8.8.8, dns.local")


def test_describe_slash_24():
    info = ip.describe(IPv4Network("192.168.1.0/24"))
    assert str(info.netmask) == "255.255.255.0"
    assert str(info.broadcast) == "192.168.1.255"
    assert str(info.first_host) == "192.168.1.1"
    assert str(info.last_host) == "192.168.1.254"
    assert info.usable_hosts == 254
    assert info.total_addresses == 256


@pytest.mark.parametrize(("cidr", "usable"), [("10.0.0.0/30", 2), ("10.0.0.0/31", 2), ("10.0.0.1/32", 1)])
def test_describe_small_networks(cidr, usable):
    assert ip.describe(IPv4Network(cidr)).usable_hosts == usable


def test_is_usable_host_excludes_network_and_broadcast():
    net = IPv4Network("192.168.1.0/24")
    assert ip.is_usable_host(IPv4Address("192.168.1.1"), net)
    assert not ip.is_usable_host(IPv4Address("192.168.1.0"), net)
    assert not ip.is_usable_host(IPv4Address("192.168.1.255"), net)
    assert not ip.is_usable_host(IPv4Address("192.168.2.1"), net)
