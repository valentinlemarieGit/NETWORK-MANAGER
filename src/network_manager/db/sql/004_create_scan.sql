-- 004 : historique des scans de découverte et de leurs résultats bruts.
--
-- Les résultats sont conservés tels que détectés (IP, MAC, constructeur, nom DNS).
-- match_status est une photographie du rapprochement AU MOMENT du scan (utile pour les
-- statistiques) ; l'écran de découverte recalcule le rapprochement avec l'inventaire actuel.

CREATE TABLE scan (
    id                INTEGER PRIMARY KEY,
    site_id           INTEGER REFERENCES site (id) ON DELETE SET NULL,
    cidr              TEXT NOT NULL,
    interface_name    TEXT,
    method            TEXT NOT NULL,
    started_at        TEXT NOT NULL,
    finished_at       TEXT NOT NULL,
    status            TEXT NOT NULL CHECK (status IN ('COMPLETED', 'CANCELLED')),
    addresses_scanned INTEGER NOT NULL CHECK (addresses_scanned >= 0),
    hosts_found       INTEGER NOT NULL CHECK (hosts_found >= 0)
) STRICT;

CREATE TABLE scan_result (
    id                   INTEGER PRIMARY KEY,
    scan_id              INTEGER NOT NULL REFERENCES scan (id) ON DELETE CASCADE,
    ip_address           TEXT NOT NULL,
    ip_num               INTEGER NOT NULL,
    mac_address          TEXT NOT NULL,
    vendor               TEXT,
    hostname             TEXT,
    detected_at          TEXT NOT NULL,
    match_status         TEXT NOT NULL
                         CHECK (match_status IN ('NEW', 'KNOWN', 'IP_CHANGED', 'MAC_UNKNOWN', 'IP_CONFLICT')),
    matched_equipment_id INTEGER REFERENCES equipment (id) ON DELETE SET NULL,
    imported             INTEGER NOT NULL DEFAULT 0 CHECK (imported IN (0, 1)),
    CONSTRAINT uk_scan_result_ip UNIQUE (scan_id, ip_num)
) STRICT;

CREATE INDEX ix_scan_started ON scan (started_at);
CREATE INDEX ix_scan_result_scan ON scan_result (scan_id);
CREATE INDEX ix_scan_result_mac ON scan_result (mac_address);
