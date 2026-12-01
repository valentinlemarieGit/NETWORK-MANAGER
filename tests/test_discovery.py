"""Tests de la couche découverte : règles de scan, scanner parallèle, constructeurs."""

import threading
from ipaddress import IPv4Address, IPv4Network

import pytest

from network_manager.discovery import oui, policy
from network_manager.discovery.arp import scan

LOCAL = [IPv4Network("192.168.1.0/24")]


class FakeProvider:
    """Fournisseur de test : un « réseau » simulé, sans aucun paquet envoyé."""

    name = "Simulation"

    def __init__(self, devices: dict[str, str]) -> None:
        self.devices = devices
        self.probed: list[str] = []
        self._lock = threading.Lock()

    def probe(self, address: IPv4Address) -> str | None:
        with self._lock:
            self.probed.append(str(address))
        return self.devices.get(str(address))


# ---------------------------------------------------------------- règles de scan

def test_policy_accepts_local_private_range():
    assert policy.validate("192.168.1.0/24", LOCAL) == IPv4Network("192.168.1.0/24")
    assert policy.validate("192.168.1.128/25", LOCAL) == IPv4Network("192.168.1.128/25")


@pytest.mark.parametrize(
    ("cidr", "message"),
    [
        ("8.8.8.0/24", "plage privée"),
        ("10.0.0.0/16", "trop large"),
        ("192.168.2.0/24", "réseau local"),     # privé mais derrière un routeur : ARP impossible
        ("192.168.1.15/24", "hôte"),
    ],
)
def test_policy_rejects(cidr, message):
    with pytest.raises(policy.ScanNotAllowed, match=message):
        policy.validate(cidr, LOCAL)


def test_hosts_exclude_network_and_broadcast():
    hosts = policy.hosts(IPv4Network("192.168.1.0/30"))
    assert [str(h) for h in hosts] == ["192.168.1.1", "192.168.1.2"]


# ---------------------------------------------------------------- scanner

def test_scan_returns_sorted_replies_and_reports_progress():
    provider = FakeProvider({"192.168.1.20": "00:1A:2B:00:00:20", "192.168.1.3": "00:1A:2B:00:00:03"})
    progress = []
    replies = scan(policy.hosts(IPv4Network("192.168.1.0/27")), provider,
                   progress=lambda done, total: progress.append((done, total)), resolve_names=False)

    assert [r.ip_address for r in replies] == ["192.168.1.3", "192.168.1.20"]  # tri numérique
    assert replies[0].mac_address == "00:1A:2B:00:00:03"
    assert replies[0].detected_at.endswith("Z")
    assert len(provider.probed) == 30
    assert progress[-1] == (30, 30)


def test_scan_can_be_cancelled():
    cancel = threading.Event()
    cancel.set()
    provider = FakeProvider({"192.168.1.1": "00:1A:2B:00:00:01"})
    assert scan(policy.hosts(IPv4Network("192.168.1.0/24")), provider, cancel=cancel, resolve_names=False) == []
    assert provider.probed == []


# ---------------------------------------------------------------- constructeurs

def test_oui_vendor_lookup():
    assert oui.size() > 30000
    assert oui.vendor("00:00:0C:12:34:56") == "Cisco Systems, Inc"
    assert oui.vendor("DA:A1:19:00:00:01") == oui.RANDOM_MAC_LABEL
    assert oui.vendor(None) is None
