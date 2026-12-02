"""Découverte LLDP par SNMP : lecture des tables, rapprochement avec l'inventaire, liens."""

import time

import pytest

from network_manager.discovery.lldp import (
    FakeSnmpClient,
    PysnmpClient,
    SnmpError,
    lldp_agent,
    read_lldp,
)
from network_manager.domain.models import EquipmentType as T
from network_manager.services.equipment_service import EquipmentInput, InterfaceInput

CORE_MAC, ROUTER_MAC, AP_MAC = "00:1A:2B:00:00:01", "00:1A:2B:00:00:02", "00:1A:2B:00:00:03"


@pytest.fixture
def network(services, albi):
    """Un cœur de réseau, un routeur, une borne Wi-Fi (inventoriés) et un switch d'étage inconnu."""
    def add(name, kind, ip, mac):
        return services.equipment.create(EquipmentInput(name=name, type=kind, site_id=albi.id),
                                         InterfaceInput(ip_address=ip, mac_address=mac))
    core = add("SW-CORE", T.SWITCH, "192.168.1.2", CORE_MAC)
    router = add("RTR-01", T.ROUTER, "192.168.1.1", ROUTER_MAC)
    ap = add("AP-ETAGE1", T.ACCESS_POINT, "192.168.1.40", "")
    pc = add("PC-COMPTA", T.COMPUTER, "192.168.1.21", "")
    return core, router, ap, pc


def core_agent(extra_neighbors=()):
    return lldp_agent("SW-CORE", {1: "Gi1/0/1", 24: "Gi1/0/24", 48: "Gi1/0/48"}, [
        (1, ROUTER_MAC, "Gi0/0/0", "rtr-01.corp.local", None),       # reconnu par sa MAC
        (24, "00:AA:BB:00:00:99", "eth0", "AP-ETAGE1", "192.168.1.40"),  # reconnu par son IP
        (48, "00:AA:BB:00:00:77", "Gi0/1", "SW-ETAGE2", "192.168.1.3"),  # absent de l'inventaire
        *extra_neighbors,
    ])


def test_read_lldp_assembles_neighbors():
    client = FakeSnmpClient({"192.168.1.2": core_agent()})
    report = read_lldp(client, "192.168.1.2", "public")

    assert report.system_name == "SW-CORE"
    assert report.ports == ["Gi1/0/1", "Gi1/0/24", "Gi1/0/48"]
    first, second, third = report.neighbors
    assert (first.local_port, first.chassis_id, first.remote_port) == ("Gi1/0/1", ROUTER_MAC, "Gi0/0/0")
    assert first.chassis_is_mac and first.remote_ip is None
    assert (second.remote_name, second.remote_ip) == ("AP-ETAGE1", "192.168.1.40")
    assert third.local_port == "Gi1/0/48"


def test_wrong_community_or_silent_host_raises():
    client = FakeSnmpClient({"192.168.1.2": core_agent()})
    with pytest.raises(SnmpError):
        read_lldp(client, "192.168.1.2", "mauvaise")
    with pytest.raises(SnmpError):
        read_lldp(client, "192.168.1.99", "public")


def test_targets_put_network_equipment_first(services, network, albi):
    targets = services.topology.snmp_targets(albi.id)
    assert [t.name for t in targets] == ["AP-ETAGE1", "RTR-01", "SW-CORE", "PC-COMPTA"]
    assert [t.suggested for t in targets] == [True, True, True, False]


def test_record_links_known_neighbors_only(services, network, albi):
    core, router, ap, _pc = network
    report = read_lldp(FakeSnmpClient({"192.168.1.2": core_agent()}), "192.168.1.2", "public")
    outcome = services.topology.record(core.id, report)

    assert [(m.equipment_name, m.matched_by) for m in outcome.linked] == [("RTR-01", "MAC"), ("AP-ETAGE1", "IP")]
    assert [m.neighbor.remote_name for m in outcome.unknown] == ["SW-ETAGE2"]

    links = services.topology.links_for_site(albi.id)
    assert len(links) == 2
    seen_from_router = services.topology.links_for_equipment(router.id)[0].other_end(router.id)
    assert seen_from_router == (core.id, "Gi0/0/0", "Gi1/0/1", "SW-CORE")


def test_same_link_seen_from_both_sides_is_stored_once(services, network, albi):
    core, router, _ap, _pc = network
    client = FakeSnmpClient({
        "192.168.1.2": core_agent(),
        "192.168.1.1": lldp_agent("RTR-01", {1: "Gi0/0/0"}, [(1, CORE_MAC, "Gi1/0/1", "SW-CORE", None)]),
    })
    services.topology.record(core.id, read_lldp(client, "192.168.1.2", "public"), seen_at="2026-12-01T10:00:00Z")
    services.topology.record(router.id, read_lldp(client, "192.168.1.1", "public"), seen_at="2026-12-02T10:00:00Z")

    links = services.topology.links_for_equipment(router.id)
    assert len(links) == 1
    assert (links[0].first_seen_at, links[0].last_seen_at) == ("2026-12-01T10:00:00Z", "2026-12-02T10:00:00Z")


def test_unplugged_cable_is_removed_but_disabled_lldp_keeps_links(services, network, albi):
    core, _router, _ap, _pc = network
    services.topology.record(core.id, read_lldp(FakeSnmpClient({"h": core_agent()}), "h", "public"))
    assert len(services.topology.links_for_site(albi.id)) == 2

    # La borne a été débranchée du port 24 : le port est surveillé mais ne la voit plus.
    unplugged = lldp_agent("SW-CORE", {1: "Gi1/0/1", 24: "Gi1/0/24"},
                           [(1, ROUTER_MAC, "Gi0/0/0", "RTR-01", None)])
    outcome = services.topology.record(core.id, read_lldp(FakeSnmpClient({"h": unplugged}), "h", "public"))
    assert outcome.removed == 1
    assert len(services.topology.links_for_site(albi.id)) == 1

    # LLDP désactivé : aucune information, donc aucune suppression.
    silent = lldp_agent("SW-CORE", {}, [])
    assert services.topology.record(core.id, read_lldp(FakeSnmpClient({"h": silent}), "h", "public")).removed == 0
    assert len(services.topology.links_for_site(albi.id)) == 1


def test_deleting_equipment_deletes_its_links(services, network, albi):
    core, router, _ap, _pc = network
    services.topology.record(core.id, read_lldp(FakeSnmpClient({"h": core_agent()}), "h", "public"))
    services.equipment.delete(router.id)
    assert [link.equipment_b_name for link in services.topology.links_for_site(albi.id)] == ["AP-ETAGE1"]


def test_real_client_reports_silent_host_quickly():
    """Le vrai client pysnmp : une adresse sans agent SNMP donne une erreur claire, sans bloquer."""
    client = PysnmpClient(timeout=0.3, retries=0)
    start = time.monotonic()
    with pytest.raises(SnmpError):
        client.get("127.0.0.1", "public", "1.3.6.1.2.1.1.5.0")
    assert time.monotonic() - start < 5


@pytest.fixture(scope="module")
def local_agent():
    """Un véritable agent SNMP (fourni par pysnmp) sur 127.0.0.1, dans un thread : il répond
    avec les informations « système » standard, mais n'a pas de table LLDP."""
    import asyncio
    import socket
    import threading

    from pysnmp.carrier.asyncio.dgram import udp
    from pysnmp.entity import config, engine
    from pysnmp.entity.rfc3413 import cmdrsp, context

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:  # un port UDP libre
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    ready = threading.Event()
    state = {"stopped": threading.Event()}

    def serve():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        snmp = engine.SnmpEngine()
        config.add_transport(snmp, udp.DOMAIN_NAME, udp.UdpTransport().open_server_mode(("127.0.0.1", port)))
        config.add_v1_system(snmp, "lecture", "public")
        config.add_vacm_user(snmp, 2, "lecture", "noAuthNoPriv", (1, 3, 6), (1, 3, 6))
        snmp_context = context.SnmpContext(snmp)
        for responder in (cmdrsp.GetCommandResponder, cmdrsp.NextCommandResponder, cmdrsp.BulkCommandResponder):
            responder(snmp, snmp_context)
        snmp.transport_dispatcher.job_started(1)
        state["loop"] = loop
        ready.set()
        loop.run_forever()
        pending = asyncio.all_tasks(loop)  # arrêt propre : on annule les tâches de l'agent
        for task in pending:
            task.cancel()
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        snmp.transport_dispatcher.close_dispatcher()
        loop.close()
        state["stopped"].set()

    threading.Thread(target=serve, daemon=True).start()
    ready.wait(5)
    yield port
    state["loop"].call_soon_threadsafe(state["loop"].stop)
    state["stopped"].wait(5)


def test_real_client_against_a_local_agent(local_agent):
    client = PysnmpClient(timeout=1, retries=0, port=local_agent)
    assert client.get("127.0.0.1", "public", "1.3.6.1.2.1.1.1.0").startswith(b"PySNMP")  # sysDescr
    system = client.walk("127.0.0.1", "public", "1.3.6.1.2.1.1")
    assert system and all(oid.startswith("1.3.6.1.2.1.1.") for oid, _ in system)  # s'arrête à la branche

    report = read_lldp(client, "127.0.0.1", "public")  # agent sans LLDP : aucun voisin, pas d'erreur
    assert report.neighbors == [] and report.ports == []
    with pytest.raises(SnmpError):
        PysnmpClient(timeout=0.3, retries=0, port=local_agent).get("127.0.0.1", "mauvaise", "1.3.6.1.2.1.1.1.0")
