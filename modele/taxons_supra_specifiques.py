# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Signalement des taxons de rang supérieur à l'espèce dans la colonne d'entrée (modèle).

Genres, familles, ordres… : TAXREF ne leur attribue que les statuts portés à leur propre
rang, pas ceux de leurs espèces. Un genre n'a en général aucun statut, même si certaines
de ses espèces sont protégées. Sans signalement, des cases de statut vides laisseraient
croire à une absence d'enjeu, avec ou sans calcul des enjeux. D'où la feuille « Taxons
supra-spécifiques » et, avec enjeux, « À déterminer » dans la colonne « Enjeux », avec
sa raison dans la colonne « Détail de l'enjeu ». Le
message de fin n'en parle pas : il est réservé aux points qui peuvent fausser les
statuts (noms non rattachés ou à vérifier, statuts non vérifiés).
"""

import pandas as pd

from modele.enjeux import COLONNE_DETAIL
from modele.taxref import (
    charger_fiches_taxons,
    identite_taxon,
    normaliser_identifiant_taxref,
    ordre_identifiant,
)

# Rangs TAXREF au-dessus de l'espèce, du plus élevé au plus bas, dans l'ordre de la liste
# officielle (https://taxref.mnhn.fr/api/taxonomicRanks, consultée le 11/12/2026). L'espèce
# et les rangs inférieurs (sous-espèce, variété, forme…) n'y sont pas ; l'agrégat, groupe
# d'espèces comme « Rubus fruticosus agg. », y est.
RANGS_SUPRA_SPECIFIQUES = (
    "Dumm",
    "SPRG",
    "KD",
    "SSRG",
    "IFRG",
    "PH",
    "SBPH",
    "IFPH",
    "DV",
    "SBDV",
    "SPCL",
    "CLAD",
    "CL",
    "SBCL",
    "IFCL",
    "PVCL",
    "LEG",
    "SPOR",
    "COH",
    "OR",
    "SBOR",
    "IFOR",
    "PVOR",
    "SCO",
    "SSCO",
    "SPFM",
    "FM",
    "SBFM",
    "SPTR",
    "TR",
    "SSTR",
    "GN",
    "SSGN",
    "SC",
    "SBSC",
    "SER",
    "SSER",
    "AGES",
)

NOM_FEUILLE = "Taxons supra-spécifiques"
COLONNES = [
    "CD_REF",
    "Nom scientifique",
    "Nom vernaculaire",
    "Rang",
    "Nombre de lignes",
    "Conséquence et vérification",
]
CONSEQUENCE = (
    "Rang supérieur à l'espèce : seuls les statuts que TAXREF attribue à ce taxon "
    "lui-même sont repris, pas ceux de ses espèces. Vérifier selon les espèces "
    "possibles."
)
ENJEU_A_DETERMINER = "À déterminer"
DETAIL_SUPRA_SPECIFIQUE = (
    "Rang supérieur à l'espèce : voir la feuille « Taxons supra-spécifiques »"
)


def reperer_taxons_supra_specifiques(identifiants: pd.Series) -> pd.DataFrame:
    """Prépare la feuille « Taxons supra-spécifiques » à partir des identifiants d'entrée.

    Une ligne par taxon de rang supérieur à l'espèce, avec son nombre de lignes dans le
    fichier, du rang le plus élevé au plus bas, puis par nom. Le rang, lu sur les fiches
    de TAXREF, est celui du taxon de référence, car celui d'un CD_NOM synonyme peut
    différer.

    Paramètres :
        identifiants : la colonne d'entrée (CD_REF ou CD_NOM) ; les cases vides sont
            ignorées.

    Renvoie :
        La feuille, avec les colonnes COLONNES ; vide s'il n'y a aucun taxon de ce genre.

    Lève :
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée pendant la lecture des fiches.
    """
    identifiants = identifiants.dropna().map(normaliser_identifiant_taxref)
    if identifiants.empty:
        return pd.DataFrame(columns=COLONNES)

    fiches = charger_fiches_taxons(identifiants)
    cd_ref_de = {
        identifiant: identite_taxon(identifiant, fiche)["cd_ref"]
        for identifiant, fiche in fiches.items()
    }
    # Fiche du taxon de référence d'un synonyme, si elle n'a pas déjà été lue.
    manquants = sorted(set(cd_ref_de.values()) - fiches.keys(), key=ordre_identifiant)
    if manquants:
        fiches.update(charger_fiches_taxons(pd.Series(manquants)))

    lignes = []
    for cd_ref, nombre in identifiants.map(cd_ref_de).value_counts().items():
        fiche = fiches[cd_ref]
        if fiche.get("rankId") not in RANGS_SUPRA_SPECIFIQUES:
            continue
        identite = identite_taxon(cd_ref, fiche)
        lignes.append(
            {
                "CD_REF": cd_ref,
                "Nom scientifique": identite["nom"],
                "Nom vernaculaire": identite["nom_vernaculaire"],
                "Rang": fiche.get("rankName"),
                "Nombre de lignes": int(nombre),
                "Conséquence et vérification": CONSEQUENCE,
                "ordre": RANGS_SUPRA_SPECIFIQUES.index(fiche["rankId"]),
            }
        )
    # Du rang le plus élevé au plus bas (classe, ordre, famille… genre), puis par nom.
    lignes.sort(key=lambda ligne: (ligne["ordre"], (ligne["Nom scientifique"] or "").casefold()))
    return pd.DataFrame(lignes, columns=COLONNES)


def marquer_enjeux_a_determiner(
    donnees_reunies: pd.DataFrame, feuille: pd.DataFrame
) -> pd.DataFrame:
    """Écrit « À déterminer » dans la colonne « Enjeux » vide des taxons supra-spécifiques.

    La raison est écrite dans la colonne « Détail de l'enjeu », si elle existe. Un enjeu
    déjà calculé (d'après un statut propre au taxon) est gardé, avec son détail. Sans
    colonne « Enjeux » (enjeux non calculés) ou sans taxon supra-spécifique, rien ne
    change.

    Paramètres :
        donnees_reunies : les lignes d'origine avec leurs statuts et leurs enjeux ; ce
            tableau n'est pas modifié.
        feuille : la feuille « Taxons supra-spécifiques » (reperer_taxons_supra_specifiques).

    Renvoie :
        Une copie du tableau, avec « À déterminer » dans les cases concernées ; le tableau
        reçu lui-même si rien n'est à marquer.
    """
    if feuille.empty or "Enjeux" not in donnees_reunies.columns:
        return donnees_reunies
    cd_refs = donnees_reunies["taxon_referenceId"].map(
        lambda valeur: None if pd.isna(valeur) else normaliser_identifiant_taxref(valeur)
    )
    vide = donnees_reunies["Enjeux"].isna() | (donnees_reunies["Enjeux"] == "")
    a_marquer = cd_refs.isin(feuille["CD_REF"].tolist()) & vide
    if not a_marquer.any():
        return donnees_reunies
    donnees_reunies = donnees_reunies.copy()
    # Type « objet » : la colonne peut ne contenir que des valeurs manquantes.
    donnees_reunies["Enjeux"] = donnees_reunies["Enjeux"].astype(object)
    donnees_reunies.loc[a_marquer, "Enjeux"] = ENJEU_A_DETERMINER
    if COLONNE_DETAIL in donnees_reunies.columns:
        donnees_reunies[COLONNE_DETAIL] = donnees_reunies[COLONNE_DETAIL].astype(object)
        donnees_reunies.loc[a_marquer, COLONNE_DETAIL] = DETAIL_SUPRA_SPECIFIQUE
    return donnees_reunies
