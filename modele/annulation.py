# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Demande d'annulation du traitement et pauses interruptibles (modèle)."""

import threading

from modele.erreurs import TraitementAnnule

# Demande d'annulation du traitement (« Annuler », croix ou Échap de « Traitement en
# cours »), levée par controleur.traitement.TraitementEnArrierePlan.annuler. Le traitement
# la vérifie avant chaque appel à TAXREF, pendant les pauses entre deux essais et au début
# de chaque étape, et s'arrête alors proprement. L'enregistrement du fichier Excel, une
# fois commencé, n'est pas interrompu : le fichier n'est jamais écrit à moitié.
annulation_demandee = threading.Event()


def verifier_annulation() -> None:
    """Arrête le traitement (TraitementAnnule) si l'annulation a été demandée."""
    if annulation_demandee.is_set():
        raise TraitementAnnule("annulé pendant le traitement")


def attendre(secondes: float) -> None:
    """Pause entre deux essais, interrompue aussitôt par une demande d'annulation."""
    if annulation_demandee.wait(secondes):
        raise TraitementAnnule("annulé pendant le traitement")
