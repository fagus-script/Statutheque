# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Fenêtres de message : erreur, fin du traitement, annulation (vue)."""

import os

from PyQt5.QtWidgets import QMessageBox


def afficher_erreur(texte_erreur: str) -> None:
    """Affiche une fenêtre d'erreur et attend que l'utilisateur la ferme.

    Paramètres :
        texte_erreur : l'explication de l'erreur, sous le titre « Une erreur est survenue ! ».
    """
    fenetre = QMessageBox()
    fenetre.setIcon(QMessageBox.Critical)
    fenetre.setWindowTitle("Erreur")
    fenetre.setText("Une erreur est survenue !")
    fenetre.setInformativeText(texte_erreur)
    fenetre.setStandardButtons(QMessageBox.Ok)
    fenetre.exec_()


def chemin_a_afficher(chemin_sortie: str) -> str:
    r"""Écrit un chemin comme dans l'explorateur Windows (« \ »), pour l'afficher.

    Qt s'autorise à couper la ligne juste après « C: », ce qui isole « C: » sur une
    ligne : un caractère invisible qui interdit cette coupure (U+2060, « gluon de mots »)
    est placé après les deux-points.

    Paramètres :
        chemin_sortie : le chemin du fichier.
    """
    return os.path.normpath(chemin_sortie).replace(":", ":⁠", 1)


def texte_fichier_enregistre(chemin_sortie: str, remarque: str | None = None) -> str:
    """Écrit le texte qui confirme l'enregistrement du fichier.

    Paramètres :
        chemin_sortie : le chemin du fichier enregistré.
        remarque : une remarque sur son contenu, ajoutée à la fin (par exemple, lignes
            d'origine demandées mais non gardées, au-delà de 500 taxons ayant un statut) ;
            None sans remarque.
    """
    texte = f"Le fichier a été enregistré :\n{chemin_a_afficher(chemin_sortie)}"
    return texte + (f"\n\n{remarque}" if remarque else "")


def afficher_fin_avec_reserves(
    reserves: str, chemin_sortie: str, remarque: str | None = None
) -> None:
    """Affiche la fin du traitement avec des réserves qui peuvent fausser les statuts.

    Paramètres :
        reserves : les points à vérifier.
        chemin_sortie : le chemin du fichier enregistré.
        remarque : voir texte_fichier_enregistre.
    """
    fenetre = QMessageBox()
    fenetre.setIcon(QMessageBox.Warning)
    fenetre.setWindowTitle("Traitement terminé, avec des réserves")
    fenetre.setText("Le traitement est terminé, avec des réserves.")
    fenetre.setInformativeText(
        texte_fichier_enregistre(chemin_sortie, remarque)
        + f"\n\nPoints à vérifier :\n\n{reserves}"
    )
    fenetre.setStandardButtons(QMessageBox.Ok)
    fenetre.exec_()


def afficher_fin(chemin_sortie: str, remarque: str | None = None) -> None:
    """Affiche la fin du traitement sans réserve et confirme l'enregistrement du fichier.

    Paramètres :
        chemin_sortie : le chemin du fichier enregistré.
        remarque : voir texte_fichier_enregistre.
    """
    fenetre = QMessageBox()
    fenetre.setIcon(QMessageBox.Information)
    fenetre.setWindowTitle("Traitement terminé")
    fenetre.setText("Le traitement est terminé.")
    fenetre.setInformativeText(texte_fichier_enregistre(chemin_sortie, remarque))
    fenetre.setStandardButtons(QMessageBox.Ok)
    fenetre.exec_()


def afficher_annulation(
    enregistrement_commence: bool = False, chemin_sortie: str = "", raison: str | None = None
) -> None:
    """Affiche l'annulation du traitement.

    L'annulation vient d'une fenêtre du début (raison : « aucun fichier d'entrée
    choisi »…) ou arrive pendant le traitement. Le traitement s'arrête avant
    l'enregistrement du fichier Excel ; une fois commencé, l'enregistrement va jusqu'au
    bout : le fichier est alors complet.

    Paramètres :
        enregistrement_commence : vrai si l'annulation est arrivée pendant
            l'enregistrement ; le fichier est alors annoncé comme utilisable.
        chemin_sortie : le chemin du fichier, cité dans ce cas.
        raison : la raison de l'annulation, citée dans le message ; None sans raison.
    """
    fenetre = QMessageBox()
    fenetre.setIcon(QMessageBox.Information)
    fenetre.setWindowTitle("Traitement annulé")
    if enregistrement_commence:
        fenetre.setText("L'annulation est arrivée trop tard : le traitement était presque fini.")
        fenetre.setInformativeText(
            "Le fichier\n"
            f"{chemin_a_afficher(chemin_sortie)}\n"
            "a été enregistré en entier : vous pouvez l'utiliser."
        )
    else:
        fenetre.setText("Le traitement a été annulé" + (f" : {raison}." if raison else "."))
        fenetre.setInformativeText("Aucun fichier de résultats n'a été écrit.")
    fenetre.setStandardButtons(QMessageBox.Ok)
    fenetre.exec_()
