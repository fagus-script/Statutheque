# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Préférences gardées d'une utilisation à l'autre : la dernière région choisie (vue).

Elles sont dans le dossier de l'utilisateur, et non à côté du programme, qui peut être
dans un dossier protégé : fichier preferences.ini du dossier Statutheque, dans %APPDATA%
sous Windows, dans ~/.config sous Linux et macOS. Ce fichier peut être supprimé sans
risque. S'il est absent, illisible ou impossible à écrire, la liste s'ouvre sur la
première région : QSettings (Qt) ne lève pas d'erreur.
"""

from PyQt5.QtCore import QSettings

CLE_DERNIERE_REGION = "derniere_region"


def ouvrir_preferences() -> QSettings:
    """Ouvre le fichier des préférences ; il n'est créé qu'à la première écriture."""
    preferences = QSettings(QSettings.IniFormat, QSettings.UserScope, "Statutheque", "preferences")
    preferences.setIniCodec("UTF-8")  # accents lisibles dans le fichier
    return preferences


def lire_derniere_region() -> str:
    """Renvoie la dernière région ou le dernier territoire choisi ; un texte vide sinon."""
    return str(ouvrir_preferences().value(CLE_DERNIERE_REGION, ""))


def noter_derniere_region(region: str) -> None:
    """Garde la région ou le territoire choisi pour la prochaine utilisation.

    Paramètres :
        region : le nom affiché dans la liste.
    """
    preferences = ouvrir_preferences()
    preferences.setValue(CLE_DERNIERE_REGION, region)
    preferences.sync()  # écrit tout de suite, même si le traitement est interrompu ensuite
