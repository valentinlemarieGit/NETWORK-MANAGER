-- 006 : scans automatiques.
--
-- 1. Chaque scan garde son origine : lancé à la main ou par la planification.
--    (Une base déjà remplie reçoit la valeur par défaut « MANUAL » pour ses anciens scans.)
-- 2. Paramètres de l'application, enregistrés DANS la base : ils suivent le fichier de données
--    (copie de sauvegarde, clé USB…) au lieu de rester dans le registre d'un seul PC.

ALTER TABLE scan ADD COLUMN origin TEXT NOT NULL DEFAULT 'MANUAL'
    CHECK (origin IN ('MANUAL', 'SCHEDULED'));

CREATE TABLE app_setting (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
) STRICT;
