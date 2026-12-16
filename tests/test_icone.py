# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests de l'icône du programme : sa fabrication et l'icône des fenêtres.

Fabrication du fichier .ico (outils/creer_icone.py) ; icône donnée aux fenêtres au
démarrage (main.py), avec ce que la recette de l'exécutable embarque pour elle.

Les tests de fabrication utilisent deux petits dessins de test (un carré rouge, un carré
bleu) écrits dans un dossier temporaire : le dossier ressources n'est jamais modifié.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Pas d'affichage à l'écran pendant les tests.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt5.QtCore import QByteArray
from PyQt5.QtGui import QColor, QIcon, QImage
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import QApplication

import main as programme
from outils import creer_icone

APPLICATION = QApplication.instance() or QApplication([])

SIGNATURE_PNG = b"\x89PNG\r\n\x1a\n"


def carre_svg(couleur: str) -> str:
    """Dessin SVG de test : un carré plein de la couleur donnée."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        f'<rect width="10" height="10" fill="{couleur}"/></svg>'
    )


def lire_ico(contenu: bytes) -> list[tuple[int, int, bytes]]:
    """Lit un fichier .ico : (largeur, hauteur, image) pour chaque image rangée."""
    reserve, genre, nombre = struct.unpack_from("<HHH", contenu, 0)
    if (reserve, genre) != (0, 1):
        raise ValueError("Ce n'est pas un fichier .ico.")
    images = []
    for rang in range(nombre):
        largeur, hauteur, _, _, _, _, longueur, position = struct.unpack_from(
            "<BBBBHHII", contenu, 6 + 16 * rang
        )
        # 0 vaut 256 : l'entrée n'a qu'un octet par dimension.
        images.append((largeur or 256, hauteur or 256, contenu[position : position + longueur]))
    return images


class IconeDuProgrammeTest(unittest.TestCase):
    """Icône rangée dans ressources : dix tailles, au format PNG, et ses deux dessins."""

    def test_dix_tailles_carrees_en_png(self):
        images = lire_ico((creer_icone.RACINE / "ressources" / "statutheque.ico").read_bytes())
        self.assertEqual([largeur for largeur, _, _ in images], list(creer_icone.TAILLES))
        for largeur, hauteur, png in images:
            with self.subTest(taille=largeur):
                self.assertEqual(hauteur, largeur)
                self.assertTrue(png.startswith(SIGNATURE_PNG))
                image = QImage.fromData(png, "PNG")
                self.assertEqual((image.width(), image.height()), (largeur, largeur))
                # Le centre de l'icône est dessiné (lentille de la loupe), pas transparent.
                self.assertEqual(image.pixelColor(largeur // 2, largeur // 2).alpha(), 255)

    def test_les_deux_dessins_sont_des_svg_lisibles(self):
        for dessin in (creer_icone.DESSIN, creer_icone.DESSIN_PETIT):
            with self.subTest(dessin=dessin.name):
                self.assertTrue(QSvgRenderer(QByteArray(dessin.read_bytes())).isValid())


class FabricationTest(unittest.TestCase):
    """Fabrication de l'icône à partir de dessins de test, dans un dossier temporaire."""

    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.dossier = Path(dossier.name)
        self.dessin = self.dossier / "principal.svg"
        self.dessin.write_text(carre_svg("#ff0000"), encoding="utf-8")
        self.dessin_petit = self.dossier / "petit.svg"
        self.dessin_petit.write_text(carre_svg("#0000ff"), encoding="utf-8")
        self.icone = self.dossier / "essai.ico"

    def test_chaque_taille_vient_du_bon_dessin(self):
        creer_icone.creer_icone(self.dessin, self.dessin_petit, self.icone)
        images = lire_ico(self.icone.read_bytes())
        self.assertEqual([largeur for largeur, _, _ in images], list(creer_icone.TAILLES))
        for largeur, _, png in images:
            with self.subTest(taille=largeur):
                couleur = QImage.fromData(png, "PNG").pixelColor(largeur // 2, largeur // 2)
                attendue = "#0000ff" if largeur <= 32 else "#ff0000"
                self.assertEqual(couleur, QColor(attendue))

    def test_dessin_illisible_refuse_sans_toucher_l_ancienne_icone(self):
        self.icone.write_bytes(b"ancienne icone")
        self.dessin.write_text("ceci n'est pas un dessin", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "principal.svg"):
            creer_icone.creer_icone(self.dessin, self.dessin_petit, self.icone)
        self.assertEqual(self.icone.read_bytes(), b"ancienne icone")

    def test_dessin_absent_refuse(self):
        with self.assertRaises(OSError):
            creer_icone.creer_icone(self.dossier / "absent.svg", self.dessin_petit, self.icone)
        self.assertFalse(self.icone.exists())


class FormatIcoTest(unittest.TestCase):
    """En-tête et entrées du fichier .ico, vérifiés octet par octet."""

    def test_en_tete_et_entrees(self):
        contenu = creer_icone.assembler_ico({256: b"BB", 16: b"A"})
        self.assertEqual(struct.unpack_from("<HHH", contenu, 0), (0, 1, 2))
        # Images rangées de la plus petite à la plus grande, juste après les entrées.
        self.assertEqual(struct.unpack_from("<BBBBHHII", contenu, 6), (16, 16, 0, 0, 1, 32, 1, 38))
        self.assertEqual(struct.unpack_from("<BBBBHHII", contenu, 22), (0, 0, 0, 0, 1, 32, 2, 39))
        self.assertEqual(contenu[38:], b"ABB")

    def test_taille_impossible_refusee(self):
        with self.assertRaisesRegex(ValueError, "300"):
            creer_icone.assembler_ico({300: b"A"})


class IconeDesFenetresTest(unittest.TestCase):
    """Icône donnée aux fenêtres par main.py, et ce que la recette de l'exécutable embarque.

    Sans elle, les fenêtres auraient l'icône générique de Windows : Qt cherche dans
    l'exécutable une icône nommée IDI_ICON1, que PyInstaller ne crée pas.
    """

    def test_chemin_dans_le_dossier_du_programme(self):
        chemin = programme.chemin_icone()
        self.assertEqual(chemin, creer_icone.RACINE / "ressources" / "statutheque.ico")
        self.assertTrue(chemin.is_file())

    def test_chemin_dans_l_executable(self):
        # PyInstaller indique dans sys._MEIPASS le dossier où il extrait les fichiers joints.
        with mock.patch.object(sys, "_MEIPASS", "C:/Temp/_MEI123", create=True):
            chemin = programme.chemin_icone()
        self.assertEqual(chemin, Path("C:/Temp/_MEI123/ressources/statutheque.ico"))

    def test_qt_lit_les_dix_tailles_de_l_icone(self):
        # Lecture par le module qico de Qt, que la recette doit donc garder.
        icone = QIcon(str(programme.chemin_icone()))
        tailles = [taille.width() for taille in icone.availableSizes()]
        self.assertEqual(tailles, list(creer_icone.TAILLES))

    def test_main_donne_l_icone_aux_fenetres(self):
        with (
            mock.patch.object(programme, "QApplication") as application,
            mock.patch.object(programme, "executer_programme"),
        ):
            programme.main([])
        icone = application.return_value.setWindowIcon.call_args.args[0]
        self.assertEqual(len(icone.availableSizes()), len(creer_icone.TAILLES))

    def test_la_recette_garde_le_lecteur_d_icones_et_joint_l_icone(self):
        recette = (creer_icone.RACINE / "Statutheque.spec").read_text(encoding="utf-8")
        # Entre guillemets, qico.dll serait dans la liste des fichiers retirés.
        self.assertNotIn('"qico.dll"', recette)
        self.assertIn(
            'datas=[(os.path.join(SPECPATH, "ressources", "statutheque.ico"), "ressources")]',
            recette,
        )


if __name__ == "__main__":
    unittest.main()
