# Network Manager

**Outil de bureau pour inventorier, découvrir et cartographier une infrastructure réseau.**
Sites, réseaux, VLAN, équipements et interfaces, découverte ARP du réseau local,
cartographie logique, tableau de bord et suivi des interventions — dans une application
Windows locale, sans serveur ni base de données à installer.

![Tableau de bord](docs/screenshots/dashboard.png)

---

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Installation](#installation)
- [Prise en main](#prise-en-main)
- [Architecture et choix techniques](#architecture-et-choix-techniques)
- [Découverte réseau : fonctionnement et limites](#découverte-réseau--fonctionnement-et-limites)
- [Développement](#développement)
- [Évolutions envisagées](#évolutions-envisagées)

---

## Fonctionnalités

| Module | Ce qu'il fait |
|---|---|
| **Tableau de bord** | Indicateurs (sites, réseaux, VLAN, équipements, actifs et inconnus au dernier scan) ; répartition par site, type, VLAN et réseau ; évolution des appareils détectés au fil des scans. |
| **Inventaire** | Équipements et **interfaces multiples** (IP, MAC, réseau, VLAN). Le réseau d'une interface est **déduit de son IP**, son VLAN de celui du réseau. Filtres, fiche détaillée, import / export CSV. |
| **Network Discovery** | Scan ARP du réseau local **sans droits administrateur**, constructeur d'après la MAC, nom DNS, **rapprochement avec l'inventaire** et import sélectif. |
| **Sites, réseaux, VLAN** | Validation CIDR, sous-réseaux, détection des chevauchements, calcul du masque, de la diffusion et de la plage d'hôtes. |
| **Cartographie** | Vue logique site → réseau / VLAN → équipements, zoomable et cliquable. Aucun câblage n'est inventé. |
| **Interventions** | Suivi des opérations, et **historique automatique** de chaque modification (champ, avant, après, origine). Import / export CSV dans un fichier distinct de l'inventaire. |
| **Paramètres** | Emplacement et sauvegarde à chaud de la base, informations de version. |

<table>
<tr>
<td><img src="docs/screenshots/discovery.png" alt="Découverte réseau"></td>
<td><img src="docs/screenshots/mapping.png" alt="Cartographie"></td>
</tr>
<tr>
<td align="center"><em>Scan ARP rapproché de l'inventaire : nouveau, connu, IP modifiée, conflit…</em></td>
<td align="center"><em>Cartographie d'un site, regroupée par réseau</em></td>
</tr>
<tr>
<td><img src="docs/screenshots/inventory.png" alt="Inventaire"></td>
<td><img src="docs/screenshots/equipment-history.png" alt="Historique d'un équipement"></td>
</tr>
<tr>
<td align="center"><em>Inventaire filtrable</em></td>
<td align="center"><em>Fiche équipement : interventions et modifications</em></td>
</tr>
</table>

## Installation

### Option 1 — Exécutable Windows (recommandé)

1. Télécharger `NetworkManager-<version>-windows.zip` dans les
   [Releases](https://github.com/valentinlemarieGit/NETWORK-MANAGER/releases).
2. Décompresser l'archive, puis lancer `NetworkManager.exe`.

Rien d'autre à installer : Python et Qt sont inclus.

### Option 2 — Depuis le code source

Prérequis : [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv`), qui installe
lui-même la bonne version de Python.

```powershell
git clone https://github.com/valentinlemarieGit/NETWORK-MANAGER.git
cd NETWORK-MANAGER
uv run network-manager
```

### Essayer avec des données de démonstration

Pour découvrir l'application remplie (3 sites, 11 équipements, 6 scans, des interventions),
dans un dossier séparé de votre vraie base :

```powershell
$env:NETWORK_MANAGER_DATA_DIR = "$PWD\demo"
uv run python tools/demo_data.py
uv run network-manager
```

### Où sont les données ?

Dans un seul fichier SQLite : `%APPDATA%\NetworkManager\network-manager.db` (et les journaux
dans `logs\`). La variable `NETWORK_MANAGER_DATA_DIR` permet d'utiliser un autre dossier.
Rien n'est envoyé sur Internet.

## Prise en main

1. **Sites** : créer les implantations (ex. `ALB – Site Albi`).
2. **Réseaux** et **VLAN** : déclarer les plages (`192.168.1.0/24`) et les VLAN de chaque site.
3. **Network Discovery** : l'interface du PC et la plage sont proposées ; lancer le scan.
4. Sélectionner les nouveaux appareils, **Importer la sélection**, compléter nom et type.
5. Compléter l'inventaire (emplacement, modèle…) depuis la **fiche** de chaque équipement.
6. Suivre l'infrastructure avec le **tableau de bord**, la **cartographie** et les **interventions**.

### Import et export CSV

Deux fichiers distincts, chacun avec son modèle téléchargeable (menu **CSV** de la page
concernée) :

| Fichier | Page | Une ligne = | Colonnes principales |
|---|---|---|---|
| Équipements | Inventaire | un équipement et son interface principale | nom, type, statut, site, adresse IP, adresse MAC… |
| Interventions | Interventions | une intervention | équipement, site, numéro de série, date, type, description, technicien, résultat |

- Chaque ligne est **validée avant l'import** (aperçu avec les erreurs ligne par ligne), avec
  les mêmes règles que les formulaires ; seules les lignes valides sont importées.
- Une intervention est rattachée à son équipement **par son nom** ; le site et le numéro de
  série permettent de distinguer deux équipements homonymes. Une référence ambiguë est
  refusée plutôt que rattachée au hasard.
- Les doublons sont détectés, avec la base comme à l'intérieur du fichier.
- Format compatible Excel : séparateur `;`, UTF-8 avec BOM ; dates `AAAA-MM-JJ` ou `JJ/MM/AAAA`.

## Architecture et choix techniques

| Rôle | Technologie | Pourquoi |
|---|---|---|
| Langage | Python 3.13 | Langage de référence de l'administration et de l'automatisation réseau |
| Interface | PySide6 (Qt 6), QtCharts | Framework d'applications de bureau professionnel (modèle / vue, scène graphique) |
| Données | SQLite (`sqlite3` standard) | Base relationnelle complète dans un fichier : aucun serveur |
| Réseau | `ctypes` + API Windows `SendARP`, `psutil` | Scan ARP sans privilèges ni pilote de capture |
| Tests | pytest, pytest-qt | 197 tests : règles métier, base, interface |
| Distribution | uv, PyInstaller | Environnement reproductible (`uv.lock`), exécutable autonome |

### Organisation en couches

```
ui/            fenêtres, pages, formulaires (Qt)           ← n'exécute jamais de SQL
  │
services/      règles métier, transactions, historique      ← ne connaît pas Qt
  │
repositories/  requêtes SQL paramétrées, une classe par table
  │
db/            connexion SQLite + migrations (db/sql/NNN_*.sql)

domain/        objets métier, erreurs, calculs IPv4 et MAC (utilisé par toutes les couches)
discovery/     interfaces locales, scan ARP, constructeurs (OUI), DNS inverse
```

La logique métier ne dépend pas de l'interface : elle est testée sans ouvrir de fenêtre.

### Modèle de données

```mermaid
erDiagram
    SITE ||--o{ NETWORK : contient
    SITE ||--o{ VLAN : déclare
    SITE |o--o{ EQUIPMENT : héberge
    VLAN |o--o{ NETWORK : porte
    NETWORK |o--o{ NETWORK : "sous-réseau de"
    EQUIPMENT ||--o{ NETWORK_INTERFACE : possède
    NETWORK |o--o{ NETWORK_INTERFACE : adresse
    VLAN |o--o{ NETWORK_INTERFACE : tague
    SCAN ||--o{ SCAN_RESULT : produit
    EQUIPMENT ||--o{ INTERVENTION : subit
    EQUIPMENT ||--o{ EQUIPMENT_HISTORY : trace
```

### Décisions notables

- **IP et MAC appartiennent à l'interface, pas à l'équipement.** Un routeur a plusieurs
  interfaces dans plusieurs réseaux ; l'inventaire affiche l'interface « principale ».
- **Adresses stockées aussi en entiers.** Chaque réseau a sa plage `start_ip`–`end_ip` ;
  trouver le réseau d'une IP devient `ip BETWEEN start_ip AND end_ip`, accéléré par un index.
  Le réseau le plus précis (/24 plutôt que /16) est retenu.
- **Contraintes dans la base, pas seulement dans le code** : tables `STRICT`, `CHECK`,
  clés étrangères (`RESTRICT` / `SET NULL` / `CASCADE` selon le cas) et **index uniques
  partiels** (MAC unique quand elle est renseignée, IP unique *par réseau*, une seule
  interface principale par équipement).
- **Une IP n'est unique que sur un site** : les plages privées sont réutilisées d'un site à
  l'autre (192.168.1.0/24 à Albi et à Toulouse).
- **Migrations versionnées** (`PRAGMA user_version`), chacune dans une transaction.
- **Historique écrit dans la même transaction que la modification** : aucune modification
  sans trace, et l'origine (saisie manuelle, découverte réseau, import CSV) est conservée.
- **Le scan tourne dans un `QThread`** et ne touche jamais la base (une connexion SQLite
  appartient à son thread) : il renvoie ses résultats par signal au thread principal.

## Découverte réseau : fonctionnement et limites

Pour chaque adresse de la plage, l'application appelle la fonction Windows `SendARP` (via
`ctypes`), qui envoie une **vraie requête ARP** et renvoie l'adresse MAC qui répond — sans
droits administrateur ni pilote Npcap. 64 adresses sont interrogées en parallèle : un /24
se scanne en quelques secondes. Le constructeur est déduit des 3 premiers octets de la MAC
(registre OUI de l'IEEE, ~40 000 entrées, fourni avec l'application).

**Garde-fous** : plages privées uniquement (RFC 1918), réseau local de la machine uniquement,
/22 maximum, annulation possible. **Ne scannez que des réseaux que vous êtes autorisé à analyser.**

**Le scan propose, l'utilisateur décide** : chaque appareil est classé (nouveau, connu, IP
modifiée, MAC à compléter, conflit d'adresse, non détecté) ; rien n'est modifié dans
l'inventaire sans action explicite. Les adresses MAC aléatoires (smartphones, Windows) sont
signalées car elles peuvent changer.

**Limites assumées** :
- ARP ne traverse pas les routeurs : seul le segment local (niveau 2) est découvert.
  Une plage située derrière un routeur est refusée, car le système répondrait avec la MAC
  du routeur pour toutes les adresses.
- Les VLAN ne sont pas découverts : ils sont saisis manuellement.
- La cartographie est **logique** (appartenance aux réseaux et VLAN) : le câblage physique
  n'étant pas connu, il n'est pas représenté.
- Le scan est disponible sous Windows (et Linux via la table ARP du système).

## Développement

```powershell
uv run pytest             # 197 tests (aucun paquet réseau envoyé : réseau simulé)
uv run network-manager    # lancer l'application
.\build.ps1               # construire dist\NetworkManager-<version>-windows.zip
```

Outils :
- `tools/demo_data.py` : base de démonstration ;
- `tools/update_oui.py` : mise à jour du registre des constructeurs (fichier `oui.csv` de l'IEEE) ;
- `tools/make_icon.py` : génération de l'icône de l'application.

## Évolutions envisagées

- **Topologie physique via SNMP / LLDP** : interroger les switchs pour connaître les liens réels
  et les VLAN (l'interface `DiscoveryProvider` est prévue pour accueillir d'autres méthodes).
- Découverte complémentaire : IPv6 (NDP), mDNS / SSDP pour de meilleurs noms d'appareils.
- Thème sombre, export PDF de la cartographie, planification de scans réguliers.

## Licence

Distribué sous licence [MIT](LICENSE) : utilisation, modification et redistribution libres,
à condition de conserver la mention de copyright.

## Crédits

- Icônes : [Lucide](https://lucide.dev) (licence ISC).
- Registre des constructeurs : IEEE Registration Authority.
