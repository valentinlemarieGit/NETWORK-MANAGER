-- 008 : adresses IPv6.
--
-- 1. Une interface peut avoir PLUSIEURS adresses IPv6 (c'est la règle en IPv6 : une adresse
--    locale au lien fe80::…, une ou plusieurs adresses publiques, parfois une adresse privée fd…).
--    Elles sont donc dans une table à part, liée à l'interface.
-- 2. Les résultats de scan gardent les adresses IPv6 observées pour chaque appareil
--    (table des voisins IPv6 de Windows), séparées par des espaces.

CREATE TABLE interface_ipv6 (
    id           INTEGER PRIMARY KEY,
    interface_id INTEGER NOT NULL REFERENCES network_interface (id) ON DELETE CASCADE,
    address      TEXT NOT NULL CHECK (length(address) BETWEEN 2 AND 39),
    CONSTRAINT uk_interface_ipv6 UNIQUE (interface_id, address)
) STRICT;

CREATE INDEX ix_interface_ipv6_address ON interface_ipv6 (address);

ALTER TABLE scan_result ADD COLUMN ipv6 TEXT;
