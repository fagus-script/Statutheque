# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Régions proposées dans les options et leurs correspondances géographiques (modèle).

Les régions proposées sont les anciennes régions, d'avant leur regroupement de 2016 :
ce sont les clés des deux dictionnaires. Pour chacune, NOUVELLES_REGIONS donne la ou les
régions actuelles et DEPARTEMENT ses départements. Ces noms sont comparés à ceux des
territoires dans TAXREF (locationName) pour garder les statuts de la région choisie
(tableau_statuts.filtrer_par_region) : ils doivent donc être écrits exactement comme
dans TAXREF (« Ile-de-France », sans accent, par exemple). Aujourd'hui, seules les
anciennes régions de métropole y figurent. La métropole elle-même est repérée par son
identifiant (LIEU_METROPOLE), comme la France entière (territoires_outre_mer.LIEU_ETAT).
REGIONS_PAR_MER donne les régions qui bordent chaque mer, pour ne garder les conventions
marines (MER_PAR_TYPE) que dans ces régions.
"""

# Lieu TAXREF de la métropole, Corse comprise (niveau « Territoire »). Il est repéré par
# son identifiant et non par son nom : en décembre 2026, les lignes de statut le nomment
# « France métropolitaine », mais sa fiche (/locations/TERFXFR) dit déjà « Hexagone et
# Corse ». Un changement de nom ne doit pas faire disparaître ses statuts.
LIEU_METROPOLE = "TERFXFR"

# Lieux TAXREF des listes rouges européenne (« Europe ») et mondiale (« Monde »), gardés
# pour la métropole. Ces lieux ne font pas partie de la France : leurs lignes n'ont pas de
# niveau administratif (relevé le 12/12/2026).
LIEUX_EUROPE_MONDE = ("EUROPE", "WORLD")

# Textes que TAXREF rattache à la France entière mais qui ne s'appliquent qu'outre-mer :
# leurs lignes sont écartées pour la métropole. Clés : codes des statuts (statusCode),
# relevés le 12/12/2026 dans les types « Réglementation » et « Réglementation sans objet ».
# Un nouveau texte propre à l'outre-mer, rattaché à la France entière, est à ajouter ici.
CODES_HORS_METROPOLE = {
    "ISPAW1": "Protocole SPAW (région Caraïbe), annexe 1",
    "ISPAW2": "Protocole SPAW (région Caraïbe), annexe 2",
    "ISPAW3": "Protocole SPAW (région Caraïbe), annexe 3",
    "IAO3": "Convention de Nairobi (océan Indien occidental), annexe 3",
    "PV97": (
        "Liste des espèces végétales sauvages pouvant faire l'objet d'une réglementation "
        "préfectorale dans les départements d'outre-mer"
    ),
}

# Conventions marines : chacune ne s'applique qu'à sa mer, eaux intérieures comprises
# jusqu'à la limite des eaux douces (estuaires), et pour Barcelone aux zones côtières
# désignées (convention OSPAR, article 1 ; protocole ASP/DB de Barcelone, article 2).
# TAXREF rattache pourtant leurs lignes à toute la métropole (lieu LIEU_METROPOLE, relevé
# le 12/12/2026) : elles ne sont gardées que pour les régions qui bordent leur mer.
# Clés de MER_PAR_TYPE : codes des types de statut (statusTypeId).
MER_PAR_TYPE = {"BARC": "Méditerranée", "OSPAR": "Atlantique du Nord-Est"}

# Anciennes régions qui bordent chaque mer (Manche et mer du Nord comprises dans
# l'Atlantique du Nord-Est). Une région absente de ces listes ne borde aucune mer.
REGIONS_PAR_MER = {
    "Méditerranée": ("Languedoc-Roussillon", "Provence-Alpes-Côte d'Azur", "Corse"),
    "Atlantique du Nord-Est": (
        "Nord-Pas-de-Calais",
        "Picardie",
        "Haute-Normandie",
        "Basse-Normandie",
        "Bretagne",
        "Pays de la Loire",
        "Poitou-Charentes",
        "Aquitaine",
    ),
}

NOUVELLES_REGIONS = {
    "Auvergne": ["Auvergne-Rhône-Alpes"],
    "Rhône-Alpes": ["Auvergne-Rhône-Alpes"],
    "Bourgogne": ["Bourgogne-Franche-Comté"],
    "Franche-Comté": ["Bourgogne-Franche-Comté"],
    "Bretagne": ["Bretagne"],
    "Centre-Val de Loire": ["Centre"],
    "Corse": ["Corse"],
    "Champagne-Ardenne": ["Grand Est"],
    "Alsace": ["Grand Est"],
    "Lorraine": ["Grand Est"],
    "Picardie": ["Hauts-de-France"],
    "Nord-Pas-de-Calais": ["Hauts-de-France"],
    # TAXREF écrit le nom de cette région sans accent (lieu INSEER11).
    "Île-de-France": ["Ile-de-France"],
    "Haute-Normandie": ["Normandie"],
    "Basse-Normandie": ["Normandie"],
    "Poitou-Charentes": ["Nouvelle-Aquitaine"],
    "Aquitaine": ["Nouvelle-Aquitaine"],
    "Limousin": ["Nouvelle-Aquitaine"],
    "Midi-Pyrénées": ["Occitanie"],
    "Languedoc-Roussillon": ["Occitanie"],
    "Pays de la Loire": ["Pays-de-la-Loire"],
    "Provence-Alpes-Côte d'Azur": ["Provence-Alpes-Côte-d'Azur"],
}

DEPARTEMENT = {
    "Auvergne": ["Allier", "Cantal", "Haute-Loire", "Puy-de-Dôme"],
    "Rhône-Alpes": [
        "Ain",
        "Ardèche",
        "Drôme",
        "Isère",
        "Loire",
        "Rhône",
        "Savoie",
        "Haute-Savoie",
    ],
    "Bourgogne": ["Côte-d'Or", "Nièvre", "Saône-et-Loire", "Yonne"],
    "Franche-Comté": ["Doubs", "Jura", "Haute-Saône", "Territoire de Belfort"],
    "Bretagne": ["Côtes-d'Armor", "Finistère", "Ille-et-Vilaine", "Morbihan"],
    "Centre-Val de Loire": [
        "Cher",
        "Eure-et-Loir",
        "Indre",
        "Indre-et-Loire",
        "Loir-et-Cher",
        "Loiret",
    ],
    "Corse": ["Corse-du-Sud", "Haute-Corse"],
    "Champagne-Ardenne": ["Ardennes", "Aube", "Marne", "Haute-Marne"],
    "Alsace": ["Bas-Rhin", "Haut-Rhin"],
    "Lorraine": ["Meurthe-et-Moselle", "Meuse", "Moselle", "Vosges"],
    "Picardie": ["Aisne", "Oise", "Somme"],
    "Nord-Pas-de-Calais": ["Nord", "Pas-de-Calais"],
    "Île-de-France": [
        "Paris",
        "Seine-et-Marne",
        "Yvelines",
        "Essonne",
        "Hauts-de-Seine",
        "Seine-Saint-Denis",
        "Val-de-Marne",
        "Val-d'Oise",
    ],
    "Haute-Normandie": ["Eure", "Seine-Maritime"],
    "Basse-Normandie": ["Calvados", "Manche", "Orne"],
    "Poitou-Charentes": ["Charente", "Charente-Maritime", "Deux-Sèvres", "Vienne"],
    "Aquitaine": ["Dordogne", "Gironde", "Landes", "Lot-et-Garonne", "Pyrénées-Atlantiques"],
    "Limousin": ["Corrèze", "Creuse", "Haute-Vienne"],
    "Midi-Pyrénées": [
        "Ariège",
        "Aveyron",
        "Haute-Garonne",
        "Gers",
        "Lot",
        "Hautes-Pyrénées",
        "Tarn",
        "Tarn-et-Garonne",
    ],
    "Languedoc-Roussillon": ["Aude", "Gard", "Hérault", "Lozère", "Pyrénées-Orientales"],
    "Pays de la Loire": ["Loire-Atlantique", "Maine-et-Loire", "Mayenne", "Sarthe", "Vendée"],
    "Provence-Alpes-Côte d'Azur": [
        "Alpes-de-Haute-Provence",
        "Hautes-Alpes",
        "Alpes-Maritimes",
        "Bouches-du-Rhône",
        "Var",
        "Vaucluse",
    ],
}
