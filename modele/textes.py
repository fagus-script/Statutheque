# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Mise en forme des nombres dans les messages (modèle)."""


def quantite(nombre: int, singulier: str, pluriel: str | None = None) -> str:
    """Écrit un nombre suivi du mot accordé, pour les messages du terminal.

    Exemples : « 1 paquet », « 4 paquets », « 4 085 statuts reçus ». Les milliers sont
    séparés par une espace.

    Paramètres :
        nombre : le nombre à écrire.
        singulier : le mot au singulier, employé pour 0 et 1.
        pluriel : le mot au pluriel ; par défaut, le singulier suivi d'un « s ».

    Renvoie :
        Le nombre et le mot, séparés par une espace.
    """
    mot = singulier if nombre <= 1 else (pluriel or singulier + "s")
    return f"{nombre:,}".replace(",", " ") + " " + mot
