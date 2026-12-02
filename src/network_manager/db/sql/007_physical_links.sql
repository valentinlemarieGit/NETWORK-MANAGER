-- 007 : liens physiques (câbles) découverts par LLDP.
--
-- Un lien relie un port d'un équipement à un port d'un autre. Il est vu des DEUX côtés
-- (chaque switch annonce son voisin) : pour ne l'enregistrer qu'une fois, l'équipement
-- de plus petit identifiant est toujours rangé en « a » (contrainte CHECK).
-- Seuls des liens réellement observés sont enregistrés : aucun câble n'est supposé.

CREATE TABLE physical_link (
    id             INTEGER PRIMARY KEY,
    equipment_a_id INTEGER NOT NULL REFERENCES equipment (id) ON DELETE CASCADE,
    port_a         TEXT NOT NULL,
    equipment_b_id INTEGER NOT NULL REFERENCES equipment (id) ON DELETE CASCADE,
    port_b         TEXT NOT NULL,
    source         TEXT NOT NULL DEFAULT 'LLDP' CHECK (source IN ('LLDP')),
    first_seen_at  TEXT NOT NULL,
    last_seen_at   TEXT NOT NULL,
    CHECK (equipment_a_id < equipment_b_id),
    CONSTRAINT uk_physical_link UNIQUE (equipment_a_id, port_a, equipment_b_id, port_b)
) STRICT;

CREATE INDEX ix_physical_link_b ON physical_link (equipment_b_id);
