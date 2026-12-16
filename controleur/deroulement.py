# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Déroulement du programme : questions du début, traitement, fenêtre de fin (contrôleur).

executer_programme pose les questions par la vue (demander_parametres), lance le
traitement en arrière-plan (traitement.TraitementEnArrierePlan) avec la fenêtre
« Traitement en cours », puis terminer_traitement affiche la fenêtre de fin adaptée :
réussite, réserves, erreur ou annulation.
"""

import logging
import os

import pandas as pd
from PyQt5.QtWidgets import QApplication

# Le traitement en arrière-plan et la fiche des choix qu'il reçoit.
from controleur.traitement import ParametresTraitement, TraitementEnArrierePlan
from modele.bareme import NOM_FICHIER, lire_bareme
from modele.correspondance_noms import TYPE_IDENTIFIANTS
from modele.erreurs import ErreurInitialisation, TraitementAnnule
from modele.fichiers import garder_colonnes, lire_fichier
from modele.territoires_outre_mer import TERRITOIRES_OUTRE_MER
from vue.fenetres import FenetreAttente
from vue.messages import (
    afficher_annulation,
    afficher_erreur,
    afficher_fin,
    afficher_fin_avec_reserves,
)
from vue.questions import (
    demander_colonne,
    demander_fichier_entree,
    demander_fichier_sortie,
    demander_options,
)

# Messages du terminal : leur affichage est réglé au lancement (main.configurer_terminal).
journal = logging.getLogger(__name__)


def obtenir_donnees_entree() -> tuple[pd.DataFrame, str, str]:
    """Demande le fichier d'entrée et la colonne des taxons, puis lit le fichier.

    La vue pose les questions (fichier, puis colonne des taxons, son contenu et les
    colonnes à recopier, dans une seule fenêtre) ; le modèle lit le fichier et ne garde
    que les colonnes utiles. Si le fichier ne peut pas être lu, une fenêtre d'erreur en
    donne le détail (encodage, séparateur…) et le programme s'arrête sans seconde fenêtre.

    Renvoie :
        Le tableau (colonne des taxons et colonnes à recopier), le nom de la colonne des
        taxons et son contenu (identifiants TAXREF, noms scientifiques ou vernaculaires).

    Lève :
        TraitementAnnule : fichier ou colonne non choisis, ou fichier illisible (dans ce
            dernier cas, deja_signale est vrai : la fenêtre d'erreur a déjà été affichée).
    """
    chemin_entree = demander_fichier_entree()

    if not chemin_entree:
        raise TraitementAnnule("aucun fichier d'entrée choisi")

    try:
        donnees = lire_fichier(chemin_entree)
    except Exception as erreur:
        # Le détail de l'erreur aide à corriger le fichier (encodage, séparateur…).
        afficher_erreur(
            f"Impossible de lire le fichier « {os.path.basename(chemin_entree)} ».\n\n"
            f"Détail : {erreur}"
        )
        raise TraitementAnnule(
            "le fichier d'entrée n'a pas pu être lu", deja_signale=True
        ) from erreur

    choix = demander_colonne(donnees)

    if choix is None or not choix[0]:
        raise TraitementAnnule("aucune colonne choisie")

    colonne_choisie, colonnes_a_recopier, type_entree = choix

    return (
        garder_colonnes(donnees, colonne_choisie, colonnes_a_recopier),
        colonne_choisie,
        type_entree,
    )


def demander_parametres() -> ParametresTraitement:
    """Pose toutes les questions du début, puis rappelle les choix dans le terminal.

    Toutes les questions sont posées avant le traitement : il va ensuite jusqu'au bout
    sans rien demander. Ordre : fichier d'entrée, colonne des taxons et son contenu (une
    seule fenêtre), options du traitement (région, lignes d'origine et enjeux), fichier
    de sortie. Le barème des enjeux est lu avant la première question : la fenêtre des
    options en dépend, et un fichier abîmé est signalé tout de suite.

    Renvoie :
        Les choix de l'utilisateur.

    Lève :
        TraitementAnnule : une fenêtre a été annulée ou fermée ; le programme s'arrête
            sans fenêtre d'erreur.
        ErreurInitialisation : le fichier choisi ne contient aucune ligne de données
            (un fichier inutilisable reste une erreur).
        ValueError : le fichier du barème existe mais ne peut pas être utilisé.
    """
    bareme = lire_bareme()  # None sans fichier : les enjeux ne sont pas calculés

    # Fichier d'entrée, puis colonne des taxons et son contenu (une seule fenêtre).
    donnees, colonne_choisie, type_entree = obtenir_donnees_entree()

    if donnees.empty:
        raise ErreurInitialisation(
            texte_reponse="Le fichier choisi ne contient aucune ligne de données."
        )

    # Région de l'étude, et lignes d'origine gardées ou non. Les enjeux n'y sont pas
    # demandés : ils dépendent seulement du barème.
    options = demander_options(bareme=bareme)

    if options is None:
        raise TraitementAnnule("options du traitement non validées")

    region, avec_lignes_origine = options

    chemin_sortie = demander_fichier_sortie()

    if not chemin_sortie:
        raise TraitementAnnule("aucun fichier de sortie choisi")

    # Rappel des choix, en tête de ce qui s'affiche dans le terminal.
    contenu = "identifiants TAXREF" if type_entree == TYPE_IDENTIFIANTS else type_entree
    journal.info(f"Colonne choisie : « {colonne_choisie} », contenu : {contenu}")
    outre_mer = region in TERRITOIRES_OUTRE_MER
    journal.info(f"{'Territoire' if outre_mer else 'Région'} : {region}")
    journal.info(f"Lignes d'origine : {'oui' if avec_lignes_origine else 'non'}")
    if bareme is None:
        # Utile à qui a un barème mais a oublié de le copier à côté du programme.
        journal.info(f"Enjeux : non (pas de fichier {NOM_FICHIER})")
    elif bareme.pour_le_lieu(region) is None:
        # Utile à qui a un barème mais pas encore de règles pour ce lieu.
        lieu = "ce territoire" if outre_mer else "la métropole"
        journal.info(f"Enjeux : non (pas de règles pour {lieu} dans {NOM_FICHIER})")
    else:
        journal.info(f"Enjeux : oui (d'après {NOM_FICHIER})")
    journal.info(f"Fichier de sortie : {chemin_sortie}")
    journal.info("")

    return ParametresTraitement(
        donnees=donnees,
        colonne=colonne_choisie,
        type_entree=type_entree,
        region=region,
        avec_lignes_origine=avec_lignes_origine,
        bareme=bareme,
        chemin_sortie=chemin_sortie,
    )


def terminer_traitement(
    fil_traitement: TraitementEnArrierePlan,
    fenetre_attente: FenetreAttente,
    application: QApplication,
) -> None:
    """Affiche la fenêtre de fin selon l'issue du traitement, puis ferme le programme.

    Appelée par Qt quand le traitement s'arrête (signal finished de
    TraitementEnArrierePlan). Dans l'ordre : annulation (fichier non écrit, ou enregistré en
    entier si l'annulation est arrivée pendant l'enregistrement), erreur (phrase dans la
    fenêtre, détail Python dans le terminal), fin avec des réserves, fin sans réserve.

    Paramètres :
        fil_traitement : le traitement qui vient de s'arrêter.
        fenetre_attente : la fenêtre « Traitement en cours », fermée à la fin.
        application : l'application Qt, quittée à la fin.
    """
    erreur = fil_traitement.erreur_traitement

    if fil_traitement.annule and not (
        erreur is not None and fil_traitement.enregistrement_commence
    ):
        # Annulation pendant le traitement : arrêt avant l'enregistrement (aucun
        # fichier écrit), ou enregistrement mené à son terme (fichier complet).
        # Une erreur pendant l'enregistrement reste une erreur (cas suivant).
        if fil_traitement.enregistrement_commence:
            journal.info(
                "Annulation arrivée pendant l'enregistrement : le fichier a été "
                "enregistré en entier."
            )
        else:
            journal.info("Traitement annulé.")
        afficher_annulation(fil_traitement.enregistrement_commence, fil_traitement.chemin_sortie)
    elif erreur is not None:
        message = str(erreur) or type(erreur).__name__

        # Phrase en clair, puis le détail Python (exc_info), qui sert à trouver la cause.
        journal.error(
            f"\nLe traitement s'est arrêté : {message}\n"
            "Détail technique, utile pour corriger le programme :",
            exc_info=erreur,
        )

        afficher_erreur("Le traitement n'a pas pu être terminé.\n\n" + message)
    elif fil_traitement.avertissement_traitement:
        afficher_fin_avec_reserves(
            fil_traitement.avertissement_traitement,
            fil_traitement.chemin_sortie,
            remarque=fil_traitement.remarque_traitement,
        )
    else:
        afficher_fin(fil_traitement.chemin_sortie, remarque=fil_traitement.remarque_traitement)

    fenetre_attente.accept()
    application.quit()


def executer_programme(application: QApplication) -> None:
    """Enchaîne tout le programme : questions, traitement en arrière-plan, fenêtre de fin.

    « Traitement en cours » n'apparaît qu'une fois toutes les questions posées. Le
    traitement tourne en arrière-plan pendant que la fenêtre reste active ; à son arrêt,
    terminer_traitement affiche la fenêtre de fin.

    Si le démarrage échoue : une annulation (fenêtre de choix fermée) affiche « Traitement
    annulé », sauf si une fenêtre a déjà expliqué l'arrêt ; une autre erreur affiche sa
    phrase dans une fenêtre et son détail Python dans le terminal.

    Paramètres :
        application : l'application Qt, créée par main.py.
    """
    try:
        fenetre_attente = FenetreAttente()

        # Fenêtres de choix : fichier, colonne, options du traitement, fichier de résultats.
        parametres = demander_parametres()
        fil_traitement = TraitementEnArrierePlan(parametres, fenetre_attente=fenetre_attente)
        # « Traitement en cours » n'apparaît qu'une fois toutes les questions posées.
        fenetre_attente.show()

        # Qt appelle cette petite fonction sans paramètre quand le traitement s'arrête.
        fil_traitement.finished.connect(
            lambda: terminer_traitement(fil_traitement, fenetre_attente, application)
        )
        fil_traitement.start()

        application.exec_()  # Démarre la boucle d’événements Qt correctement

    except TraitementAnnule as annulation:
        # Annulation voulue, ou erreur déjà expliquée : pas de fenêtre d'erreur.
        journal.info(f"Traitement annulé : {annulation}.")
        if not annulation.deja_signale:
            afficher_annulation(raison=str(annulation))

    # Dernier filet : une erreur imprévue s'affiche, au lieu de fermer le programme sans message.
    except Exception as erreur:  # noqa: BLE001
        # Message court dans la fenêtre ; le détail Python (exc_info), utile pour corriger
        # le programme, va dans le terminal.
        message = str(erreur) or type(erreur).__name__
        journal.error(
            f"\nLe traitement n'a pas pu démarrer : {message}\n"
            "Détail technique, utile pour corriger le programme :",
            exc_info=erreur,
        )
        afficher_erreur(message)
