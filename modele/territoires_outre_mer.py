# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Territoires d'outre-mer proposés dans les options et leurs correspondances TAXREF (modèle).

Chaque territoire est décrit par :
- les lieux TAXREF (identifiants locationId) dont les statuts s'appliquent à lui, en plus
  de ceux de la France entière (LIEU_ETAT) ;
- le champ de la fiche TAXREF qui donne la présence d'un taxon dans le territoire, pour
  départager les noms vernaculaires (correspondance_noms) ;
- la liste fixe des types de statut affichés en colonnes.

Les territoires sont repérés par leurs identifiants et non par leurs noms : dans TAXREF,
« Guadeloupe » désigne à la fois un territoire, une région et un département. Chaque
identifiant a été vérifié dans l'API TAXREF (/locations/<identifiant>).

Listes de types relevées le 12/12/2026 : pour chaque lieu du territoire et chaque type de
statut, la recherche /status/search/lines?locationId=<lieu>&statusTypeId=<type> renvoie
les statuts applicables à ce lieu, lieux parents compris. Seuls les types qui ont au moins
une ligne y figurent. Les lieux d'un territoire sont gardés même sans statut aujourd'hui
(îles Loyauté, collectivité de Saint-Barthélemy…), pour qu'un statut publié plus tard ne
soit pas écarté. Si TAXREF publie un nouveau type pour un territoire, sa liste est à
compléter.
"""

from dataclasses import dataclass

from modele.types_statuts import (
    DETERMINANT_ZNIEFF,
    DIRECTIVE_HABITAT,
    DIRECTIVE_OISEAUX,
    LISTE_ROUGE_NATIONALE,
    LISTE_ROUGE_REGIONALE,
    LUTTE_CONTRE_ESPECES,
    PLAN_NATIONAL_ACTION,
    PROTECTION_COM,
    PROTECTION_DEPARTEMENTALE,
    PROTECTION_NATIONALE,
    PROTECTION_REGIONALE,
    TypeStatut,
)

# Statuts de la France entière (« État : France »), gardés pour tous les territoires,
# comme pour la métropole.
LIEU_ETAT = "ETATFRA"

# Types téléchargés pour tout territoire d'outre-mer : ceux qui ne sont pas dans la liste
# fixe du territoire sont signalés (filet de sécurité, tableau_statuts.types_hors_liste).
# Ce sont les types que la liste fixe a examinés le 12/12/2026. Les types ajoutés ensuite
# pour la métropole (conventions internationales…) n'y figurent pas : il faudrait d'abord
# relever, territoire par territoire, ceux qui s'y appliquent ; sinon un type rattaché à
# la France entière (Convention de Bonn…) serait signalé à chaque traitement.
TYPES_TELECHARGES_OUTRE_MER = (
    DIRECTIVE_HABITAT,
    DIRECTIVE_OISEAUX,
    PROTECTION_NATIONALE,
    PROTECTION_REGIONALE,
    PROTECTION_DEPARTEMENTALE,
    LISTE_ROUGE_NATIONALE,
    LISTE_ROUGE_REGIONALE,
    DETERMINANT_ZNIEFF,
    PLAN_NATIONAL_ACTION,
    LUTTE_CONTRE_ESPECES,
    PROTECTION_COM,
)


@dataclass(frozen=True)
class TerritoireOutreMer:
    """Un territoire d'outre-mer et ses correspondances dans TAXREF.

    Attributs :
        lieux : les identifiants TAXREF (locationId) des lieux du territoire dont les
            statuts sont gardés, en plus de LIEU_ETAT.
        code_presence : le champ de la fiche TAXREF (/taxa) qui donne le statut de
            présence d'un taxon dans le territoire (« gua » pour la Guadeloupe…).
        nom_presence : le territoire dans les messages (« en Guadeloupe »).
        types_statuts : la liste fixe des types de statut affichés, dans l'ordre des
            colonnes.
    """

    lieux: tuple[str, ...]
    code_presence: str
    nom_presence: str
    types_statuts: tuple[TypeStatut, ...]


TERRITOIRES_OUTRE_MER = {
    "Guadeloupe": TerritoireOutreMer(
        lieux=("TER971", "INSEER01", "INSEED971"),  # Territoire, Région, Département
        code_presence="gua",
        nom_presence="en Guadeloupe",
        types_statuts=(
            PROTECTION_NATIONALE,
            PROTECTION_REGIONALE,
            LISTE_ROUGE_NATIONALE,
            DETERMINANT_ZNIEFF,
            PLAN_NATIONAL_ACTION,
        ),
    ),
    "Martinique": TerritoireOutreMer(
        lieux=("TER972", "INSEER02", "INSEED972"),  # Territoire, Région, Département
        code_presence="mar",
        nom_presence="en Martinique",
        types_statuts=(
            PROTECTION_NATIONALE,
            PROTECTION_REGIONALE,
            PROTECTION_DEPARTEMENTALE,
            LISTE_ROUGE_NATIONALE,
            DETERMINANT_ZNIEFF,
            PLAN_NATIONAL_ACTION,
        ),
    ),
    "Guyane": TerritoireOutreMer(
        lieux=("TER973", "INSEER03", "INSEED973"),  # Territoire, Région, Département
        code_presence="gf",
        nom_presence="en Guyane",
        types_statuts=(
            PROTECTION_NATIONALE,
            PROTECTION_REGIONALE,
            PROTECTION_DEPARTEMENTALE,
            LISTE_ROUGE_NATIONALE,
            DETERMINANT_ZNIEFF,
            PLAN_NATIONAL_ACTION,
        ),
    ),
    "La Réunion": TerritoireOutreMer(
        lieux=("TER974", "INSEER04", "INSEED974"),  # Territoire, Région, Département
        code_presence="reu",
        nom_presence="à La Réunion",
        types_statuts=(
            PROTECTION_NATIONALE,
            PROTECTION_DEPARTEMENTALE,
            LISTE_ROUGE_NATIONALE,
            DETERMINANT_ZNIEFF,
            PLAN_NATIONAL_ACTION,
            LUTTE_CONTRE_ESPECES,
        ),
    ),
    "Mayotte": TerritoireOutreMer(
        # Territoire, Région, Département (rangé par TAXREF sous INSEET976).
        lieux=("TER976", "INSEER06", "INSEET976"),
        code_presence="may",
        nom_presence="à Mayotte",
        types_statuts=(
            PROTECTION_NATIONALE,
            PROTECTION_DEPARTEMENTALE,
            LISTE_ROUGE_NATIONALE,
            DETERMINANT_ZNIEFF,
            PLAN_NATIONAL_ACTION,
        ),
    ),
    "Saint-Pierre-et-Miquelon": TerritoireOutreMer(
        lieux=("TER975", "INSEET975"),  # Territoire, Collectivité d'outre-mer
        code_presence="spm",
        nom_presence="à Saint-Pierre-et-Miquelon",
        types_statuts=(
            PROTECTION_NATIONALE,
            PROTECTION_COM,
            DETERMINANT_ZNIEFF,
            PLAN_NATIONAL_ACTION,
        ),
    ),
    "Saint-Barthélemy": TerritoireOutreMer(
        lieux=("TER977", "INSEET977"),  # Territoire, Collectivité d'outre-mer
        code_presence="sb",
        nom_presence="à Saint-Barthélemy",
        types_statuts=(PROTECTION_NATIONALE, PLAN_NATIONAL_ACTION),
    ),
    "Saint-Martin": TerritoireOutreMer(
        lieux=("TER978", "INSEET978"),  # Territoire, Collectivité d'outre-mer
        code_presence="sm",
        nom_presence="à Saint-Martin",
        types_statuts=(
            PROTECTION_NATIONALE,
            LISTE_ROUGE_NATIONALE,
            DETERMINANT_ZNIEFF,
            PLAN_NATIONAL_ACTION,
        ),
    ),
    "Wallis-et-Futuna": TerritoireOutreMer(
        lieux=("TER986", "INSEET986"),  # Territoire, Collectivité d'outre-mer
        code_presence="wf",
        nom_presence="à Wallis-et-Futuna",
        types_statuts=(PROTECTION_NATIONALE, LISTE_ROUGE_NATIONALE, PLAN_NATIONAL_ACTION),
    ),
    "Polynésie française": TerritoireOutreMer(
        lieux=("TER987", "INSEET987"),  # Territoire, Collectivité d'outre-mer
        code_presence="pf",
        nom_presence="en Polynésie française",
        types_statuts=(
            PROTECTION_NATIONALE,
            PROTECTION_COM,
            LISTE_ROUGE_NATIONALE,
            PLAN_NATIONAL_ACTION,
        ),
    ),
    "Nouvelle-Calédonie": TerritoireOutreMer(
        # Territoire, Collectivité d'outre-mer, puis les trois provinces (« Subdivision
        # administrative ») : Province Nord, Province Sud, Îles Loyauté.
        lieux=("TER988", "INSEET988", "INSEED9881", "INSEED9882", "INSEED9883"),
        code_presence="nc",
        nom_presence="en Nouvelle-Calédonie",
        types_statuts=(
            PROTECTION_NATIONALE,
            PROTECTION_COM,
            LISTE_ROUGE_NATIONALE,
            PLAN_NATIONAL_ACTION,
        ),
    ),
    "Clipperton": TerritoireOutreMer(
        lieux=("TER989", "INSEET989"),  # Territoire, Collectivité d'outre-mer
        code_presence="cli",
        nom_presence="à Clipperton",
        types_statuts=(PROTECTION_NATIONALE, PROTECTION_COM, PLAN_NATIONAL_ACTION),
    ),
    # Terres australes et antarctiques françaises : un choix par partie, chacune ayant sa
    # liste rouge et son champ de présence ; la collectivité (INSEET984) leur est commune.
    "TAAF – îles Éparses": TerritoireOutreMer(
        lieux=("TER984B", "INSEET984"),
        code_presence="epa",
        nom_presence="dans les îles Éparses",
        types_statuts=(PROTECTION_NATIONALE, LISTE_ROUGE_NATIONALE, PLAN_NATIONAL_ACTION),
    ),
    "TAAF – îles subantarctiques": TerritoireOutreMer(
        lieux=("TER984A", "INSEET984"),
        code_presence="sa",
        nom_presence="dans les îles subantarctiques",
        types_statuts=(PROTECTION_NATIONALE, LISTE_ROUGE_NATIONALE, PLAN_NATIONAL_ACTION),
    ),
    "TAAF – Terre-Adélie": TerritoireOutreMer(
        lieux=("TER984C", "INSEET984"),
        code_presence="ta",
        nom_presence="en Terre-Adélie",
        types_statuts=(PROTECTION_NATIONALE, LISTE_ROUGE_NATIONALE, PLAN_NATIONAL_ACTION),
    ),
}
