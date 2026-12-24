<p align="center"><img src="ressources/statutheque.svg" alt="Logo de Statuthèque" width="160"></p>

# Statuthèque

Statuthèque recherche les statuts d'une liste de taxons : protections, listes rouges, directives européennes, conventions internationales, déterminance ZNIEFF, plans nationaux d'action… Il les lit dans TAXREF, le référentiel du Muséum national d'Histoire naturelle, pour la région ou le territoire d'outre-mer de votre étude, et les enregistre dans un fichier Excel.

## Avant de commencer

- Un fichier Excel (.xlsx, .xls) ou CSV, avec une colonne de taxons, au choix :
  - identifiants TAXREF (CD_REF ou CD_NOM) ;
  - noms scientifiques, avec ou sans auteur (« Capra ibex » ou « Capra ibex L. ») ;
  - noms vernaculaires (« Crapaud commun »).
- Une connexion à Internet : le programme interroge TAXREF en direct.

Rien à installer : il suffit du fichier `Statuthèque.exe`.

### Sous Linux ou macOS

`Statuthèque.exe` ne fonctionne que sous Windows. Sous Linux ou macOS, le programme se lance depuis son code source, avec Python 3.12. Téléchargez le code source, décompressez-le, puis, dans un terminal ouvert dans ce dossier :

```
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Les deux premières commandes, à faire une seule fois, installent les bibliothèques du programme dans un dossier `.venv`. Sous Ubuntu ou Debian, il faut d'abord le paquet `python3-venv`. La troisième lance le programme. Le terminal remplace alors la fenêtre noire, et le barème des enjeux se place à côté de `main.py`.

Les tests automatiques du programme passent sous Linux et macOS (Mac à puce Apple).

## Utilisation

1. Double-cliquez sur `Statuthèque.exe`. Une fenêtre noire s'ouvre : elle affiche le détail du traitement. Ne la fermez pas.
2. Choisissez votre fichier.
3. Choisissez la colonne des taxons. Le programme devine ce qu'elle contient : vérifiez son choix. Cochez si besoin les autres colonnes à recopier.
4. Choisissez la région (découpage d'avant 2016) ou le territoire d'outre-mer. La liste propose la dernière région utilisée. Puis la case :
   - cochée : toutes les lignes de votre fichier, avec les statuts ajoutés (si 500 taxons au plus ont un statut ; au-delà, une ligne par taxon) ;
   - décochée : une ligne par taxon.
5. Choisissez où enregistrer le fichier de résultats.

Le traitement dure de quelques secondes à plusieurs minutes. Le bouton « Annuler » l'arrête. Une fenêtre annonce la fin, avec les points à vérifier s'il y en a.

## Le fichier de résultats

- Première feuille « Statuts » : les éventuelles colonnes à recopier, 
une colonne par type de statut et, si les enjeux sont calculés, les colonnes « Enjeux » et « Détail de l'enjeu ».
- Feuilles de contrôle, seulement s'il y a quelque chose à signaler :
  - « Correspondance des noms » : le taxon retenu pour chaque nom. À relire, surtout les noms marqués « à vérifier » : un nom peut désigner plusieurs taxons ;
  - « Contrôle des identifiants » : synonymes remplacés par leur taxon de référence, et identifiants introuvables dans TAXREF ;
  - « Taxons supra-spécifiques » : genres, familles… de votre liste, dont les espèces peuvent avoir des statuts ;
  - « Listes régionales » (métropole) : les listes rouges régionales et les listes ZNIEFF que le programme n'a pas gardées, et les taxons à vérifier ;
  - « Contrôle TAXREF » : statuts que le programme n'a pas pu vérifier.
- Une feuille « Informations » : région, date de la recherche, versions de TAXREF et du programme.

## Calcul des enjeux (facultatif)

Si un fichier `bareme_enjeux.json` (le barème des enjeux) est placé à côté de `Statuthèque.exe` et s'il a des règles pour le lieu choisi (la métropole, ou le territoire d'outre-mer : chacun écrit les siennes), le programme calcule aussi un niveau d'enjeu par taxon, dans une colonne « Enjeux ».

La fenêtre des options indique s'ils seront calculés pour le lieu choisi.

L'enjeu est le plus haut des niveaux proposés par les statuts du taxon. La colonne « Détail de l'enjeu » donne le niveau proposé par chaque statut, du plus haut au plus bas, ou la raison d'un enjeu « À déterminer ».

## À savoir avant d'utiliser les résultats

- Une case vide ne prouve pas l'absence de statut : un taxon introuvable dans TAXREF n'a aucun statut affiché (voir les feuilles de contrôle).
- Les statuts sont ceux de TAXREF le jour de la recherche.
- Les statuts sont regroupés par taxon de référence (CD_REF), y compris ceux qu'un texte attribue à un nom devenu synonyme (sous-espèce, variété ou forme rattachée depuis à l'espèce, par exemple). Le nom cité dans le texte n'apparaît pas dans les résultats : un taxon peut sembler protégé alors que le texte n'en vise qu'une partie. Avant d'utiliser un statut, vérifiez le nom cité dans le texte source.
- Seuls les statuts qui s'appliquent au lieu choisi sont gardés : France entière, région et départements. Le programme précise aussi ce que TAXREF rattache à toute la France :
  - un plan national d'action limité à une zone n'apparaît que dans cette zone ;
  - les conventions de Barcelone (Méditerranée) et OSPAR (Atlantique, Manche, mer du Nord) ne sont gardées que dans les régions qui bordent cette mer ;
  - les textes propres à l'outre-mer sont écartés en métropole.
- Listes rouges régionales et listes ZNIEFF (métropole) : un taxon peut figurer à la fois sur une liste de l'ancienne région, sur une liste de la région actuelle et sur une liste départementale. Le programme ne garde que la plus récente.
  - Si les listes ont la même année, ou si l'année manque : celle de la région actuelle est gardée, sinon celle de l'ancienne région.
  - Un taxon que la liste plus récente ne cite pas garde l'ancienne liste. Il n'a peut-être pas été évalué par la nouvelle liste : c'est à vérifier. La fenêtre de fin le signale.
  - Le détail (listes écartées, taxons à vérifier) est dans la feuille « Listes régionales ».
- Oiseaux : certaines listes rouges régionales ne portent que sur une saison. La case l'indique alors devant la catégorie : « hivernants : NA », ou « hivernants : NA; nicheurs : NT » quand l'oiseau figure sur les deux listes. Une catégorie sans saison vient d'une liste de nicheurs, ou d'une liste qui ne distingue pas les saisons.
- Outre-mer : en Nouvelle-Calédonie et en Polynésie française, la portée juridique des statuts nationaux affichés n'a pas été vérifiée.

## En cas de problème

- Un message explique ce qui bloque (ex: fichier illisible, TAXREF injoignable…).
- La fenêtre noire se ferme avec le programme : en cas de souci, faites-en une capture d'écran avant de cliquer sur « OK ».

## Licence

Logiciel libre (licence GNU GPL, version 3 ou ultérieure), fourni sans aucune garantie : voir le fichier `LICENSE`.

Copyright (C) 2025-2026 Elisa Fage. Contributions de Christopher Alléné (2025).

Maintenance du programme (fabrication, code, format du barème) : voir `DEVELOPPEMENT.md`.
