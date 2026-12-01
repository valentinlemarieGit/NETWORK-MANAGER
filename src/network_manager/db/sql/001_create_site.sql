-- 001 : première table du modèle. Les autres entités arrivent par migrations successives.
--
-- STRICT : SQLite vérifie réellement les types déclarés (par défaut, il accepte
-- n'importe quelle valeur dans n'importe quelle colonne).
CREATE TABLE site (
    id          INTEGER PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE
                CHECK (length(code) BETWEEN 1 AND 20
                       AND code NOT GLOB '*[^A-Z0-9_-]*'),
    name        TEXT NOT NULL
                CHECK (length(trim(name)) BETWEEN 1 AND 100),
    address     TEXT,
    description TEXT,
    notes       TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
) STRICT;

-- Deux sites ne peuvent pas porter le même nom, sans tenir compte des majuscules.
CREATE UNIQUE INDEX uk_site_name ON site (name COLLATE NOCASE);
