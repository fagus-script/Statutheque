# Statuthèque — documentation technique

Ce fichier s'adresse à la personne qui maintient le programme : règles détaillées des statuts, format du barème des enjeux, fabrication de l'exécutable, organisation du code. Le mode d'emploi est dans `README.md`.

Les statuts sont lus dans l'API TAXREF du MNHN : https://taxref.mnhn.fr/api

## Lancer le programme avec Python

- Depuis Python, dans le dossier du programme : `.venv\Scripts\python.exe main.py`
- Sous Linux ou macOS, dans le dossier du programme : `.venv/bin/python main.py`

La fenêtre des options s'ouvre sur la région ou le territoire validé la fois précédente. Ce choix est gardé dans `%APPDATA%\Statutheque\preferences.ini` (sous Linux et macOS : `~/.config/Statutheque/preferences.ini`), qui peut être supprimé sans risque.

## Statuts recherchés 

Pour une région de métropole, le tableau compte une colonne par type de statut, dans cet ordre :

- directives européennes : Directive Habitats, Directive Oiseaux ;
- protections : Protection Nationale, Protection Régionale, Protection départementale ;
- listes rouges : Liste rouge mondiale, Liste rouge européenne, Liste rouge nationale, Liste rouge régionale, puis, pour les oiseaux, la liste rouge nationale par saison (Liste rouge nationale - Hivernant, - Nicheur, - Visiteur) ;
- ZNIEFF Déterminantes, Plan National d'Action ;
- Lutte contre certaines espèces, Interdiction d'introduction ;
- conventions internationales : Convention de Berne, Convention de Bonn, Convention de Barcelone, Convention OSPAR ;
- Réglementation, Réglementation sans objet ;
- puis l'enjeu et son détail, si un barème est fourni.

Contenu des cases :

- conventions : l'annexe (« Annexe II »), et pour la convention de Bonn les accords qui en découlent (« Accord EUROBATS - ANNEXE 1; Annexe II ») ;
- listes rouges : la catégorie (LC, NT, VU…) ; en liste rouge régionale, précédée de la saison pour un oiseau (« hivernants : NA ») ou du département (« Cher : LC ») : voir « Listes rouges régionales et ZNIEFF (métropole) » ;
- Interdiction d'introduction, Réglementation, Réglementation sans objet : l'intitulé complet de chaque texte, suivi de l'article ou de l'annexe, car un même type regroupe des textes très différents (convention CITES, espèces de gibier, arrêtés départementaux…).

Les textes propres à l'outre-mer (protocole SPAW de la région Caraïbe, convention de Nairobi, liste des espèces végétales réglementées dans les départements d'outre-mer) sont rattachés par TAXREF à la France entière. Ils sont écartés en métropole, et le terminal indique le nombre de lignes écartées et le nom des textes.

Plans nationaux d'action : TAXREF les rattache tous à la France entière. 21 plans sur 49 (relevés le 14/12/2026) sont pourtant limités à une zone : ils ne sont affichés que pour les régions ou territoires concernés, et le terminal nomme les plans écartés ailleurs.

  - Métropole : Corse (sittelle corse, mouflon de Corse, buglosse crépue, statices endémiques) ; Haute-Normandie (flore de la vallée de la Seine normande) ; Aquitaine (bords d'étangs des Landes et de Gironde) ; Provence-Alpes-Côte d'Azur (nivéole de Nice et Corniches de la Riviera).
  - Outre-mer : 14 plans, par exemple les pétrels endémiques de La Réunion ou la couleuvre de Mayotte. Ceux des tortues marines des Antilles françaises ne sont pas affichés à Saint-Barthélemy, qui n'est pas concernée d'après le plan 2020-2029 lui-même.

Un plan qui vise une espèce sans nommer de zone (apron du Rhône, desman des Pyrénées…) est affiché partout.

Conventions marines : TAXREF rattache les conventions de Barcelone (Méditerranée) et OSPAR (Atlantique du Nord-Est, Manche et mer du Nord comprises) à toute la métropole, alors que chacune ne s'applique qu'à sa mer, estuaires compris. Elles ne sont donc gardées que pour les régions qui bordent cette mer : Barcelone en Languedoc-Roussillon, Provence-Alpes-Côte d'Azur et Corse ; OSPAR dans les huit régions de la Manche et de l'Atlantique, du Nord-Pas-de-Calais à l'Aquitaine. Ailleurs, leurs colonnes restent vides et le terminal indique le nombre de lignes écartées. Conséquence : dans une région sans côte, un poisson migrateur (Saumon atlantique, Anguille européenne…) n'a pas ces conventions.

## Listes rouges régionales et ZNIEFF (métropole)

Pour une ancienne région, TAXREF peut donner à un même taxon des listes de plusieurs niveaux (champ `locationAdminLevel`) : région actuelle (« Région »), ancienne région, département. Après le tri par région, `garder_listes_recentes` (`modele/listes_recentes.py`) ne garde, pour chaque taxon, type de statut et saison, que le niveau de la liste la plus récente. La règle vient d'AutoUpdateTAXREF ; les choix propres à Statuthèque ont été validés les 20 et 21/12/2026 :

- l'année d'une liste est celle de son document source (fiche `https://taxref.mnhn.fr/api/sources/{id}`, champ `year`). Ces fiches ne sont lues que là où plusieurs niveaux coexistent ;
- à année égale, ou si une année est inconnue (fiche illisible, ligne sans identifiant de source), le niveau préféré est gardé : région actuelle, puis ancienne région, puis département. Une année inconnue est signalée dans la fenêtre de fin ;
- la règle s'applique taxon par taxon. Un taxon que la liste plus récente ne cite pas garde l'ancienne : TAXREF ne relie un taxon à une liste que si elle le cite, et ne dit pas pourquoi un taxon en est absent. Il est signalé (« à vérifier ») si les deux listes ont au moins un taxon du fichier en commun, c'est-à-dire si elles portent sur les mêmes espèces ;
- seules les listes rouges régionales et les listes ZNIEFF sont concernées : un texte réglementaire plus récent n'abroge pas un texte plus ancien (les deux arrêtés de protection nationale du brochet, de 1988 et 2008, restent affichés) ;
- la règle ne s'applique pas outre-mer, où les niveaux sont organisés autrement.

La feuille « Listes régionales » détaille les lignes écartées et les listes gardées à vérifier : taxon, type de statut, constat, liste concernée (citation courte et identifiant de la source), année, niveau, lieu et valeur, puis la liste retenue ou plus récente, avec son niveau et son lieu. Les constats sont : écartée parce qu'une liste plus récente existe à un autre niveau ; écartée à même année ; écartée à année inconnue ; gardée, à vérifier.

Saisons :

- TAXREF ne donne la saison d'une liste (nicheurs, hivernants, de passage) que dans le titre de sa source, en italique dans la citation (`detecter_saisons`). Seul ce titre est lu : l'éditeur « Bretagne Grands Migrateurs », cité après le titre, faisait passer les listes des poissons et des écrevisses de Bretagne pour des listes d'oiseaux de passage ;
- la saison ne compte que pour un oiseau (`saisons_des_lignes`) : deux listes réunissent des oiseaux nicheurs et d'autres groupes (Auvergne-Rhône-Alpes, 2024, avec des mammifères ; Corse, 2017, avec des reptiles et des amphibiens). La classe du taxon (« Aves ») est lue sur sa fiche TAXREF, pour les seuls taxons d'une liste dont le titre nomme une saison (`ajouter_classe_des_taxons`) : 2 à 5 requêtes par région. Les reptiles n'ont pas de classe dans TAXREF ;
- des saisons différentes ne se comparent pas.

Case de la liste rouge régionale (`formater_listes_rouges_regionales`, dans `modele/tableau_statuts.py`) :

- la saison est écrite devant la catégorie pour une liste d'hivernants ou d'oiseaux de passage (« hivernants : NA »), et pour une liste de nicheurs si la case réunit plusieurs saisons (« hivernants : NA; nicheurs : NT ») ;
- rien n'est écrit pour une liste de plusieurs saisons : celle des oiseaux nicheurs, de passage et hivernants de Provence-Alpes-Côte d'Azur (2020) ne dit pas à quelle saison se rapporte chaque catégorie ;
- une liste départementale serait précédée du nom du département (« Cher : LC ») ;
- les enjeux lisent la catégorie après le dernier « : ».

Relevé du 21/12/2026 (75 616 lignes de liste rouge régionale) : niveaux « Région » et « Ancienne région » seulement, aucune liste départementale. Un taxon n'a deux niveaux pour une même ancienne région qu'en Alsace : 114 poissons et orthoptères, dont les listes du Grand Est (2025 et 2024) sont plus récentes que celles d'Alsace (2014). 14 titres nomment une saison : 12 listes d'oiseaux et les deux listes mixtes.

Limites connues :

- en Provence-Alpes-Côte d'Azur, la saison de chaque catégorie reste inconnue (case « LC; NA ») ;
- une case qui réunit nicheurs et hivernants peut donner un enjeu « À déterminer » : la liste rouge régionale n'a pas de colonnes par saison, contrairement à la nationale ;
- listes ZNIEFF : aucun choix entre niveaux n'a été observé sur des données réelles (essai du 21/12/2026 : listes de l'ancienne région en Alsace, listes départementales en Rhône-Alpes), et leurs titres n'ont pas été recensés.

## Outre-mer

La fenêtre des options propose, après les régions de métropole, 15 territoires d'outre-mer : Guadeloupe, Martinique, Guyane, La Réunion, Mayotte, Saint-Pierre-et-Miquelon, Saint-Barthélemy, Saint-Martin, Wallis-et-Futuna, Polynésie française, Nouvelle-Calédonie, Clipperton, et les Terres australes et antarctiques françaises (TAAF) en trois parties : îles Éparses, îles subantarctiques, Terre-Adélie.

Pour un territoire :

- les statuts gardés sont ceux de la France entière et ceux des lieux TAXREF du territoire (territoire, région, département, collectivité, provinces de Nouvelle-Calédonie, selon le cas) ;
- les colonnes du tableau suivent une liste fixe de types de statut propre à chaque territoire, relevée dans TAXREF le 12/12/2026. Les types ajoutés pour la métropole (conventions, listes rouges mondiale et européenne, réglementations autres que la lutte contre certaines espèces) n'y sont pas recherchés ;
- filet de sécurité : si TAXREF renvoie un type de statut absent de cette liste, il n'est pas affiché, mais la fenêtre de fin et le terminal le signalent. La liste du territoire est alors à compléter (voir « Où modifier quoi ») ;
- les enjeux ne sont calculés que si le barème a des règles pour ce territoire (rubrique `outre_mer`, voir « Enjeux (facultatif) ») ;
- un nom vernaculaire partagé par plusieurs taxons est départagé selon la présence de chaque taxon dans le territoire choisi (fiche TAXREF), et non plus en métropole.

Limite connue : en Nouvelle-Calédonie et en Polynésie française, la portée juridique des statuts nationaux affichés n'a pas été vérifiée.

## Enjeux (facultatif)

Le programme est fourni sans barème des enjeux. Sans barème, il recherche les statuts normalement et ne calcule pas d'enjeu. Pour en calculer, il faut lui donner un barème, dans un fichier à part nommé `bareme_enjeux.json` :

- **Où le placer** : à côté de `Statuthèque.exe`, ou de `main.py` si le programme est lancé avec Python. Il est lu à chaque lancement : le modifier ne demande pas de refabriquer l'exécutable. Git l'ignore, il faut donc en garder une copie ailleurs.
- **Quand il sert** : en métropole ou dans un territoire d'outre-mer, si le barème a des règles pour ce lieu. Les enjeux sont calculés avec ou sans les lignes d'origine, sans limite de nombre de taxons : avec une ligne par taxon, seule la classification de chaque taxon est lue dans TAXREF, par lots de 100 (`enjeux_par_taxon`, dans `modele/enjeux.py`). Sans ce fichier, la fenêtre des options ne parle pas des enjeux ; avec un barème sans règles pour le lieu choisi, elle le signale.
- **En cas d'erreur dans le fichier** : le programme s'arrête avant la première question et indique ce qu'il faut corriger. Il ne continue pas sans enjeux, ce qui pourrait passer inaperçu.

Exemple de barème. Il est **fictif et sans valeur écologique** : il montre seulement la forme du fichier, les règles sont à définir par chaque utilisateur.

```json
{
  "commentaire": "Exemple fictif, sans valeur écologique.",
  "niveaux": ["Bas", "Moyen", "Haut"],
  "groupes": [
    {
      "champ": "classe",
      "valeurs": ["Aves"],
      "listes_rouges": {
        "colonnes": ["Liste rouge régionale", "Liste rouge nationale"],
        "niveaux": {"LC": "Bas", "NT": "Moyen", "VU": "Haut"}
      },
      "annexes_ou_articles": [
        {"colonne": "Directive Oiseaux", "textes": ["Annexe I"], "niveau": "Moyen"}
      ]
    },
    {
      "champ": "regne",
      "valeurs": ["Plantae"],
      "listes_rouges": {
        "colonnes": ["Liste rouge nationale"],
        "niveaux": {"VU": "Haut"}
      },
      "colonnes_renseignees": [
        {"colonnes": ["Protection Nationale", "Protection Régionale"], "niveau": "Moyen", "niveau_maximal": "Haut"}
      ]
    }
  ],
  "outre_mer": {
    "La Réunion": {
      "groupes": [
        {
          "champ": "classe",
          "valeurs": ["Aves"],
          "listes_rouges": {
            "colonnes": ["Liste rouge nationale"],
            "niveaux": {"LC": "Bas", "VU": "Haut"}
          },
          "colonnes_renseignees": [
            {"colonnes": ["Protection départementale"], "niveau": "Moyen"}
          ]
        }
      ]
    }
  }
}
```

Rubriques du fichier :

- `niveaux` : les niveaux d'enjeu, du plus bas au plus haut. « À déterminer » est ajouté par le programme ;
- `groupes` : les groupes de taxons, pour la métropole. Un taxon suit le premier groupe qui le reconnaît. Facultatif si la rubrique `outre_mer` est présente : sans `groupes`, pas d'enjeux en métropole ;
- `champ` et `valeurs` : comment reconnaître les taxons du groupe. `champ` est `regne`, `classe`, `ordre` ou `groupe` (le groupe vernaculaire de TAXREF : « Oiseaux », « Mammifères », « Reptiles »…), et `valeurs` s'écrit comme dans TAXREF. Une rubrique peut être vide dans TAXREF, comme la classe de certains reptiles : choisir alors un autre `champ` ;
- `listes_rouges` : les colonnes de liste rouge à lire, et le niveau de chaque catégorie ;
- `annexes_ou_articles` (facultatif) : un niveau si la colonne cite l'une des annexes ou l'un des articles ;
- `colonnes_renseignees` (facultatif) : un niveau si l'une des colonnes est remplie ;
- `niveau_maximal` (facultatif, dans une règle de `annexes_ou_articles` ou de `colonnes_renseignees`) : le haut d'une fourchette, pour un statut qui peut justifier plusieurs niveaux. Le `niveau` de la règle en est alors le minimum. Il doit être plus haut que `niveau` ;
- `outre_mer` (facultatif) : les règles de chaque territoire, sous son nom écrit comme dans la fenêtre des options (« La Réunion », « TAAF – Terre-Adélie »…). Chaque territoire a ses `groupes`, écrits comme ceux de la métropole ; les `niveaux` sont communs à tous les lieux. Un territoire absent de cette rubrique n'a pas d'enjeux. À Saint-Pierre-et-Miquelon, Saint-Barthélemy et Clipperton, territoires sans colonne de liste rouge, `listes_rouges` est facultatif ; partout, un groupe doit avoir au moins une règle (`listes_rouges`, `annexes_ou_articles` ou `colonnes_renseignees`) ;
- `commentaire` (facultatif) : texte libre, permis partout et ignoré par le programme.

Les noms des colonnes s'écrivent comme dans le tableau des résultats du lieu : voir « Statuts recherchés en métropole » et, pour un territoire, sa liste fixe de types de statut (`TERRITOIRES_OUTRE_MER`, dans `modele/territoires_outre_mer.py`). Une colonne inconnue est signalée avec la liste des colonnes possibles.

L'enjeu d'un taxon est le plus haut des niveaux proposés par ses statuts. Une règle avec fourchette propose son minimum : le maximum n'est écrit que dans le détail. L'enjeu est « À déterminer » :

- si aucun groupe ne reconnaît le taxon ;
- si aucun de ses statuts ne propose de niveau ;
- si une case de liste rouge contient plusieurs catégories et que l'une d'elles est absente du barème, ou que la plus élevée dépasse le niveau donné par les autres statuts.

Dans une case de liste rouge régionale, la catégorie est lue après le dernier « : » (« hivernants : NA », « Cher : LC »).

La colonne « Détail de l'enjeu », juste après « Enjeux », donne le niveau proposé par chaque statut examiné. Avec l'exemple fictif ci-dessus, une plante protégée et classée VU sur la liste rouge nationale aurait :

```
Liste rouge nationale (VU) : Haut | Protection Nationale : de « Moyen » à « Haut »
```

- Chaque statut est suivi, entre parenthèses, du contenu de sa case (catégorie de liste rouge, ou annexes et articles du barème trouvés dans la colonne). Une règle `colonnes_renseignees` cite les colonnes remplies.
- Les statuts sont séparés par « | », car « ; » sépare déjà les saisons ou les départements dans une case de liste rouge régionale. Ils vont du plus haut niveau au plus bas : le minimum pour une fourchette, la plus haute catégorie pour une case de liste rouge à plusieurs catégories (« Bas ou Moyen selon la catégorie »). À niveau égal, ils suivent l'ordre des règles du barème.
- Une catégorie absente du barème vient en dernier (« Liste rouge nationale (DD) : pas de niveau, DD absent du barème »).
- Sans statut examiné, le détail donne la raison de « À déterminer » : « Aucun groupe du barème ne reconnaît ce taxon » ou « Aucun statut pris en compte par le barème ».

Une espèce sans aucun statut dans la région ou le territoire n'a pas d'enjeu : ses deux cases restent vides. Un taxon de rang supérieur à l'espèce (genre, famille…) sans enjeu reçoit « À déterminer », avec dans le détail un renvoi à la feuille « Taxons supra-spécifiques ».

Ce fichier s'écrit avec un éditeur de texte (VS Code, Bloc-notes) et s'enregistre en UTF-8.

## Préparer l'environnement Python (une seule fois)

Le dossier `.venv` contient seulement les bibliothèques du programme, aux versions listées dans `requirements.txt`. Pour le créer, dans un terminal ouvert dans le dossier du programme :

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Sous Linux ou macOS, avec Python 3.12 :

```
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Sous Ubuntu ou Debian, installer d'abord le paquet `python3-venv`. `requirements.txt` choisit lui-même la version de PyQt5-Qt5 : 5.15.2, ou 5.15.19 pour les Mac à puce Apple, où la 5.15.2 n'existe pas. Sous Linux, Qt a aussi besoin de quelques bibliothèques du système, en général déjà présentes sur un poste avec bureau ; celles installées pour les tests sur GitHub sont listées dans `.github/workflows/tests.yml`.

## Fabriquer l'exécutable

L'exécutable ne se fabrique que sous Windows : PyInstaller fabrique pour le système sur lequel il tourne, et la recette, l'icône et `outils/preparer_diffusion.py` sont écrits pour Windows. Sous Linux et macOS, le programme se lance avec Python (voir « Lancer le programme avec Python »).

Double-clic sur `construire_exe.bat`. L'exécutable est créé dans `dist\Statuthèque.exe` (environ 43 Mo).
L'icône `ressources\statutheque.ico` est intégrée à l'exécutable : il n'est pas nécessaire de la joindre au ZIP. Elle y est rangée deux fois : comme icône du fichier (Explorateur), et comme fichier joint, que `main.py` donne aux fenêtres et à la barre des tâches. Sans ce fichier joint, Qt ne trouve pas l'icône de l'exécutable et donne aux fenêtres l'icône générique de Windows. Elle est faite à partir de deux dessins : `ressources\statutheque.svg` (de 40 à 256 pixels) et `ressources\statutheque_petite.svg` (dessin simplifié, de 16 à 32 pixels). Pour la changer, modifier ces dessins, refaire l'icône avec `.venv\Scripts\python.exe -B outils\creer_icone.py`, puis refabriquer l'exécutable. Windows garde en mémoire les icônes déjà affichées : à l'emplacement de l'ancien exécutable, l'Explorateur peut montrer l'ancienne icône quelque temps.

Pour diffuser le programme, donner `dist\Statuthèque.zip`, créé en même temps. Il contient l'exécutable, son mode d'emploi (`LISEZ-MOI.txt`, copié tel quel depuis le dossier du programme), la licence du programme (`LICENSE.txt`) et celles de Python et des bibliothèques embarquées (`LICENCES_BIBLIOTHEQUES.txt`), qui doivent accompagner l'exécutable. Il ne contient jamais de barème des enjeux. Ce zip est préparé par `outils/preparer_diffusion.py`, qui s'arrête si la licence d'une bibliothèque manque, ou si l'exécutable contient un élément qu'il ne connaît pas. Un nouveau dossier du programme embarqué dans l'exécutable est donc à ajouter à `SANS_LICENCE_A_JOINDRE`, dans ce fichier.

Toujours passer par ce script : il n'utilise que les bibliothèques du dossier `.venv`. Fabriqué avec le Python principal de l'ordinateur, l'exécutable embarquait des bibliothèques inutiles (scipy, matplotlib…) et pesait 104 Mo.

La recette de fabrication est dans `Statutheque.spec`. Elle retire aussi des fichiers de Qt inutiles au programme : rendu 3D, affichage dans un navigateur web, lecture d'images (sauf `qico.dll`, qui lit l'icône des fenêtres), traductions ; et, pour Python, les fuseaux horaires et la base de données sqlite3. Si une fenêtre ne s'affiche plus, ou si un fichier `.dll` est signalé manquant, retirer son nom de la liste `FICHIERS_QT_INUTILES` de ce fichier, puis refabriquer l'exécutable.

## Organisation du code (Modèle-Vue-Contrôleur)

Le code est réparti en trois parties, pour pouvoir modifier l'une sans toucher aux autres :

- le **modèle** (dossier `modele`) : les données et les traitements (lecture de TAXREF, tri des statuts, enjeux, fichiers), sans aucune fenêtre ;
- la **vue** (dossier `vue`) : les fenêtres ;
- le **contrôleur** (dossier `controleur`) : le déroulement du programme. Il pose les questions (vue), lance les traitements (modèle) et affiche le résultat (vue).

Le test `tests/test_architecture.py` vérifie ces règles. Par exemple, le modèle ne charge jamais PyQt5.

```
main.py                          Lancement du programme (point d'entrée)
modele/
    annulation.py                Demande d'annulation et pauses interruptibles
    avancement.py                Avancement et temps restant estimé
    bareme.py                    Lecture et contrôle du barème des enjeux (bareme_enjeux.json)
    correspondance_noms.py       Rattachement des noms scientifiques ou vernaculaires à TAXREF
    enjeux.py                    Calcul de l'enjeu de chaque taxon d'après le barème
    erreurs.py                   Erreurs propres au programme
    fichiers.py                  Lecture du fichier d'entrée, enregistrement du fichier Excel
    identifiants.py              Rattachement des identifiants du fichier à leur CD_REF
    listes_recentes.py           Liste rouge régionale ou ZNIEFF la plus récente, saisons des listes
    plans_nationaux.py           Plans nationaux d'action limités à une région ou un territoire
    regions.py                   Régions proposées et leurs correspondances géographiques
    tableau_statuts.py           Tri des statuts selon la région, une ligne par taxon
    taxons_supra_specifiques.py  Signalement des taxons de rang supérieur à l'espèce
    taxref.py                    Lecture des statuts et des fiches de taxons dans l'API TAXREF
    territoires_outre_mer.py     Territoires d'outre-mer : lieux TAXREF, présence, types affichés
    textes.py                    Mise en forme des nombres dans les messages
    types_statuts.py             Types de statuts recherchés
    version.py                   Numéro de version du programme
vue/
    fenetres.py                  « Traitement en cours », choix de la colonne, options
    messages.py                  Messages d'erreur, de fin et d'annulation
    preferences.py               Dernière région choisie, gardée d'une fois à l'autre
    questions.py                 Questions du début : fichiers, colonne, options
controleur/
    deroulement.py               Questions du début, traitement, fenêtre de fin
    traitement.py                Traitement en arrière-plan : enchaîne les étapes du modèle
outils/
    creer_icone.py               Icône de l'exécutable, faite à partir des deux dessins
    preparer_diffusion.py        Zip à diffuser : l'exécutable, le mode d'emploi et les licences
ressources/
    statutheque.ico              Icône intégrée à l'exécutable (faite par creer_icone.py)
    statutheque.svg              Dessin de l'icône, de 40 à 256 pixels
    statutheque_petite.svg       Dessin simplifié de l'icône, de 16 à 32 pixels
tests/                           Tests hors ligne (un faux TAXREF et un barème fictif)
.github/workflows/tests.yml      Tests automatiques sur GitHub (Windows, Linux, macOS)
ruff.toml                        Réglages de ruff (vérification et mise en forme du code)
Statutheque.spec                 Recette de fabrication de l'exécutable
construire_exe.bat               Fabrication de l'exécutable
requirements.txt                 Bibliothèques et leurs versions
LISEZ-MOI.txt                    Mode d'emploi en texte simple, joint au zip à diffuser
```

Chaque fichier commence par un texte qui décrit son rôle, et chaque fonction par une explication (docstring).

## Où modifier quoi

- Numéro de version du programme : `VERSION`, dans `modele/version.py` (terminal, feuille « Informations » et propriétés de l'exécutable).
- Mode d'emploi : `README.md` (page du dépôt) et `LISEZ-MOI.txt` (joint au zip, lisible dans le Bloc-notes) ; à garder cohérents.
- Icône de l'exécutable : les dessins `ressources/statutheque.svg` et `ressources/statutheque_petite.svg`, puis `outils/creer_icone.py` (voir « Fabriquer l'exécutable »).
- Régions de métropole proposées, avec leurs régions actuelles et leurs départements : `modele/regions.py`.
- Territoires d'outre-mer proposés, avec leurs lieux TAXREF, leur champ de présence et leur liste fixe de types de statut : `TERRITOIRES_OUTRE_MER`, dans `modele/territoires_outre_mer.py`.
- Types de statuts recherchés : `TYPES_STATUTS`, dans `modele/types_statuts.py` (métropole), et `TYPES_TELECHARGES_OUTRE_MER`, dans `modele/territoires_outre_mer.py` (outre-mer).
- Ordre des colonnes en métropole : l'ordre de `TYPES_STATUTS` (déplacer les lignes de la liste suffit) ; les colonnes de saison de la liste rouge nationale sont rangées après la liste rouge régionale, dans `construire_tableau_statuts` (`modele/tableau_statuts.py`). Outre-mer : l'ordre de la liste de chaque territoire.
- Lieux TAXREF repérés par leur identifiant : France entière (`LIEU_ETAT`, dans `modele/territoires_outre_mer.py`), métropole, Europe et Monde (`LIEU_METROPOLE` et `LIEUX_EUROPE_MONDE`, dans `modele/regions.py`).
- Textes propres à l'outre-mer écartés en métropole, avec le nom affiché dans le terminal : `CODES_HORS_METROPOLE`, dans `modele/regions.py`.
- Plans nationaux d'action limités à une région ou à un territoire : `PLANS_LOCAUX`, dans `modele/plans_nationaux.py`. Un nouveau plan publié par TAXREF s'affiche partout tant qu'il n'y est pas ajouté.
- Conventions marines et régions qui bordent chaque mer : `MER_PAR_TYPE` et `REGIONS_PAR_MER`, dans `modele/regions.py`.
- Listes rouges régionales et ZNIEFF : types concernés (`TYPES_LISTE_PLUS_RECENTE`), niveaux dans l'ordre de préférence (`NIVEAUX`) et mots des saisons (`MOTIFS_SAISONS`), dans `modele/listes_recentes.py` ; saisons toujours écrites dans les cases (`SAISONS_TOUJOURS_ECRITES`), dans `modele/tableau_statuts.py`.
- Niveaux, groupes et catégories des enjeux : `bareme_enjeux.json` (voir « Enjeux (facultatif) »). Calcul lui-même et textes du détail : `determiner_enjeu_et_detail` et la classe `Enjeu`, dans `modele/enjeux.py`. Contrôle du fichier : `modele/bareme.py`.
- Mots qui séparent les catégories de la liste rouge nationale (« Hivernant », « Nicheur », « Visiteur ») : `mots_cles`, dans `controleur/traitement.py`.

## Tests

```
.venv\Scripts\python.exe -B -m unittest discover -s tests
```

Sous Linux ou macOS : `.venv/bin/python -B -m unittest discover -s tests`. Sur une machine sans écran, ajouter `QT_QPA_PLATFORM=offscreen` devant la commande, comme sur GitHub.

Sur GitHub, ces tests sont aussi lancés automatiquement sous Windows, Linux et macOS à chaque envoi sur la branche main, dans le dépôt public seulement. Ils ne le sont pas pour une release, ni pour un envoi qui ne change que des textes (fichiers `.md`, `LISEZ-MOI.txt`) ; le bouton « Run workflow » de l'onglet « Actions » les lance à la main. Les réglages sont dans `.github/workflows/tests.yml`, et les résultats dans l'onglet « Actions » du dépôt.

## Vérifier le code

L'outil ruff vérifie que le code suit les règles de Python : PEP 8 pour la mise en forme, PEP 257 pour les docstrings. Ses réglages sont dans `ruff.toml`. Dans un terminal ouvert dans le dossier du programme :

```
.venv\Scripts\ruff.exe format .
.venv\Scripts\ruff.exe check .
```

La première commande remet le code en forme ; la seconde signale ce qui reste à corriger (« All checks passed! » si tout va bien).

Sous Linux ou macOS : `.venv/bin/ruff check .` seulement. `ruff.toml` impose les fins de ligne de Windows (`line-ending = "cr-lf"`) : `ruff format` y réécrirait tous les fichiers Python. C'est aussi pourquoi ruff n'est pas lancé par les tests sur GitHub.

## Bibliothèques utilisées

Principales bibliothèques utilisées : PyQt5 (GPL v3), Qt (LGPL v3), pandas et numpy (BSD), openpyxl (MIT), requests (Apache 2.0).
