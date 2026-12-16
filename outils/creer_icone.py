# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
r"""Fabrique ressources/statutheque.ico, l'icône de l'exécutable, à partir de deux dessins.

Les dessins sont des fichiers SVG (images vectorielles, agrandissables sans perte) :
    ressources/statutheque.svg : le dessin principal, pour les tailles de 40 à 256 pixels ;
    ressources/statutheque_petite.svg : un dessin simplifié, aux traits plus épais, pour
        les tailles de 16 à 32 pixels, où les détails du dessin principal deviennent flous.

Chaque taille est dessinée séparément, puis rangée au format PNG dans le fichier .ico ;
Windows choisit l'image qui convient à l'endroit où l'icône est affichée.

Après une modification d'un dessin, depuis le dossier du programme :
    .venv\Scripts\python.exe -B outils\creer_icone.py
puis refabriquer l'exécutable (construire_exe.bat). Cet outil n'est pas embarqué dans
l'exécutable, qui n'a pas besoin de lire les fichiers SVG.
"""

import struct
import sys
from pathlib import Path

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PyQt5.QtGui import QGuiApplication, QImage, QPainter
from PyQt5.QtSvg import QSvgRenderer

RACINE = Path(__file__).resolve().parent.parent
DESSIN = RACINE / "ressources" / "statutheque.svg"
DESSIN_PETIT = RACINE / "ressources" / "statutheque_petite.svg"
ICONE = RACINE / "ressources" / "statutheque.ico"

# Tailles rangées dans l'icône, en pixels (les mêmes que l'icône précédente).
TAILLES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
# Le dessin simplifié sert jusqu'à cette taille comprise, le dessin principal au-delà.
TAILLE_MAX_DESSIN_PETIT = 32


def image_png(dessin: Path, taille: int) -> bytes:
    """Dessine un fichier SVG dans un carré de « taille » pixels, sur fond transparent.

    Paramètres :
        dessin : le fichier SVG.
        taille : le côté de l'image, en pixels.

    Renvoie :
        L'image, au format PNG.

    Lève :
        OSError : le fichier ne peut pas être lu.
        ValueError : le fichier n'est pas un dessin SVG lisible.
    """
    rendu = QSvgRenderer(QByteArray(dessin.read_bytes()))
    if not rendu.isValid():
        raise ValueError(f"Le dessin {dessin.name} n'est pas un fichier SVG lisible.")
    image = QImage(taille, taille, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    peintre = QPainter(image)
    peintre.setRenderHint(QPainter.Antialiasing)  # bords lissés
    rendu.render(peintre)
    peintre.end()
    tampon = QBuffer()
    tampon.open(QIODevice.WriteOnly)
    image.save(tampon, "PNG")
    return bytes(tampon.data())


def assembler_ico(images: dict[int, bytes]) -> bytes:
    """Range des images PNG carrées dans un fichier .ico.

    Structure du format .ico : un en-tête de 6 octets (0, 1 pour « icône », nombre
    d'images), une entrée de 16 octets par image (largeur et hauteur, 0 valant 256,
    nombre de couleurs, réservé, plans, bits par pixel, taille et position de l'image),
    puis les images elles-mêmes.

    Paramètres :
        images : pour chaque taille en pixels (1 à 256), l'image au format PNG.

    Renvoie :
        Le contenu du fichier .ico, images rangées de la plus petite à la plus grande.

    Lève :
        ValueError : une taille est hors de 1 à 256 pixels.
    """
    hors_limites = sorted(taille for taille in images if not 1 <= taille <= 256)
    if hors_limites:
        raise ValueError(f"Tailles impossibles dans une icône : {hors_limites}.")
    entete = struct.pack("<HHH", 0, 1, len(images))
    position = len(entete) + 16 * len(images)
    entrees, donnees = [], []
    for taille, png in sorted(images.items()):
        cote = taille % 256  # 256 s'écrit 0 : l'entrée n'a qu'un octet par dimension
        entrees.append(struct.pack("<BBBBHHII", cote, cote, 0, 0, 1, 32, len(png), position))
        donnees.append(png)
        position += len(png)
    return entete + b"".join(entrees) + b"".join(donnees)


def creer_icone(dessin: Path, dessin_petit: Path, icone: Path) -> None:
    """Crée le fichier .ico : dessin simplifié pour les petites tailles, principal ensuite.

    Toutes les images sont dessinées avant l'écriture : si un dessin est illisible, le
    fichier .ico existant n'est pas modifié.

    Paramètres :
        dessin : le dessin principal (SVG).
        dessin_petit : le dessin simplifié pour les petites tailles (SVG).
        icone : le fichier .ico à créer ; un fichier du même nom est remplacé.
    """
    images = {
        taille: image_png(dessin_petit if taille <= TAILLE_MAX_DESSIN_PETIT else dessin, taille)
        for taille in TAILLES
    }
    icone.write_bytes(assembler_ico(images))


def main() -> None:
    """Fabrique ressources/statutheque.ico à partir des deux dessins de ressources."""
    # Qt demande une application avant de dessiner ; aucune fenêtre n'est ouverte.
    _application = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    creer_icone(DESSIN, DESSIN_PETIT, ICONE)
    print(f"Icône créée : {ICONE.relative_to(RACINE)} ({len(TAILLES)} tailles).")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as erreur:
        sys.exit(f"L'icône n'a pas été créée. {erreur}")
