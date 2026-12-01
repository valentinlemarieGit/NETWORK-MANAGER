-- 002 : VLAN et réseaux.
--
-- Choix de modélisation :
-- - un VLAN appartient à un site ; son numéro (1 à 4094) est unique sur ce site seulement
--   (le VLAN 10 d'Albi n'est pas le VLAN 10 de Toulouse) ;
-- - un réseau appartient à un site et peut être porté par un VLAN (relation dans un seul sens :
--   network.vlan_id, pour éviter deux clés étrangères contradictoires) ;
-- - un sous-réseau est un réseau qui désigne son réseau parent (parent_id) ;
-- - l'adresse CIDR est stockée en texte pour l'affichage, et la plage d'adresses en entiers
--   (start_ip, end_ip) : « quel réseau contient l'IP x ? » devient une simple comparaison
--   d'entiers, accélérée par un index.

CREATE TABLE vlan (
    id          INTEGER PRIMARY KEY,
    site_id     INTEGER NOT NULL REFERENCES site (id) ON DELETE RESTRICT,
    vlan_number INTEGER NOT NULL CHECK (vlan_number BETWEEN 1 AND 4094),
    name        TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 64),
    usage       TEXT,
    description TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT uk_vlan_site_number UNIQUE (site_id, vlan_number)
) STRICT;

CREATE TABLE network (
    id            INTEGER PRIMARY KEY,
    site_id       INTEGER NOT NULL REFERENCES site (id) ON DELETE RESTRICT,
    -- Supprimer un VLAN détache ses réseaux au lieu de les supprimer.
    vlan_id       INTEGER REFERENCES vlan (id) ON DELETE SET NULL,
    -- Impossible de supprimer un réseau qui contient encore des sous-réseaux.
    parent_id     INTEGER REFERENCES network (id) ON DELETE RESTRICT,
    name          TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    cidr          TEXT NOT NULL,
    start_ip      INTEGER NOT NULL CHECK (start_ip BETWEEN 0 AND 4294967295),
    end_ip        INTEGER NOT NULL CHECK (end_ip BETWEEN start_ip AND 4294967295),
    prefix_length INTEGER NOT NULL CHECK (prefix_length BETWEEN 8 AND 32),
    gateway       TEXT,
    -- Liste « 192.168.1.1, 8.8.8.8 » : information descriptive, jamais utilisée dans une requête,
    -- donc une colonne texte suffit (une table dédiée serait plus « normalisée » mais inutile ici).
    dns_servers   TEXT,
    description   TEXT,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT uk_network_site_cidr UNIQUE (site_id, cidr),
    CONSTRAINT ck_network_not_own_parent CHECK (parent_id IS NULL OR parent_id <> id)
) STRICT;

CREATE INDEX ix_vlan_site ON vlan (site_id);
CREATE INDEX ix_network_site_range ON network (site_id, start_ip, end_ip);
CREATE INDEX ix_network_vlan ON network (vlan_id);
CREATE INDEX ix_network_parent ON network (parent_id);
