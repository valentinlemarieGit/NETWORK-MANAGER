# Network Manager

[![CI](https://github.com/valentinlemarieGit/NETWORK-MANAGER/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/valentinlemarieGit/NETWORK-MANAGER/actions/workflows/ci.yml)

**Outil de bureau pour inventorier, découvrir et cartographier une infrastructure réseau.**
Sites, réseaux, VLAN, équipements et interfaces, découverte ARP du réseau local (manuelle
ou planifiée), câbles découverts par LLDP / SNMP, cartographie exportable en PDF, tableau de
bord et suivi des interventions — dans une application Windows locale, sans serveur ni base
de données à installer.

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
| **Inventaire** | Équipements et **interfaces multiples** (IPv4, **plusieurs adresses IPv6**, MAC, réseau, VLAN). Le réseau d'une interface est **déduit de son IP**, son VLAN de celui du réseau. Filtres, fiche détaillée, import / export CSV. |
| **Network Discovery** | Scan ARP du réseau local **sans droits administrateur**, constructeur d'après la MAC, nom DNS, **adresses IPv6** (table des voisins du système), **rapprochement avec l'inventaire** et import sélectif. **Scans automatiques** (toutes les 15 min à 4 h) avec alerte quand un nouvel appareil apparaît. |
| **Sites, réseaux, VLAN** | Validation CIDR, sous-réseaux, détection des chevauchements, calcul du masque, de la diffusion et de la plage d'hôtes. |
| **Cartographie** | Vue logique site → réseau / VLAN → équipements, zoomable et cliquable, **câbles découverts par LLDP** (lus par SNMP sur les switchs) avec le port de chaque côté. Aucun câblage n'est inventé. **Export PDF.** |
| **Interventions** | Suivi des opérations, et **historique automatique** de chaque modification (champ, avant, après, origine). Import / export CSV dans un fichier distinct de l'inventaire. |
| **Fiche équipement** | Identification, interfaces, câbles, historique ; **export PDF**. |
| **Import / Export** | Tous les échanges de fichiers sur une page : CSV des équipements et CSV des interventions (**deux fichiers distincts**), cartographie en PDF (vue générale ou site choisi). |
| **Paramètres** | **Thème clair, sombre ou selon Windows**, sauvegarde à chaud et **restauration** de la base, démonstration, informations de version. |

<table>
<tr>
<td><img src="docs/screenshots/discovery.png" alt="Découverte réseau"></td>
<td><img src="docs/screenshots/mapping.png" alt="Cartographie"></td>
</tr>
<tr>
<td align="center"><em>Scan ARP rapproché de l'inventaire : nouveau, connu, IP modifiée, conflit…</em></td>
<td align="center"><em>Cartographie d'un site, regroupée par réseau, avec les câbles LLDP</em></td>
</tr>
<tr>
<td><img src="docs/screenshots/lldp.png" alt="Découverte LLDP"></td>
<td><img src="docs/screenshots/mapping-dark.png" alt="Thème sombre"></td>
</tr>
<tr>
<td align="center"><em>Découverte des câbles par SNMP / LLDP (communauté jamais enregistrée)</em></td>
<td align="center"><em>Thème sombre</em></td>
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
3. Pour découvrir l'outil avec des données fictives : Paramètres → **Lancer la démonstration**.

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

Pour tester l'outil sans rien saisir ni scanner, ouvrez la **démonstration** : une base
fictive avec 3 sites, des VLAN, 11 équipements (IPv4 et IPv6), des câbles LLDP, 6 scans et
des interventions.

- **Depuis l'application** : Paramètres → **Lancer la démonstration** (une seconde fenêtre s'ouvre).
- **Directement** :

```powershell
.\NetworkManager.exe --demo          # exécutable
uv run network-manager --demo        # depuis le code source
```

La démo a **sa propre base**, recréée à chaque lancement : votre vraie base n'est ni lue
ni modifiée, et vous pouvez tout essayer (supprimer, importer, modifier) sans risque.
Le titre de la fenêtre et la barre d'état indiquent « DÉMONSTRATION ».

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
7. Optionnel : **Network Discovery → Scan automatique** pour surveiller le réseau, et
   **Cartographie → Câbles (LLDP)…** pour dessiner les câbles entre switchs, routeurs et bornes.

### Import et export CSV

Deux fichiers distincts, chacun avec son modèle téléchargeable, depuis la page
**Import / Export** ou le menu **CSV** de la page concernée :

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

### Sauvegardes et restauration

- **Avant chaque import** (CSV des équipements, CSV des interventions, découverte réseau), une
  copie de la base est créée d'office dans le sous-dossier `sauvegardes` du dossier des données.
  Si cette copie échoue, **l'import est annulé** et rien n'est modifié.
- **Paramètres → Restaurer une sauvegarde…** liste les copies avec leur date, leur motif et leur
  contenu, ou permet de choisir un autre fichier. La base actuelle est copiée avant d'être
  remplacée : une restauration peut donc être annulée.
- Une sauvegarde d'une version antérieure est mise à jour automatiquement (sur une copie : le
  fichier d'origine n'est pas modifié). Un fichier endommagé, étranger ou plus récent est refusé.
- Les 20 dernières copies d'import sont conservées. Les copies manuelles et « avant restauration »
  ne sont jamais supprimées par l'application.
- Les sauvegardes sont sur le même disque que la base : pour vous protéger d'une panne, copiez-les
  aussi ailleurs (clé USB, autre PC).

## Architecture et choix techniques

| Rôle | Technologie | Pourquoi |
|---|---|---|
| Langage | Python 3.13 | Langage de référence de l'administration et de l'automatisation réseau |
| Interface | PySide6 (Qt 6), QtCharts | Framework d'applications de bureau professionnel (modèle / vue, scène graphique) |
| Données | SQLite (`sqlite3` standard) | Base relationnelle complète dans un fichier : aucun serveur |
| Réseau | `ctypes` + API Windows `SendARP`, `psutil` | Scan ARP sans privilèges ni pilote de capture |
| SNMP | pysnmp (v2c, lecture seule) | Lecture standard de la table LLDP-MIB, quel que soit le constructeur |
| PDF | `QPdfWriter`, `QTextDocument` (Qt) | Export vectoriel sans dépendance supplémentaire |
| Tests | pytest, pytest-qt | 289 tests : règles métier, base, interface, vrai agent SNMP local |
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
discovery/     interfaces locales, scan ARP, constructeurs (OUI), DNS inverse, LLDP par SNMP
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
    EQUIPMENT ||--o{ PHYSICAL_LINK : "câblé à (LLDP)"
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
  L'interrogation SNMP suit le même principe.
- **Un câble n'est enregistré qu'une fois**, quel que soit le côté qui l'annonce : l'équipement
  de plus petit identifiant est toujours rangé en premier (contrainte `CHECK` en base).
- **Les couleurs sont des rôles** (fond, texte secondaire, succès…) définis dans deux palettes
  de mêmes clés : le thème sombre ne touche à aucun écran. Les exports PDF utilisent toujours
  la palette claire.
- **Les paramètres sont dans la base** (table `app_setting`) : ils suivent le fichier de
  données lors d'une sauvegarde ou d'un changement de PC.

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
- Les réseaux déclarés (plages, sous-réseaux) sont en IPv4 ; les adresses IPv6 sont enregistrées
  sur les interfaces, sans préfixe IPv6 déclaré par site.
- Sans LLDP, la cartographie reste **logique** (appartenance aux réseaux et VLAN) : seuls
  les câbles réellement annoncés par LLDP sont dessinés, jamais supposés.
- Le scan est disponible sous Windows (et Linux via la table ARP du système).

### IPv6

Un réseau IPv6 /64 compte plus de 18 milliards de milliards d'adresses : on ne peut pas le
balayer comme un /24 en IPv4. Après le scan ARP, l'application lit donc la **table des voisins
IPv6** du système (NDP, l'équivalent IPv6 d'ARP, via l'API Windows `GetIpNetTable2`), sans rien
envoyer sur le réseau, et rattache chaque adresse IPv6 à l'appareil qui a la **même MAC**.

- Seuls les appareils ayant récemment communiqué en IPv6 avec le PC y figurent (la box, presque toujours).
- À l'import, les adresses publiques et privées (ULA) sont enregistrées ; les adresses locales
  au lien (`fe80::`) sont affichées mais pas enregistrées, car elles ne servent qu'au segment local.
- Une interface peut avoir plusieurs adresses IPv6 ; une adresse publique ne peut appartenir
  qu'à un seul équipement.

### Scans automatiques

Toutes les 15 min, 30 min, 1 h ou 4 h, tant que l'application est ouverte. La plage et ses
garde-fous sont **revérifiés avant chaque scan** : si le PC a changé de réseau (portable),
le scan est ignoré. Un nouvel appareil fait clignoter l'application dans la barre des tâches
et affiche un compteur sur « Network Discovery ».

### Câbles par LLDP / SNMP

Les équipements qui ont **LLDP** activé (switchs, routeurs, bornes, téléphones IP) connaissent
leur voisin direct sur chaque port. L'application lit cette table (LLDP-MIB, standard IEEE
802.1AB) par **SNMP v2c en lecture seule**, puis reconnaît chaque voisin dans l'inventaire
par sa MAC, son adresse d'administration ou son nom. Un voisin inconnu est signalé, jamais créé.

- La **communauté SNMP** est demandée à chaque recherche et **n'est jamais enregistrée**.
- Un câble débranché disparaît à la recherche suivante ; si LLDP est désactivé sur un
  équipement, ses câbles connus sont conservés.
- Prérequis côté réseau : SNMP v2c activé, PC autorisé (liste d'accès), port UDP 161 ouvert.

## Développement

```powershell
uv run pytest             # 289 tests (réseau et SNMP simulés ; un agent SNMP local sur 127.0.0.1)
uv run network-manager    # lancer l'application
.\build.ps1               # construire dist\NetworkManager-<version>-windows.zip
```

Outils :
- `tools/demo_data.py` : base de démonstration dans un dossier précis (sinon : option `--demo`) ;
- `tools/update_oui.py` : mise à jour du registre des constructeurs (fichier `oui.csv` de l'IEEE) ;
- `tools/make_icon.py` : génération de l'icône de l'application ;
- `tools/check_executable.py` : essai de l'archive Windows (démarrage, démonstration, arrêt) ;
- `tools/release_notes.py` : texte d'une Release, repris du CHANGELOG.

### Publier une version

À chaque push, GitHub Actions lance les tests sur un Windows neuf ; sur `main`, il construit aussi
l'exécutable et vérifie qu'il démarre. Pour publier une version :

1. mettre le même numéro dans `pyproject.toml` et `src/network_manager/__init__.py`, puis lancer `uv lock` ;
2. renommer la section « Non publié » du `CHANGELOG.md` en `## [0.2.3] — AAAA-MM-JJ` ;
3. commiter et pousser, puis pousser le tag :

```powershell
git tag -a v0.2.3 -m "Network Manager 0.2.3"
git push origin v0.2.3
```

La Release est alors créée avec son archive, son empreinte SHA-256 et les notes du CHANGELOG.
Rien n'est publié si un test échoue, si l'exécutable ne démarre pas ou si les numéros diffèrent.

## Évolutions envisagées

- **Réseaux IPv6** : déclarer les préfixes (`2a01:…::/64`) de chaque site et y rattacher
  automatiquement les adresses IPv6, comme les réseaux IPv4.
- **SNMP v3** (authentification et chiffrement) et lecture des VLAN des ports de switch.
- Découverte complémentaire : mDNS / SSDP pour de meilleurs noms d'appareils.
- Notification Windows (zone de notification) pour les scans automatiques, application réduite.

## Licence

Distribué sous licence [MIT](LICENSE) : utilisation, modification et redistribution libres,
à condition de conserver la mention de copyright.

## Crédits

- Icônes : [Lucide](https://lucide.dev) (licence ISC).
- Registre des constructeurs : IEEE Registration Authority.
