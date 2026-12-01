# Network Manager

Outil **local** de gestion d'infrastructure réseau : inventaire des équipements, sites,
réseaux, VLAN, découverte ARP du réseau local et cartographie logique.

- Aucun serveur, aucune base de données à installer : tout tourne sur votre PC.
- Les données restent dans un seul fichier SQLite sur votre disque.
- Fonctionne sans connexion Internet.

> Projet en cours de développement — phase 2 (initialisation) terminée.

## Installation et lancement

Seul prérequis : [uv](https://docs.astral.sh/uv/), le gestionnaire de projets Python
(il télécharge lui-même la bonne version de Python).

```powershell
winget install astral-sh.uv
git clone https://github.com/<compte>/network-manager
cd network-manager
uv run network-manager
```

Au premier lancement, uv crée un environnement isolé (`.venv`) et installe les dépendances.

## Où sont mes données ?

| Élément | Emplacement (Windows) |
|---|---|
| Base de données | `%APPDATA%\NetworkManager\network-manager.db` |
| Journaux | `%APPDATA%\NetworkManager\logs\` |

Sauvegarder l'inventaire = copier le fichier `.db`. La variable d'environnement
`NETWORK_MANAGER_DATA_DIR` permet de choisir un autre dossier.

## Technologies

| Rôle | Choix | Pourquoi |
|---|---|---|
| Langage | Python 3.13 | Langage de référence de l'administration réseau |
| Interface | PySide6 (Qt 6) | Framework d'applications de bureau professionnel |
| Données | SQLite (module `sqlite3` standard) | Base complète dans un fichier, sans serveur |
| Tests | pytest, pytest-qt | Tests de la base et de l'interface |

## Architecture

```
src/network_manager/
├── app.py            point d'entrée : journaux → base → fenêtre
├── paths.py          emplacements des fichiers utilisateur
├── db/               connexion SQLite + migrations du schéma
│   └── sql/          001_create_site.sql, 002_…
├── ui/               interface Qt (fenêtre, pages, thème, icônes)
└── resources/        feuille de style QSS, icônes SVG (Lucide, licence ISC)
tests/                tests pytest
```

Les couches `services/` (règles métier) et `repositories/` (requêtes SQL) arrivent en phase 3.
L'interface n'accède jamais directement à la base : elle passe par les services.

### Migrations du schéma

Chaque évolution du schéma est un fichier SQL numéroté dans `db/sql/`. La base mémorise
sa version dans `PRAGMA user_version` ; au démarrage, les fichiers manquants sont appliqués
dans l'ordre, chacun dans une transaction (annulée entièrement en cas d'erreur).

## Développement

```powershell
uv run pytest          # lance les tests
uv run network-manager # lance l'application
```
