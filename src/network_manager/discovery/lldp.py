"""Découverte des voisins LLDP par SNMP : « qui est branché sur quel port ? ».

Principe
--------
LLDP (Link Layer Discovery Protocol, norme IEEE 802.1AB) : chaque switch, routeur, borne
Wi-Fi ou téléphone IP annonce régulièrement à son voisin DIRECT « je suis X, sur mon port Y ».
L'équipement mémorise ces annonces dans une table, la table « LLDP-MIB ».

SNMP (Simple Network Management Protocol) permet de LIRE cette table à distance, port UDP 161.
On utilise la version 2c : l'accès en lecture est protégé par une « communauté », sorte de mot
de passe partagé (souvent « public » par défaut, à changer en production). L'application ne fait
que LIRE (aucune commande SNMP « set ») et ne mémorise jamais la communauté.

Une « walk » SNMP parcourt toutes les valeurs situées sous un identifiant (OID). Les OID
utilisés ici sont ceux, standard, de la LLDP-MIB : ils fonctionnent quel que soit le constructeur.

Les tests remplacent le client réseau par un faux client (FakeSnmpClient), qui rejoue des
réponses enregistrées : pas besoin d'un vrai switch pour tester.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from ipaddress import IPv4Address
from typing import Protocol


SYS_NAME = "1.3.6.1.2.1.1.5.0"
"""Nom que l'équipement se donne (sysName), ex. « SW-ALB-CORE »."""
LLDP_LOC_PORT_ID = "1.0.8802.1.1.2.1.3.7.1.3"
LLDP_LOC_PORT_DESC = "1.0.8802.1.1.2.1.3.7.1.4"
LLDP_REM = "1.0.8802.1.1.2.1.4.1.1"
"""Table des voisins. Chaque ligne est indexée par : instant.port_local.numéro_du_voisin."""
LLDP_REM_MAN_ADDR = "1.0.8802.1.1.2.1.4.2.1"
"""Adresses d'administration des voisins (index : instant.port_local.numéro.type.longueur.adresse)."""

# Colonnes de la table des voisins (dernier numéro avant l'index)
REM_CHASSIS_SUBTYPE, REM_CHASSIS_ID, REM_PORT_SUBTYPE, REM_PORT_ID = 4, 5, 6, 7
REM_PORT_DESC, REM_SYS_NAME = 8, 9
CHASSIS_MAC, PORT_MAC = 4, 3  # « sous-types » : l'identifiant est une adresse MAC

SnmpValue = bytes | int


class SnmpError(Exception):
    """Équipement injoignable, communauté refusée, SNMP désactivé…"""


def _error_text(error) -> str:
    """Message d'erreur pysnmp (en anglais) -> message court en français."""
    text = str(error)
    if "timeout" in text.lower() or "no snmp response" in text.lower():
        return "pas de réponse (délai dépassé)"
    return text


class SnmpClient(Protocol):
    """Ce dont la découverte a besoin : lire une valeur, ou toutes les valeurs sous un OID."""

    def get(self, host: str, community: str, oid: str) -> SnmpValue | None: ...

    def walk(self, host: str, community: str, oid: str) -> list[tuple[str, SnmpValue]]: ...


@dataclass(frozen=True)
class LldpNeighbor:
    local_port: str
    """Port de l'équipement interrogé, ex. « Gi1/0/24 »."""
    chassis_id: str
    """Identifiant du voisin : en général son adresse MAC (format AA:BB:CC:DD:EE:FF)."""
    remote_port: str
    remote_name: str | None = None
    """Nom système annoncé par le voisin (sysName)."""
    remote_ip: str | None = None
    """Adresse d'administration annoncée par le voisin."""
    chassis_is_mac: bool = False


@dataclass(frozen=True)
class LldpReport:
    host: str
    system_name: str | None
    neighbors: list[LldpNeighbor]
    ports: list[str] = field(default_factory=list)
    """Ports connus de l'équipement (table locale LLDP) : ceux qu'il surveille."""


def _text(value: SnmpValue | None) -> str | None:
    """Les chaînes SNMP sont des octets : texte lisible si possible, sinon notation hexadécimale."""
    if value is None:
        return None
    if isinstance(value, int):
        return str(value)
    try:
        text = value.decode("utf-8").strip("\x00").strip()
        if text and text.isprintable():
            return text
    except UnicodeDecodeError:
        pass
    return ":".join(f"{b:02X}" for b in value) if value else None


def _identifier(subtype: SnmpValue | None, value: SnmpValue | None, mac_subtype: int) -> tuple[str, bool]:
    """Identifiant de châssis ou de port : une MAC (6 octets) est remise au format habituel."""
    if subtype == mac_subtype and isinstance(value, bytes) and len(value) == 6:
        return ":".join(f"{b:02X}" for b in value), True
    return _text(value) or "?", False


def _suffix(oid: str, base: str) -> list[int]:
    """Partie de l'OID située après la colonne : c'est l'index de la ligne."""
    return [int(part) for part in oid[len(base) + 1:].split(".")]


def parse_lldp(host: str, system_name: SnmpValue | None, local_ports: list[tuple[str, SnmpValue]],
               local_descriptions: list[tuple[str, SnmpValue]], remote: list[tuple[str, SnmpValue]],
               addresses: list[tuple[str, SnmpValue]]) -> LldpReport:
    """Assemble les réponses brutes des « walks » SNMP en une liste de voisins."""
    port_names: dict[int, str] = {}
    for oid, value in local_descriptions:
        port_names[_suffix(oid, LLDP_LOC_PORT_DESC)[0]] = _text(value) or ""
    for oid, value in local_ports:  # l'identifiant court (« Gi1/0/24 ») est préféré s'il est lisible
        text = _text(value)
        if text and ":" not in text:
            port_names[_suffix(oid, LLDP_LOC_PORT_ID)[0]] = text

    rows: dict[tuple[int, int], dict[int, SnmpValue]] = {}
    for oid, value in remote:
        column, _time_mark, local_port, index = _suffix(oid, LLDP_REM)[:4]
        rows.setdefault((local_port, index), {})[column] = value

    ips: dict[tuple[int, int], str] = {}
    for oid, _value in addresses:
        parts = _suffix(oid, LLDP_REM_MAN_ADDR)
        # colonne, instant, port, numéro, type d'adresse (1 = IPv4), longueur, puis l'adresse
        if len(parts) >= 10 and parts[4] == 1 and parts[5] == 4:
            ips.setdefault((parts[2], parts[3]), str(IPv4Address(".".join(map(str, parts[6:10])))))

    neighbors = []
    for (local_port, index), columns in sorted(rows.items()):
        chassis, chassis_is_mac = _identifier(columns.get(REM_CHASSIS_SUBTYPE), columns.get(REM_CHASSIS_ID),
                                              CHASSIS_MAC)
        port, _ = _identifier(columns.get(REM_PORT_SUBTYPE), columns.get(REM_PORT_ID), PORT_MAC)
        neighbors.append(LldpNeighbor(
            local_port=port_names.get(local_port) or f"port {local_port}",
            chassis_id=chassis,
            remote_port=_text(columns.get(REM_PORT_DESC)) if port == "?" else port,
            remote_name=_text(columns.get(REM_SYS_NAME)),
            remote_ip=ips.get((local_port, index)),
            chassis_is_mac=chassis_is_mac,
        ))
    return LldpReport(host, _text(system_name), neighbors, sorted(set(port_names.values()) - {""}))


def read_lldp(client: SnmpClient, host: str, community: str) -> LldpReport:
    """Interroge un équipement : son nom, ses ports, puis ses voisins LLDP."""
    system_name = client.get(host, community, SYS_NAME)  # lève SnmpError si injoignable
    return parse_lldp(
        host, system_name,
        client.walk(host, community, LLDP_LOC_PORT_ID),
        client.walk(host, community, LLDP_LOC_PORT_DESC),
        client.walk(host, community, LLDP_REM),
        client.walk(host, community, LLDP_REM_MAN_ADDR),
    )


# ---------------------------------------------------------------- client réel (pysnmp)

def _python_value(value) -> SnmpValue:
    """Valeur pysnmp -> bytes (chaînes, adresses) ou int (compteurs, entiers).
    Les autres types (identifiant d'objet…) sont rendus sous forme de texte."""
    if hasattr(value, "asOctets"):
        return bytes(value.asOctets())
    try:
        return int(value)
    except (TypeError, ValueError):
        return value.prettyPrint().encode()


class PysnmpClient:
    """Client SNMP v2c en lecture seule, basé sur la bibliothèque pysnmp.

    pysnmp est « asynchrone » (asyncio) ; la découverte tourne déjà dans un thread séparé,
    on exécute donc chaque requête jusqu'au bout avec asyncio.run().
    """

    def __init__(self, timeout: float = 2.0, retries: int = 1, port: int = 161) -> None:
        self._timeout = timeout
        self._retries = retries
        self._port = port

    def get(self, host: str, community: str, oid: str) -> SnmpValue | None:
        return asyncio.run(self._get(host, community, oid))

    def walk(self, host: str, community: str, oid: str) -> list[tuple[str, SnmpValue]]:
        return asyncio.run(self._walk(host, community, oid))

    async def _target(self, host: str):
        from pysnmp.hlapi.v3arch.asyncio import UdpTransportTarget
        return await UdpTransportTarget.create((host, self._port), timeout=self._timeout, retries=self._retries)

    async def _get(self, host: str, community: str, oid: str) -> SnmpValue | None:
        from pysnmp.hlapi.v3arch.asyncio import (
            CommunityData, ContextData, ObjectIdentity, ObjectType, SnmpEngine, get_cmd,
        )
        engine = SnmpEngine()
        try:
            error, status, _index, binds = await get_cmd(
                engine, CommunityData(community, mpModel=1), await self._target(host), ContextData(),
                ObjectType(ObjectIdentity(oid)))
        finally:
            engine.close_dispatcher()
        if error:
            raise SnmpError(_error_text(error))
        if status:
            raise SnmpError(f"erreur SNMP : {status.prettyPrint()}")
        value = binds[0][1]
        return None if value.__class__.__name__ in ("NoSuchObject", "NoSuchInstance", "EndOfMibView") \
            else _python_value(value)

    async def _walk(self, host: str, community: str, oid: str) -> list[tuple[str, SnmpValue]]:
        from pysnmp.hlapi.v3arch.asyncio import (
            CommunityData, ContextData, ObjectIdentity, ObjectType, SnmpEngine, bulk_walk_cmd,
        )
        engine = SnmpEngine()
        results: list[tuple[str, SnmpValue]] = []
        try:
            async for error, status, _index, binds in bulk_walk_cmd(
                    engine, CommunityData(community, mpModel=1), await self._target(host), ContextData(),
                    0, 25, ObjectType(ObjectIdentity(oid)), lexicographicMode=False):
                if error:
                    raise SnmpError(_error_text(error))
                if status:
                    raise SnmpError(f"erreur SNMP : {status.prettyPrint()}")
                for name, value in binds:
                    results.append((str(name), _python_value(value)))
        finally:
            engine.close_dispatcher()
        return results


# ---------------------------------------------------------------- faux client (tests, démo)

class FakeSnmpClient:
    """Rejoue des tables enregistrées : {hôte: {oid: valeur}}. Un hôte absent est « injoignable »."""

    def __init__(self, agents: dict[str, dict[str, SnmpValue]], community: str = "public") -> None:
        self._agents = agents
        self._community = community
        self.queries: list[str] = []

    def _agent(self, host: str, community: str) -> dict[str, SnmpValue]:
        self.queries.append(host)
        if host not in self._agents or community != self._community:
            raise SnmpError("pas de réponse (délai dépassé)")
        return self._agents[host]

    def get(self, host: str, community: str, oid: str) -> SnmpValue | None:
        return self._agent(host, community).get(oid)

    def walk(self, host: str, community: str, oid: str) -> list[tuple[str, SnmpValue]]:
        def key(item: tuple[str, SnmpValue]) -> list[int]:
            return [int(p) for p in item[0].split(".")]
        agent = self._agent(host, community)
        return sorted(((o, v) for o, v in agent.items() if o.startswith(oid + ".")), key=key)


def lldp_agent(system_name: str, ports: dict[int, str],
               neighbors: list[tuple[int, str, str, str | None, str | None]]) -> dict[str, SnmpValue]:
    """Construit les tables SNMP d'un équipement simulé.

    neighbors : (n° de port local, MAC du voisin, port du voisin, nom du voisin, IP du voisin).
    """
    agent: dict[str, SnmpValue] = {SYS_NAME: system_name.encode()}
    for number, name in ports.items():
        agent[f"{LLDP_LOC_PORT_ID}.{number}"] = name.encode()
        agent[f"{LLDP_LOC_PORT_DESC}.{number}"] = name.encode()
    for index, (port, chassis, remote_port, name, ip) in enumerate(neighbors, start=1):
        row = f"0.{port}.{index}"
        agent[f"{LLDP_REM}.{REM_CHASSIS_SUBTYPE}.{row}"] = CHASSIS_MAC
        agent[f"{LLDP_REM}.{REM_CHASSIS_ID}.{row}"] = bytes.fromhex(chassis.replace(":", ""))
        agent[f"{LLDP_REM}.{REM_PORT_SUBTYPE}.{row}"] = 5  # nom d'interface
        agent[f"{LLDP_REM}.{REM_PORT_ID}.{row}"] = remote_port.encode()
        if name:
            agent[f"{LLDP_REM}.{REM_SYS_NAME}.{row}"] = name.encode()
        if ip:
            agent[f"{LLDP_REM_MAN_ADDR}.3.{row}.1.4.{ip}"] = 2  # colonne « type d'interface »
    return agent


ProgressCallback = Callable[[int, int, str], None]
