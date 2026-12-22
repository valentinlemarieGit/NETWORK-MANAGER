# Journal des versions

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et les numéros de
version suivent le [versionnage sémantique](https://semver.org/lang/fr/) : `MAJEUR.MINEUR.CORRECTIF`.

## [0.2.3] — 2026-12-22

### Corrections

- Cartographie : la barre d'outils est répartie sur deux lignes ; listes et boutons ne se
  chevauchent plus quand la fenêtre est moins large qu'environ 1 500 pixels.
- Cartographie : la légende passe à la ligne au lieu d'être coupée dans une fenêtre étroite.

### Projet

- Tests, construction et essai de l'exécutable, et publication des Releases avec GitHub Actions.

## [0.2.2] — 2026-12-07

### Ajouts

- **Sauvegarde imposée avant chaque import** (CSV des équipements, CSV des interventions,
  découverte réseau) : si la copie échoue, l'import est annulé. Les 20 dernières sont conservées.
- **Restauration d'une sauvegarde** depuis les Paramètres : liste des copies ou autre fichier,
  contrôle du fichier, confirmation, et copie de la base actuelle avant remplacement.

### Corrections

- Une sauvegarde manuelle qui échoue n'efface plus l'ancien fichier du même nom.
- Paramètres : la page défile dans une petite fenêtre, au lieu d'écraser les cartes et les boutons.

### Installation

Télécharger `NetworkManager-0.2.2-windows.zip`, décompresser et lancer `NetworkManager.exe`.
Une base d'une version antérieure est mise à jour automatiquement au premier lancement ;
pensez à en faire une copie avant (Paramètres → Sauvegarder une copie).

Empreinte SHA-256 de l'archive :
`0F70768AA7A7D6ED9AC792BD05985AA19ABA18BC9C84FF06AF7FA73853E45C84`

## [0.2.1] — 2026-12-02

### Ajouts

- **Mode démonstration** : Paramètres → « Lancer la démonstration », ou `NetworkManager.exe --demo`.
  Base fictive séparée (3 sites, 11 équipements IPv4 / IPv6, câbles LLDP, scans, interventions),
  recréée à chaque lancement ; la vraie base n'est ni lue ni modifiée.
- **Page Import / Export** : CSV des équipements et CSV des interventions (deux fichiers
  distincts, chacun dans sa carte), et export PDF de la cartographie : vue générale de tous
  les sites ou site choisi, regroupé par réseau ou par VLAN.
- Network Discovery : le PC qui lance le scan est signalé « Ce PC » dans les résultats.
- **IPv6** : plusieurs adresses IPv6 par interface (formulaire, fiche, CSV `adresses_ipv6`, PDF),
  avec validation et contrôle des doublons ; la découverte lit la table des voisins IPv6 du
  système et associe les adresses aux appareils par leur MAC (migration 008).

### Modifications

- Import / export CSV : actions communes aux pages Inventaire, Interventions et Import / Export.
- Schéma de base version 8 (migration 008, appliquée automatiquement à l'ouverture).

### Installation

Télécharger `NetworkManager-0.2.1-windows.zip`, décompresser et lancer `NetworkManager.exe`.
Une base existante est mise à jour automatiquement au premier lancement ; pensez à en faire
une copie avant (Paramètres → Sauvegarder une copie).

Empreinte SHA-256 de l'archive :
`A59569BFFD36529F78E98FA8D44C2336E00D9D682B7502C141FD7B6773B2F739`

## [0.2.0] — 2026-12-02

### Ajouts

- **Scans automatiques** : planification toutes les 15 min, 30 min, 1 h ou 4 h ; garde-fous
  revérifiés avant chaque scan ; alerte (barre des tâches et compteur dans le menu) quand un
  nouvel appareil apparaît ; origine du scan (manuel ou automatique) conservée.
- **Câbles par LLDP / SNMP** : lecture de la table LLDP des switchs, routeurs et bornes
  (SNMP v2c, lecture seule, communauté jamais enregistrée) ; câbles dessinés sur la carte avec
  le port de chaque côté, listés dans la fiche équipement et son export PDF.
- **Thème sombre** (ou selon le réglage de Windows), choisi dans les Paramètres.
- **Export PDF** de la cartographie (A4 paysage) et de la fiche équipement (A4 portrait).

### Modifications

- Schéma de base version 7 (migrations 006 et 007, appliquées automatiquement à l'ouverture).
- Les paramètres de l'application sont enregistrés dans la base de données.
- Cases à cocher redessinées, lisibles dans les deux thèmes.
- Nouvelle dépendance : `pysnmp`.

### Installation

Télécharger `NetworkManager-0.2.0-windows.zip`, décompresser et lancer `NetworkManager.exe`.
Une base existante (version 0.1.0) est mise à jour automatiquement au premier lancement ;
pensez à en faire une copie avant (Paramètres → Sauvegarder une copie).

Empreinte SHA-256 de l'archive :
`0D1535C9DCB8843E9C5E9135952C042E285F1B38DE11D0C47211437E4223584F`

## [0.1.0] — 2026-12-02

Première version publique.

### Fonctionnalités

- **Tableau de bord** : indicateurs (sites, réseaux, VLAN, équipements, actifs et inconnus au
  dernier scan), répartitions par site, type, VLAN et réseau, évolution des scans.
- **Inventaire** : équipements avec plusieurs interfaces réseau ; réseau déduit de l'adresse IP
  et VLAN hérité du réseau ; fiche détaillée ; filtres par site, réseau, VLAN, type et statut.
- **Sites, réseaux, VLAN** : validation CIDR, sous-réseaux, détection des chevauchements,
  calcul du masque, de la diffusion et de la plage d'hôtes.
- **Network Discovery** : scan ARP du réseau local sans droits administrateur (API Windows
  `SendARP`), constructeur d'après la MAC (registre OUI de l'IEEE), nom DNS, rapprochement
  avec l'inventaire et import sélectif.
- **Cartographie logique** : sites, réseaux ou VLAN, équipements ; zoom et navigation.
- **Interventions** et **historique automatique** des modifications.
- **Import / export CSV** en deux fichiers distincts : équipements et interventions.
- **Paramètres** : informations sur la base et sauvegarde à chaud.

### Installation

Télécharger `NetworkManager-0.1.0-windows.zip`, décompresser l'archive et lancer
`NetworkManager.exe` (Windows 10 ou 11, 64 bits). Aucune installation n'est nécessaire.

Empreinte SHA-256 de l'archive :
`67E70647F5F287EEEE99B46830831AA4A197259EE8540CC94E921C39C7B88B3B`

### Limites connues

- Le scan ARP ne découvre que le réseau local (niveau 2) : ni les VLAN, ni les équipements
  situés derrière un routeur.
- L'exécutable n'est pas signé : Windows SmartScreen peut afficher un avertissement au premier
  lancement (« Informations complémentaires » puis « Exécuter quand même »).
