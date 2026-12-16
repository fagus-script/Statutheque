# Statuthèque : recherche les statuts d'une liste de taxons dans TAXREF.
# Copyright (C) 2025-2026  Elisa Fage
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Lancement du programme : réglage du terminal, puis application Qt (point d'entrée).

Commande : python main.py. Le déroulement lui-même (questions, traitement, fenêtre de
fin) est dans le contrôleur, controleur.deroulement.
"""

import logging
import sys
from pathlib import Path
from typing import TextIO

from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication

from controleur.deroulement import executer_programme
from modele.version import VERSION

# Message affiché dans le terminal au lancement, comme le conseille la GPL (fin du
# fichier LICENSE).
MENTION_LICENCE = (
    f"Statuthèque {VERSION} - Copyright (C) 2025-2026 Elisa Fage\n"
    "Logiciel libre, fourni SANS AUCUNE GARANTIE. Vous pouvez le redistribuer selon les\n"
    "conditions de la licence GNU GPL, version 3 ou ultérieure : "
    "https://www.gnu.org/licenses/\n"
)


def configurer_terminal(sortie: TextIO | None = None, erreurs: TextIO | None = None) -> None:
    """Affiche dans le terminal les messages du programme (module logging), tels quels.

    Les fichiers du programme notent leurs messages avec logging (journal.info,
    journal.error) ; ce réglage, fait une seule fois au lancement, décide où ils
    s'affichent. Messages ordinaires (INFO) vers la sortie normale, erreurs (ERROR) vers
    la sortie d'erreur, comme les print d'avant ; le texte est affiché sans ajout (ni
    date, ni niveau), suivi du détail Python pour une erreur qui en a un.

    Paramètres :
        sortie : la sortie normale (par défaut sys.stdout, le terminal).
        erreurs : la sortie d'erreur (par défaut sys.stderr, le terminal).
    """
    vers_sortie = logging.StreamHandler(sortie if sortie is not None else sys.stdout)
    vers_sortie.addFilter(lambda message: message.levelno < logging.ERROR)
    vers_erreurs = logging.StreamHandler(erreurs if erreurs is not None else sys.stderr)
    vers_erreurs.setLevel(logging.ERROR)
    logging.basicConfig(
        level=logging.INFO, format="%(message)s", handlers=[vers_sortie, vers_erreurs]
    )


def chemin_icone() -> Path:
    """Renvoie le chemin de l'icône du programme, ressources/statutheque.ico.

    Dans l'exécutable, PyInstaller extrait les fichiers joints (voir datas dans
    Statutheque.spec) dans un dossier temporaire, qu'il indique dans sys._MEIPASS ; sinon,
    l'icône est dans le dossier de main.py.
    """
    dossier = getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent
    return Path(dossier) / "ressources" / "statutheque.ico"


def main(arguments: list[str]) -> None:
    """Crée l'application Qt, puis laisse le contrôleur dérouler le programme.

    Le déroulement (questions, traitement, fenêtre de fin) est dans
    controleur.deroulement.executer_programme.

    Paramètres :
        arguments : les arguments de la ligne de commande, transmis à Qt.
    """
    # Crée l'application
    application = QApplication(arguments)
    # Icône des fenêtres et de la barre des tâches. Sans cette ligne, Qt cherche dans
    # l'exécutable une icône nommée IDI_ICON1, alors que PyInstaller range la sienne sous
    # le numéro 1 : les fenêtres auraient l'icône générique de Windows. Si le fichier
    # manque, l'icône reste vide et le programme fonctionne quand même.
    application.setWindowIcon(QIcon(str(chemin_icone())))
    # Par défaut, Qt ferme le programme dès que sa dernière fenêtre disparaît : fermer
    # « Traitement en cours » l'arrêtait en plein travail, sans message. Le programme ne
    # se ferme plus qu'à la fin du traitement (terminer_traitement) ou en cas d'erreur.
    application.setQuitOnLastWindowClosed(False)
    try:
        executer_programme(application)

    finally:
        # Ferme l'application dans tous les cas, même après une erreur imprévue.
        application.exit()


if __name__ == "__main__":
    # Réglage fait au lancement réel seulement : les tests, qui appellent main sans
    # passer par ici, restent silencieux.
    configurer_terminal()
    logging.getLogger(__name__).info(MENTION_LICENCE)
    main(sys.argv)
