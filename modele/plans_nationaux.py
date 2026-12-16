# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Plans nationaux d'action limités à une région ou à un territoire d'outre-mer (modèle).

TAXREF rattache tous les plans à la France entière. Sans cette liste, un plan limité à une
zone s'afficherait partout où ses taxons sont présents : celui des tortues marines des
Antilles en métropole, celui des Corniches de la Riviera (125 plantes) en Bretagne.

Plans relevés le 14/12/2026, parmi les 49 du type « PNA » de TAXREF, d'après leur titre.
Pour la métropole, la zone a été vérifiée dans le document de chaque plan. Un plan qui vise
une espèce sans nommer de zone (apron du Rhône, desman des Pyrénées…) n'y figure pas : il
est affiché partout, comme un nouveau plan tant qu'il n'est pas ajouté ici.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PlanLocal:
    """Un plan national d'action limité à certaines régions ou certains territoires.

    Attributs :
        nom : le plan dans les messages du terminal.
        lieux : les régions (clés de regions.NOUVELLES_REGIONS) et les territoires
            d'outre-mer (clés de territoires_outre_mer.TERRITOIRES_OUTRE_MER) concernés.
    """

    nom: str
    lieux: tuple[str, ...]


# Territoires français des Antilles visés par les plans en faveur des tortues marines.
# Saint-Barthélemy n'est pas concernée, d'après le plan 2020-2029 lui-même (partie 2.1).
ANTILLES_DU_PLAN_TORTUES = ("Guadeloupe", "Martinique", "Saint-Martin")

# Clés : identifiants TAXREF des documents (sourceId, /sources/<identifiant>).
PLANS_LOCAUX = {
    # Métropole
    220063: PlanLocal("sittelle corse", ("Corse",)),
    457169: PlanLocal("mouflon de Corse", ("Corse",)),
    457176: PlanLocal("buglosse crépue", ("Corse",)),
    457184: PlanLocal("statices endémiques de Corse", ("Corse",)),
    # Stations de l'Eure et de la Seine-Maritime.
    457178: PlanLocal("flore de la vallée de la Seine normande", ("Haute-Normandie",)),
    # Dix étangs, de Hourtin-Carcans à l'étang Blanc.
    457182: PlanLocal("bords d'étangs des Landes et de Gironde", ("Aquitaine",)),
    # Dix-neuf communes des Alpes-Maritimes, de Nice à Menton.
    457185: PlanLocal(
        "nivéole de Nice et Corniches de la Riviera", ("Provence-Alpes-Côte d'Azur",)
    ),
    # Outre-mer
    220068: PlanLocal("tortues marines des Antilles françaises (2006)", ANTILLES_DU_PLAN_TORTUES),
    397958: PlanLocal("tortues marines des Antilles françaises (2020)", ANTILLES_DU_PLAN_TORTUES),
    397937: PlanLocal("albatros d'Amsterdam", ("TAAF – îles subantarctiques",)),
    397956: PlanLocal("geckos verts de La Réunion", ("La Réunion",)),
    457154: PlanLocal("couleuvre de Mayotte", ("Mayotte",)),
    457159: PlanLocal("Harttiella et Anomaloglossus de Guyane", ("Guyane",)),
    457163: PlanLocal("busard de Maillard", ("La Réunion",)),
    457164: PlanLocal("pétrels endémiques de La Réunion", ("La Réunion",)),
    457186: PlanLocal(
        "espèces ligneuses de la bande adlittorale xérophile de La Réunion", ("La Réunion",)
    ),
    457755: PlanLocal("euphorbes littorales de La Réunion", ("La Réunion",)),
    457756: PlanLocal("espèces végétales au bord de l'extinction à La Réunion", ("La Réunion",)),
    457766: PlanLocal("Estrée de Saint-Pierre", ("Martinique",)),
    457768: PlanLocal("ripisylves de la Martinique", ("Martinique",)),
    457784: PlanLocal("Cerisier montagne et Ananas-bois", ("Martinique",)),
}
