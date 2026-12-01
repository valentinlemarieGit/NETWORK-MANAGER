# Network Manager

Outil **local** de gestion d'infrastructure réseau : inventaire des équipements, sites,
réseaux, VLAN, découverte ARP du réseau local et cartographie logique.

- Aucun serveur, aucune base de données à installer : tout tourne sur votre PC.
- Les données restent dans un seul fichier SQLite sur votre disque.
- Fonctionne sans connexion Internet.

> Projet en cours de développement — phase 8 terminée : suivi des interventions.

## Fonctionnalités disponibles

- **Interventions** : remplacement, changement d'IP, modification de VLAN, incident,
  maintenance… avec date, technicien (autocomplétion), résultat et commentaires.
  Liste filtrable par site, type et résultat.
- **Historique automatique** : chaque modification d'un équipement ou de ses interfaces est
  journalisée (champ, ancienne et nouvelle valeur, origine : saisie manuelle ou découverte
  réseau), dans la même transaction que la modification. La fiche équipement réunit
  interventions et modifications sur une frise chronologique.

- **Tableau de bord** : sites, réseaux, VLAN, équipements (dont « à identifier »), appareils
  actifs et inconnus au dernier scan, date du dernier scan ; répartition des équipements par
  site, type, VLAN et réseau ; évolution du nombre d'appareils détectés scan après scan.
  Toutes les valeurs sont calculées à partir de la base à chaque affichage.

- **Network Discovery** : détection des interfaces du PC, proposition de la plage à scanner,
  scan ARP du réseau local **sans droits administrateur ni pilote** (fonction Windows
  `SendARP`, 64 requêtes en parallèle), constructeur d'après la MAC (registre OUI de l'IEEE),
  nom DNS inverse. Rapprochement avec l'inventaire : nouveau, connu, IP modifiée, MAC à
  compléter, conflit d'adresse, non détecté. Import sélectif : rien n'est modifié sans action
  de l'utilisateur.
  - Garde-fous : plages privées uniquement, réseau local de la machine uniquement (ARP ne
    traverse pas les routeurs), /22 maximum, annulation possible.
  - Limites : ARP ne découvre ni les VLAN ni les équipements situés derrière un routeur.

- **Cartographie logique** : vue globale (une carte par site avec ses réseaux et compteurs)
  et vue d'un site, où les équipements sont regroupés par réseau ou par VLAN. Zoom à la
  molette, déplacement à la souris, filtre par type, double-clic pour ouvrir la fiche.
  Seules les relations enregistrées sont représentées : aucun câblage physique n'est inventé.
  Un équipement présent dans plusieurs réseaux (routeur…) apparaît dans chacun, marqué « ⇄ ».

- **Inventaire** : équipements (type, statut, constructeur, modèle, n° de série, site,
  emplacement) avec une ou plusieurs interfaces réseau (IP, MAC, réseau, VLAN).
  Filtres par site, réseau, VLAN, type et statut ; fiche détaillée par équipement.
  - Le réseau d'une interface est **déduit automatiquement de son adresse IP** (réseau
    enregistré le plus précis), et son VLAN de celui du réseau.
  - Adresses MAC normalisées (`aa-bb-…`, `aabb.ccdd.eeff` → `AA:BB:CC:DD:EE:FF`) ;
    les adresses aléatoires (smartphones, Windows) sont signalées.
  - Doublons refusés : MAC, IP dans un même réseau, numéro de série.

- **Sites** : implantations (code, nom, adresse), avec le nombre de réseaux et de VLAN.
- **Réseaux** : notation CIDR validée, passerelle, DNS, VLAN, sous-réseaux (réseau parent),
  calcul automatique du masque, de la diffusion, de la plage d'hôtes et du nombre d'adresses.
- **VLAN** : numéro 1–4094 unique par site, usage, réseaux associés.
- Recherche, tri des colonnes, filtre par site, confirmation avant suppression.

Règles de cohérence appliquées : pas de doublon ni de chevauchement de réseaux sur un même
site (sauf entre un réseau et ses sous-réseaux), passerelle obligatoirement dans le réseau,
VLAN et réseau parent du même site. Les plages privées peuvent être réutilisées d'un site
à l'autre.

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
| Réseau | psutil, `ctypes` (API Windows `SendARP`) | Interfaces locales et scan ARP sans privilèges |
| Tests | pytest, pytest-qt | Tests de la base et de l'interface |

## Architecture

```
src/network_manager/
├── app.py            point d'entrée : journaux → base → services → fenêtre
├── paths.py          emplacements des fichiers utilisateur
├── domain/           objets métier (dataclasses), erreurs, calculs IPv4
├── db/               connexion SQLite + migrations du schéma (db/sql/NNN_*.sql)
├── repositories/     requêtes SQL, une classe par table
├── services/         règles métier et transactions
├── ui/               interface Qt
│   ├── widgets/      composants réutilisables (tableau, formulaire, page CRUD)
│   ├── dialogs/      formulaires de création / modification
│   └── pages/        une page par module
└── resources/        feuille de style QSS, icônes SVG (Lucide, licence ISC)
tests/                tests pytest et pytest-qt
```

Règle de dépendance : `ui → services → repositories → db`, et toutes les couches utilisent
`domain`. L'interface n'exécute jamais de SQL ; les services ne connaissent pas Qt.

### Stockage des adresses

Chaque réseau stocke son CIDR en texte (`192.168.1.0/24`) et sa plage en entiers
(`start_ip`, `end_ip`). Savoir quel réseau contient une adresse revient à comparer des
entiers (`ip BETWEEN start_ip AND end_ip`), ce qu'un index accélère.

### Migrations du schéma

Chaque évolution du schéma est un fichier SQL numéroté dans `db/sql/`. La base mémorise
sa version dans `PRAGMA user_version` ; au démarrage, les fichiers manquants sont appliqués
dans l'ordre, chacun dans une transaction (annulée entièrement en cas d'erreur).

## Développement

```powershell
uv run pytest          # lance les tests
uv run network-manager # lance l'application
```
