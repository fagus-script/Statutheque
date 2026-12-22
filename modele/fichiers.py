# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Lecture du fichier d'entrée et enregistrement du fichier Excel (modèle)."""

import csv
import io
import logging
import os
from datetime import date
from itertools import islice

import pandas as pd
from openpyxl.styles import Alignment
from openpyxl.worksheet.worksheet import Worksheet

from modele.version import VERSION

# Messages du terminal : leur affichage est réglé au lancement (main.configurer_terminal).
journal = logging.getLogger(__name__)


# Séparateurs de colonnes reconnus dans un fichier CSV, avec leur nom pour le terminal.
SEPARATEURS_CSV = {";": "point-virgule", ",": "virgule", "\t": "tabulation"}
LIGNES_DETECTION_SEPARATEUR = 50

# Nom de la première feuille du fichier de résultats (« Sheet1 » jusqu'au 15/12/2026).
NOM_FEUILLE_STATUTS = "Statuts"


def lire_texte_csv(chemin: str) -> tuple[str, str]:
    """Lit un fichier CSV en entier et reconnaît son encodage.

    UTF-8 d'abord (« utf-8-sig » ignore la marque, ou BOM, qu'Excel place au début des
    fichiers « CSV UTF-8 ») ; sinon Windows-1252, en général l'encodage du format « CSV
    (séparateur : point-virgule) » d'Excel sous Windows en français. Un fichier
    Windows-1252 avec des accents n'est presque jamais de l'UTF-8 valide : l'ordre des
    essais ne les confond pas. Tout le fichier est décodé : un accent peut n'apparaître
    qu'à la dernière ligne.

    Paramètres :
        chemin : le chemin du fichier.

    Renvoie :
        Le texte du fichier et le nom de son encodage (« UTF-8 » ou « Windows-1252 »).

    Lève :
        ValueError : le fichier n'est ni en UTF-8 ni en Windows-1252.
    """
    with open(chemin, "rb") as fichier:
        contenu = fichier.read()
    try:
        return contenu.decode("utf-8-sig"), "UTF-8"
    except UnicodeDecodeError:
        pass
    try:
        return contenu.decode("cp1252"), "Windows-1252"
    except UnicodeDecodeError as erreur:
        raise ValueError(
            "Encodage du fichier non reconnu (ni UTF-8, ni Windows-1252) : "
            "enregistrez-le depuis Excel au format « CSV UTF-8 »."
        ) from erreur


def detecter_separateur(texte: str) -> str | None:
    """Reconnaît le séparateur de colonnes d'un texte CSV.

    csv.Sniffer (bibliothèque standard de Python) cherche, parmi les séparateurs reconnus,
    celui qui revient le même nombre de fois sur les premières lignes : une virgule dans
    une valeur (« 1,5 », « Linnaeus, 1758 ») ne le trompe pas. S'il ne conclut pas, le
    séparateur le plus présent dans la ligne des titres est retenu.

    Paramètres :
        texte : le contenu du fichier CSV.

    Renvoie :
        Le séparateur (« ; », « , » ou une tabulation) ; None s'il n'y en a aucun (une
        seule colonne).
    """
    lignes = list(islice(io.StringIO(texte, newline=""), LIGNES_DETECTION_SEPARATEUR))
    try:
        return csv.Sniffer().sniff("".join(lignes), delimiters="".join(SEPARATEURS_CSV)).delimiter
    except csv.Error:
        titres = lignes[0] if lignes else ""
        presents = [separateur for separateur in SEPARATEURS_CSV if separateur in titres]
        return max(presents, key=titres.count) if presents else None


def lire_csv(chemin: str) -> pd.DataFrame:
    """Lit un fichier CSV en UTF-8 ou Windows-1252, séparé par « ; », « , » ou une tabulation.

    L'encodage et le séparateur reconnus sont écrits dans le terminal. Avant, la virgule
    était essayée d'abord et le séparateur n'était cherché qu'en cas d'erreur de lecture :
    un fichier séparé par « ; » sans aucune virgule était lu comme une seule colonne
    (« cd_ref;commune »). Seul l'UTF-8 était lu.

    Paramètres :
        chemin : le chemin du fichier.

    Renvoie :
        Le contenu du fichier, la première ligne donnant les titres des colonnes.

    Lève :
        ValueError : encodage non reconnu (lire_texte_csv), ou fichier que pandas ne
            parvient pas à lire.
    """
    texte, encodage = lire_texte_csv(chemin)
    separateur = detecter_separateur(texte)
    if separateur is None:
        journal.info(
            f"Fichier CSV : encodage {encodage}, aucun séparateur de colonnes trouvé : "
            "lu comme une seule colonne."
        )
        return pd.read_csv(io.StringIO(texte))
    journal.info(
        f"Fichier CSV : encodage {encodage}, colonnes séparées par : "
        f"{SEPARATEURS_CSV[separateur]}."
    )
    return pd.read_csv(io.StringIO(texte), sep=separateur)


def lire_fichier(chemin: str) -> pd.DataFrame:
    """Lit le fichier d'entrée, Excel (.xlsx, .xls) ou CSV (.csv).

    Paramètres :
        chemin : le chemin du fichier ; son extension décide de la façon de le lire.

    Renvoie :
        Le contenu du fichier ; pour un fichier Excel, celui de sa première feuille.

    Lève :
        ValueError : extension non prise en charge, ou fichier CSV illisible (voir
            lire_csv).
    """
    extension = os.path.splitext(chemin)[-1].lower()

    # Lire le fichier en fonction de son extension
    if extension in [".xls", ".xlsx"]:
        return pd.read_excel(chemin)
    elif extension == ".csv":
        return lire_csv(chemin)
    else:
        # La fenêtre d'erreur est affichée par le contrôleur (obtenir_donnees_entree), qui
        # cite ce message.
        raise ValueError(
            f"Type de fichier non pris en charge ({extension or 'sans extension'}) : "
            "choisissez un fichier Excel (.xlsx, .xls) ou CSV (.csv)."
        )


def garder_colonnes(
    tableau: pd.DataFrame, colonne_taxons: str, colonnes_a_recopier: list[str]
) -> pd.DataFrame:
    """Ne garde que la colonne des taxons et les colonnes à recopier dans le résultat.

    Les colonnes à recopier sont rangées dans l'ordre du fichier d'entrée : la fenêtre
    de choix les donne dans un ordre qui change d'un lancement à l'autre. La colonne des
    taxons vient en premier, sauf si elle fait elle-même partie des colonnes à recopier :
    elle garde alors sa place dans le fichier.

    Paramètres :
        tableau : le contenu du fichier d'entrée.
        colonne_taxons : le nom de la colonne des taxons.
        colonnes_a_recopier : les noms des autres colonnes choisies par l'utilisateur,
            dans n'importe quel ordre.

    Renvoie :
        Un tableau avec les seules colonnes utiles.
    """
    colonnes_a_recopier = [nom for nom in tableau.columns if nom in colonnes_a_recopier]
    if not colonnes_a_recopier:
        return tableau[[colonne_taxons]]
    if colonne_taxons in colonnes_a_recopier:
        return tableau[colonnes_a_recopier]
    return tableau[[colonne_taxons] + colonnes_a_recopier]


def ajuster_feuille(feuille: Worksheet) -> None:
    """Élargit les colonnes et renvoie les textes longs à la ligne, pour tout lire.

    Chaque colonne prend la largeur de son plus long texte, sans dépasser 60 caractères ;
    sous la ligne des titres, les textes passent à la ligne et s'alignent en haut.

    Paramètres :
        feuille : une feuille du classeur Excel, modifiée sur place.
    """
    for colonne in feuille.columns:
        largeur = max(len(str(cellule.value or "")) for cellule in colonne)
        feuille.column_dimensions[colonne[0].column_letter].width = min(largeur + 2, 60)
        for cellule in colonne[1:]:
            cellule.alignment = Alignment(wrap_text=True, vertical="top")


# Rappel écrit dans la feuille « Informations » : le nom cité dans un texte n'est pas
# repris dans les résultats (voir « À savoir avant d'utiliser les résultats » du README).
AVERTISSEMENT_SYNONYMES = (
    "Statuts regroupés par taxon de référence (CD_REF), y compris ceux qu'un texte "
    "attribue à un nom devenu synonyme (sous-espèce, variété, forme…). Le nom cité "
    "dans le texte n'est pas repris : vérifiez-le dans le texte source avant "
    "d'utiliser un statut."
)


def feuille_informations(
    type_lieu: str, lieu: str, jour: date, version_taxref: int
) -> pd.DataFrame:
    """Construit la feuille « Informations » : conditions de la recherche.

    Les statuts changent avec les versions de TAXREF et les textes : la date et le lieu
    disent à quoi correspond le fichier, même renommé ou transmis. L'avertissement, en
    dernière ligne, suit aussi le fichier : un statut peut venir d'un synonyme.

    Paramètres :
        type_lieu : « Région » ou « Territoire ».
        lieu : la région ou le territoire choisi.
        jour : le jour de la recherche dans TAXREF.
        version_taxref : le numéro de version de TAXREF.
    """
    return pd.DataFrame(
        [
            (type_lieu, lieu),
            ("Date de la recherche", jour.strftime("%d/%m/%Y")),
            ("Source des statuts", f"TAXREF v{version_taxref} (https://taxref.mnhn.fr)"),
            ("Programme", f"Statuthèque {VERSION}"),
            ("Avertissement", AVERTISSEMENT_SYNONYMES),
        ],
        columns=["Information", "Valeur"],
    )


def enregistrer_excel(
    tableau: pd.DataFrame,
    chemin_sortie: str,
    version_taxref: int,
    controle: pd.DataFrame | None = None,
    correspondance: pd.DataFrame | None = None,
    supra_specifiques: pd.DataFrame | None = None,
    identifiants: pd.DataFrame | None = None,
    informations: pd.DataFrame | None = None,
    listes_regionales: pd.DataFrame | None = None,
) -> None:
    """Écrit le fichier Excel des résultats, avec ses feuilles annexes s'il y a lieu.

    La première feuille, « Statuts », contient les résultats, sans colonne de numéros de
    ligne ; sa colonne des CD_REF est nommée d'après la version de TAXREF (« CD_REF_v »
    suivi du numéro). Viennent ensuite, si elles ne sont pas vides, les feuilles
    « Correspondance des noms » (entrée par noms), « Contrôle des identifiants »
    (synonymes et identifiants absents de TAXREF), « Taxons supra-spécifiques » (genres,
    familles…), « Listes régionales » (listes rouges régionales et ZNIEFF écartées ou à
    vérifier) et « Contrôle TAXREF » (problèmes restants),
    puis « Informations » (lieu, date, versions).

    Paramètres :
        tableau : les résultats (statuts, et enjeux s'ils sont calculés).
        chemin_sortie : le chemin du fichier Excel ; un fichier existant est remplacé.
        version_taxref : le numéro de version de TAXREF.
        controle : les problèmes restants des vérifications de TAXREF ; facultatif.
        correspondance : le rattachement des noms d'entrée ; facultatif.
        supra_specifiques : les taxons de rang supérieur à l'espèce ; facultatif.
        identifiants : les synonymes et les identifiants absents de TAXREF
            (identifiants.rattacher_identifiants) ; facultatif.
        informations : les conditions de la recherche (feuille_informations) ; facultatif.
        listes_regionales : le choix de la liste la plus récente
            (listes_recentes.garder_listes_recentes) ; facultatif.
    """
    feuille_principale = tableau.rename(columns={"taxon_referenceId": f"CD_REF_v{version_taxref}"})
    annexes = {
        "Correspondance des noms": correspondance,
        "Contrôle des identifiants": identifiants,
        "Taxons supra-spécifiques": supra_specifiques,
        "Listes régionales": listes_regionales,
        "Contrôle TAXREF": controle,
        "Informations": informations,
    }
    annexes = {
        nom: feuille
        for nom, feuille in annexes.items()
        if feuille is not None and not feuille.empty
    }
    # Pas de colonne de numéros (index=False) : en pandas, ce sont des numéros de 0 à n-1,
    # sans titre, qui n'apportent rien au lecteur. La mise en forme, elle, ne change pas.
    if not annexes:
        # Rien à signaler et pas d'informations : une seule feuille.
        feuille_principale.to_excel(chemin_sortie, sheet_name=NOM_FEUILLE_STATUTS, index=False)
        return

    with pd.ExcelWriter(chemin_sortie) as classeur:
        feuille_principale.to_excel(classeur, sheet_name=NOM_FEUILLE_STATUTS, index=False)
        for nom, feuille in annexes.items():
            feuille.to_excel(classeur, sheet_name=nom, index=False)
            ajuster_feuille(classeur.sheets[nom])

    return
