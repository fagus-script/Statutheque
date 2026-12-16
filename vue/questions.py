# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Questions du début : fichier d'entrée, colonne des taxons, options, fichier de sortie (vue).

Chaque fonction ouvre une fenêtre et renvoie la réponse, ou une valeur vide si la
fenêtre est fermée sans choix ; le contrôleur décide de la suite.
"""

import pandas as pd
from PyQt5.QtWidgets import QDialog, QFileDialog

from modele.bareme import Bareme
from vue.fenetres import FenetreChoixColonne, FenetreOptions
from vue.preferences import lire_derniere_region, noter_derniere_region


def demander_fichier_entree() -> str:
    """Demande le fichier d'entrée (Excel ou CSV).

    La lecture du fichier est faite par le contrôleur
    (controleur.deroulement.obtenir_donnees_entree).

    Renvoie :
        Le chemin du fichier choisi, ou un texte vide si la fenêtre est fermée sans choix.
    """
    options = QFileDialog.Options()
    options |= QFileDialog.ReadOnly
    chemin_entree, _ = QFileDialog.getOpenFileName(
        None,
        "Sélectionnez un fichier d'entrée",
        "",
        "Fichiers Excel ou CSV (*.xlsx *.xls *.csv);;Tous les fichiers (*)",
        options=options,
    )

    return chemin_entree


def demander_fichier_sortie() -> str:
    """Demande le fichier Excel de résultats.

    Renvoie :
        Le chemin choisi, ou un texte vide si la fenêtre est fermée sans choix.
    """
    options = QFileDialog.Options()
    chemin_sortie, _ = QFileDialog.getSaveFileName(
        None,
        "Enregistrer le fichier de résultats",
        "",
        "Fichiers Excel (*.xlsx);;Tous les fichiers (*)",
        options=options,
    )

    return chemin_sortie


def demander_options(bareme: Bareme | None) -> tuple[str, bool] | None:
    """Affiche la fenêtre « Options du traitement ».

    Région ou territoire d'outre-mer de l'étude, et lignes d'origine gardées ou non. La
    fenêtre dit aussi si les enjeux seront calculés : avec ou sans les lignes d'origine,
    si le barème a des règles pour ce lieu. La liste s'ouvre sur la région ou le
    territoire validé la fois précédente (preferences.py).

    Paramètres :
        bareme : le barème des enjeux ; None sans fichier de barème : la fenêtre ne parle
            pas des enjeux.

    Renvoie :
        La région ou le territoire choisi et l'état de la case (vrai : lignes d'origine
        gardées), ou None si la fenêtre est fermée sans valider.
    """
    fenetre = FenetreOptions(bareme, lire_derniere_region())
    if fenetre.exec_() == QDialog.Accepted:
        noter_derniere_region(fenetre.region_choisie)
        return fenetre.region_choisie, fenetre.enjeux
    return None


def demander_colonne(donnees: pd.DataFrame) -> tuple[str, list, str] | None:
    """Affiche la fenêtre « Choix de la colonne ».

    L'utilisateur choisit la colonne des taxons, ce qu'elle contient (identifiants
    TAXREF, noms scientifiques ou vernaculaires ; le contenu le plus probable est coché
    d'avance) et les autres colonnes à recopier.

    Paramètres :
        donnees : les données d'entrée, dont les colonnes sont proposées.

    Renvoie :
        La colonne choisie, les colonnes à recopier et le contenu de la colonne, ou None
        si la fenêtre est fermée sans valider.
    """
    fenetre = FenetreChoixColonne(donnees)
    if fenetre.exec_() == QDialog.Accepted:
        return fenetre.colonne_choisie, list(fenetre.colonnes_a_recopier), fenetre.type_entree

    return None
