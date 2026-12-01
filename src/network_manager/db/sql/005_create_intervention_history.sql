-- 005 : interventions (saisies par un humain) et historique des modifications (automatique).

CREATE TABLE intervention (
    id           INTEGER PRIMARY KEY,
    -- Supprimer un équipement supprime son suivi (après confirmation dans l'interface).
    equipment_id INTEGER NOT NULL REFERENCES equipment (id) ON DELETE CASCADE,
    performed_on TEXT NOT NULL CHECK (date(performed_on) = performed_on),  -- format AAAA-MM-JJ
    type         TEXT NOT NULL CHECK (type IN ('REPLACEMENT', 'IP_CHANGE', 'VLAN_CHANGE', 'INCIDENT',
                                               'MAINTENANCE', 'INSTALLATION', 'CONFIGURATION', 'OTHER')),
    description  TEXT NOT NULL CHECK (length(trim(description)) BETWEEN 1 AND 2000),
    technician   TEXT,
    result       TEXT NOT NULL CHECK (result IN ('SUCCESS', 'PARTIAL', 'FAILURE', 'PENDING')),
    comments     TEXT,
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
) STRICT;

CREATE INDEX ix_intervention_equipment ON intervention (equipment_id, performed_on);
CREATE INDEX ix_intervention_date ON intervention (performed_on);

-- Journal d'audit : une ligne par champ modifié. On n'y écrit jamais à la main.
CREATE TABLE equipment_history (
    id           INTEGER PRIMARY KEY,
    equipment_id INTEGER NOT NULL REFERENCES equipment (id) ON DELETE CASCADE,
    changed_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    field        TEXT NOT NULL,
    old_value    TEXT,
    new_value    TEXT,
    source       TEXT NOT NULL CHECK (source IN ('MANUAL', 'DISCOVERY', 'IMPORT'))
) STRICT;

CREATE INDEX ix_history_equipment ON equipment_history (equipment_id, changed_at);
