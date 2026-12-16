# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Rattachement des identifiants du fichier d'entrée à leur CD_REF (modèle).

Avant la lecture des statuts, chaque identifiant (CD_NOM ou CD_REF) est cherché dans
TAXREF :
- le CD_NOM d'un synonyme est remplacé par le CD_REF de son taxon de référence, car
  TAXREF donne les statuts sous ce CD_REF (2960, Tetrao tetrix : 2962, Lyrurus tetrix) ;
- un identifiant absent de TAXREF n'arrête pas le traitement : ses lignes restent sans
  statut et il est signalé.
Les identifiants d'origine restent intacts. Les deux cas sont détaillés dans la feuille
« Contrôle des identifiants » du fichier de résultats.
"""

import logging

import pandas as pd

from modele.taxref import (
    charger_fiches_taxons,
    identite_taxon,
    normaliser_identifiant_taxref,
    ordre_identifiant,
)
from modele.textes import quantite

journal = logging.getLogger(__name__)

NOMBRE_MAX_CITES = 10  # identifiants cités dans un message ; la feuille les donne tous

SYNONYME = "Synonyme, remplacé par son CD_REF"
ABSENT = "Absent de TAXREF"
CONSEQUENCES = {
    SYNONYME: "Les statuts affichés sont ceux du taxon de référence (CD_REF).",
    ABSENT: (
        "Aucun statut n'a pu être cherché : cela ne veut pas dire que le taxon n'en a pas. "
        "Numéro mal saisi, ou retiré de TAXREF lors d'une mise à jour. À vérifier avec le "
        "nom du taxon."
    ),
}
COLONNES = [
    "Identifiant du fichier",
    "CD_REF",
    "Nombre de lignes",
    "Résultat",
    "Conséquence et vérification",
]


def lire_cd_ref(identifiants: pd.Series) -> dict[str, str | None]:
    """Lit dans TAXREF le CD_REF de chaque identifiant.

    Un identifiant sans fiche est demandé une seconde fois avant d'être déclaré absent :
    une seule réponse incomplète de TAXREF ne doit pas suffire.

    Paramètres :
        identifiants : les identifiants normalisés, sans case vide.

    Renvoie :
        Pour chaque identifiant différent, son CD_REF ; None s'il est absent de TAXREF.

    Lève :
        ValueError, ErreurTaxref, TraitementAnnule : voir taxref.charger_fiches_taxons.
    """
    fiches = charger_fiches_taxons(identifiants, absents_permis=True)
    sans_fiche = identifiants[~identifiants.isin(fiches.keys())]
    if not sans_fiche.empty:
        fiches.update(charger_fiches_taxons(sans_fiche, absents_permis=True))
    return {
        identifiant: identite_taxon(identifiant, fiches[identifiant])["cd_ref"]
        if identifiant in fiches
        else None
        for identifiant in identifiants.drop_duplicates()
    }


def citer(identifiants: list[str]) -> str:
    """Écrit une liste d'identifiants pour un message, dix au plus (NOMBRE_MAX_CITES)."""
    texte = ", ".join(identifiants[:NOMBRE_MAX_CITES])
    reste = len(identifiants) - NOMBRE_MAX_CITES
    return texte + (f" et {quantite(reste, 'autre')}" if reste > 0 else "")


def rattacher_identifiants(
    tableau: pd.DataFrame, colonne: str
) -> tuple[pd.DataFrame, str, pd.DataFrame | None, str | None]:
    """Rattache chaque identifiant de la colonne à son CD_REF.

    Paramètres :
        tableau : les données d'entrée ; elles ne sont pas modifiées.
        colonne : le nom de la colonne des identifiants (CD_NOM ou CD_REF).

    Renvoie :
        Si tous les identifiants sont des CD_REF : les données et la colonne reçues, puis
        None et None. Sinon : une copie des données avec une colonne technique de CD_REF
        (vide pour un identifiant absent de TAXREF), le nom de cette colonne, la feuille
        « Contrôle des identifiants » et, s'il y a des identifiants absents, le message à
        afficher à la fin (sinon None).

    Lève :
        ValueError : colonne vide, identifiant invalide, aucun identifiant présent dans
            TAXREF, ou réponse TAXREF mal formée.
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée.
    """
    identifiants = tableau[colonne].dropna().map(normaliser_identifiant_taxref)
    if identifiants.empty:
        raise ValueError("La colonne sélectionnée ne contient aucun identifiant TAXREF.")

    cd_refs = lire_cd_ref(identifiants)
    absents = sorted((i for i, ref in cd_refs.items() if ref is None), key=ordre_identifiant)
    synonymes = sorted(
        (i for i, ref in cd_refs.items() if ref not in (None, i)), key=ordre_identifiant
    )
    if len(absents) == len(cd_refs):
        raise ValueError(
            f"Aucun identifiant de la colonne « {colonne} » n'existe dans TAXREF "
            f"({citer(absents)}). Vérifiez que cette colonne contient bien des CD_REF ou des "
            "CD_NOM."
        )

    journal.info(
        f"Vérification des identifiants dans TAXREF : {quantite(len(cd_refs), 'identifiant')}."
    )
    if synonymes:
        remplaces = quantite(len(synonymes), "synonyme remplacé", "synonymes remplacés")
        exemples = citer([f"{i} par {cd_refs[i]}" for i in synonymes])
        journal.info(f"  {remplaces} par le CD_REF du taxon de référence : {exemples}.")
    if absents:
        journal.info(
            f"  {quantite(len(absents), 'identifiant absent', 'identifiants absents')} de "
            f"TAXREF, sans statut dans le fichier : {citer(absents)}."
        )
    if not (absents or synonymes):
        return tableau, colonne, None, None

    # Colonne technique, sans écraser une colonne existante, comme pour les noms
    # (correspondance_noms.rattacher_noms).
    colonne_cd_ref = "_cd_ref_rattache"
    while colonne_cd_ref in tableau.columns:
        colonne_cd_ref += "_"
    donnees = tableau.copy()
    donnees[colonne_cd_ref] = identifiants.map(cd_refs)

    nombre_lignes = identifiants.value_counts()
    feuille = pd.DataFrame(
        [
            (i, cd_refs[i], int(nombre_lignes[i]), resultat, CONSEQUENCES[resultat])
            for resultat, concernes in ((ABSENT, absents), (SYNONYME, synonymes))
            for i in concernes
        ],
        columns=COLONNES,
    )
    avertissement = None
    if absents:
        taxons = "le taxon n'en a" if len(absents) == 1 else "ces taxons n'en ont"
        avertissement = (
            f"{quantite(len(absents), 'identifiant est absent', 'identifiants sont absents')} "
            f"de TAXREF : {citer(absents)}. Sans statut dans le fichier, ce qui ne veut pas "
            f"dire que {taxons} pas. Voir la feuille « Contrôle des identifiants »."
        )
    return donnees, colonne_cd_ref, feuille, avertissement
