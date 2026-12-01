-- 003 : équipements et interfaces réseau.
--
-- Un équipement peut avoir plusieurs interfaces (un routeur, un serveur à deux cartes…).
-- L'adresse IP, l'adresse MAC, le réseau et le VLAN appartiennent donc à l'INTERFACE,
-- pas à l'équipement. L'inventaire affiche l'interface « principale » (une seule par équipement).

CREATE TABLE equipment (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    type          TEXT NOT NULL CHECK (type IN ('COMPUTER', 'SERVER', 'ROUTER', 'SWITCH', 'FIREWALL',
                                                'PRINTER', 'ACCESS_POINT', 'IP_PHONE', 'OTHER')),
    status        TEXT NOT NULL DEFAULT 'TO_IDENTIFY'
                  CHECK (status IN ('ACTIVE', 'INACTIVE', 'MAINTENANCE', 'OUT_OF_SERVICE', 'TO_IDENTIFY')),
    manufacturer  TEXT,
    model         TEXT,
    serial_number TEXT,
    -- Un site qui contient encore des équipements ne peut pas être supprimé.
    site_id       INTEGER REFERENCES site (id) ON DELETE RESTRICT,
    location      TEXT,
    description   TEXT,
    comments      TEXT,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    -- Date de dernière détection sur le réseau (renseignée par la découverte, phase 5).
    last_seen_at  TEXT
) STRICT;

-- Index unique PARTIEL : le numéro de série est facultatif, mais unique quand il est renseigné.
CREATE UNIQUE INDEX uk_equipment_serial ON equipment (serial_number COLLATE NOCASE)
    WHERE serial_number IS NOT NULL;
CREATE INDEX ix_equipment_site ON equipment (site_id);
CREATE INDEX ix_equipment_type ON equipment (type);
CREATE INDEX ix_equipment_status ON equipment (status);

CREATE TABLE network_interface (
    id           INTEGER PRIMARY KEY,
    -- Supprimer un équipement supprime ses interfaces.
    equipment_id INTEGER NOT NULL REFERENCES equipment (id) ON DELETE CASCADE,
    name         TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 50),
    -- Format normalisé AA:BB:CC:DD:EE:FF (le service convertit les autres écritures).
    mac_address  TEXT CHECK (mac_address IS NULL OR mac_address GLOB
                 '[0-9A-F][0-9A-F]:[0-9A-F][0-9A-F]:[0-9A-F][0-9A-F]:[0-9A-F][0-9A-F]:[0-9A-F][0-9A-F]:[0-9A-F][0-9A-F]'),
    ip_address   TEXT,
    -- L'IP en entier : permet de trouver le réseau qui la contient (start_ip <= ip_num <= end_ip).
    ip_num       INTEGER CHECK (ip_num IS NULL OR ip_num BETWEEN 0 AND 4294967295),
    -- Supprimer un réseau ou un VLAN détache les interfaces au lieu de les supprimer.
    network_id   INTEGER REFERENCES network (id) ON DELETE SET NULL,
    vlan_id      INTEGER REFERENCES vlan (id) ON DELETE SET NULL,
    is_primary   INTEGER NOT NULL DEFAULT 0 CHECK (is_primary IN (0, 1)),
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT ck_interface_ip_pair CHECK ((ip_address IS NULL) = (ip_num IS NULL))
) STRICT;

-- Une adresse MAC identifie une seule interface.
CREATE UNIQUE INDEX uk_interface_mac ON network_interface (mac_address)
    WHERE mac_address IS NOT NULL;
-- Une adresse IP est unique dans un réseau (mais 192.168.1.10 peut exister sur deux sites).
CREATE UNIQUE INDEX uk_interface_network_ip ON network_interface (network_id, ip_num)
    WHERE network_id IS NOT NULL AND ip_num IS NOT NULL;
-- Au plus une interface principale par équipement.
CREATE UNIQUE INDEX uk_interface_primary ON network_interface (equipment_id)
    WHERE is_primary = 1;

CREATE INDEX ix_interface_equipment ON network_interface (equipment_id);
CREATE INDEX ix_interface_ip ON network_interface (ip_num);
CREATE INDEX ix_interface_network ON network_interface (network_id);
CREATE INDEX ix_interface_vlan ON network_interface (vlan_id);
