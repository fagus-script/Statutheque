# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests de la préparation du zip à diffuser (outils/preparer_diffusion.py).

Un faux exécutable et un dossier temporaire remplacent les vrais fichiers de dist.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import contextlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from outils import preparer_diffusion as diffusion

# Contenu possible d'un exécutable : le programme (avec son dossier ressources, qui
# contient l'icône des fenêtres), la bibliothèque standard, trois bibliothèques.
CONTENU = {"main", "modele", "vue", "controleur", "ressources", "_pyi_rth_utils", "json", "os"} | {
    "PyQt5",
    "pandas",
    "requests",
}


class BibliothequesTest(unittest.TestCase):
    """Bibliothèques retrouvées d'après le contenu de l'exécutable, et leurs licences."""

    def test_bibliotheques_sans_le_programme_ni_la_bibliotheque_standard(self):
        trouvees = diffusion.bibliotheques_embarquees(CONTENU)
        self.assertEqual(
            [bibliotheque.metadata["Name"] for bibliotheque in trouvees],
            ["pandas", "PyQt5", "PyQt5-Qt5", "PyQt5_sip", "requests"],
        )

    def test_contenu_inconnu_refuse(self):
        with self.assertRaisesRegex(ValueError, "bibliotheque_inconnue"):
            diffusion.bibliotheques_embarquees(CONTENU | {"bibliotheque_inconnue"})

    def test_chaque_bibliotheque_a_sa_licence_et_sa_source(self):
        texte = diffusion.texte_licences(
            diffusion.bibliotheques_embarquees(CONTENU), "Licence de Python"
        )
        for attendu in (
            "Licence de Python",
            "GNU LESSER GENERAL PUBLIC LICENSE",  # Qt
            "Apache License",  # requests
            "Riverbank Computing Limited",  # PyQt5, sans fichier de licence
            "https://download.qt.io/archive/qt/5.15/5.15.2/single/",
            "https://pypi.org/project/PyQt5/",
        ):
            with self.subTest(attendu=attendu):
                self.assertIn(attendu, texte)

    def test_bibliotheque_sans_licence_refusee(self):
        sans_licence = mock.Mock(metadata={"Name": "exemple"}, files=[])
        with self.assertRaisesRegex(ValueError, "exemple"):
            diffusion.licence_bibliotheque(sans_licence)


class ZipTest(unittest.TestCase):
    """Contenu du zip : quatre fichiers, jamais le barème."""

    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.dossier = Path(dossier.name)
        self.executable = self.dossier / diffusion.EXECUTABLE.name
        self.executable.write_bytes(b"faux programme")
        self.zip = self.dossier / "Statuthèque.zip"
        # Fausse licence de Python : l'emplacement de la vraie dépend du système.
        self.licence_python = self.dossier / "LICENSE_Python.txt"
        self.licence_python.write_text("Licence de Python (essai)", encoding="utf-8")

    def lancer(self, contenu):
        """Lance la préparation avec un faux exécutable et une fausse licence de Python."""
        with (
            mock.patch.multiple(
                diffusion,
                EXECUTABLE=self.executable,
                ZIP=self.zip,
                LICENCE_PYTHON=self.licence_python,
            ),
            mock.patch.object(diffusion, "contenu_executable", return_value=contenu),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            diffusion.main()

    def test_quatre_fichiers_sans_le_bareme_pose_a_cote(self):
        (self.dossier / "bareme_enjeux.json").write_text("{}", encoding="utf-8")
        self.lancer(CONTENU)
        with zipfile.ZipFile(self.zip) as archive:
            self.assertEqual(
                archive.namelist(),
                [
                    "Statuthèque.exe",
                    "LISEZ-MOI.txt",
                    "LICENSE.txt",
                    "LICENCES_BIBLIOTHEQUES.txt",
                ],
            )
            self.assertEqual(archive.read("Statuthèque.exe"), b"faux programme")
            # Mode d'emploi copié tel quel : accents et fins de ligne pour le Bloc-notes.
            self.assertEqual(
                archive.read("LISEZ-MOI.txt"), (diffusion.RACINE / "LISEZ-MOI.txt").read_bytes()
            )
            self.assertEqual(
                archive.read("LICENSE.txt"), (diffusion.RACINE / "LICENSE").read_bytes()
            )
            licences = archive.read("LICENCES_BIBLIOTHEQUES.txt").decode("utf-8")
            self.assertIn("Licence de Python (essai)", licences)
            self.assertIn("pandas", licences)

    def test_un_echec_ne_laisse_pas_l_ancien_zip(self):
        self.zip.write_bytes(b"ancien zip")
        with self.assertRaises(ValueError):
            self.lancer(CONTENU | {"bibliotheque_inconnue"})
        self.assertFalse(self.zip.exists())


if __name__ == "__main__":
    unittest.main()
