# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests de l'architecture Modèle-Vue-Contrôleur : quel dossier a le droit d'importer quoi.

Règles vérifiées en lisant les imports de chaque fichier, sans exécuter le code :
- modele/ n'importe ni PyQt5, ni la vue, ni le contrôleur ;
- vue/ n'importe ni le contrôleur, ni requests (accès à Internet), ni modele.taxref
  (l'API TAXREF), ni modele.fichiers (lecture et écriture des fichiers) ;
- controleur/traitement.py, qui tourne hors du fil principal, n'importe ni les questions
  (vue.questions), ni les messages (vue.messages), ni les classes de fenêtre de Qt
  (PyQt5.QtWidgets) : d'après la documentation de Qt (« Threading Basics »), les
  fenêtres ne fonctionnent que dans le fil principal ;
- aucun dossier n'importe main.py, le point de départ du programme ;
- main.py est le seul fichier Python à la racine du programme ;
- chaque fichier Python commence par la mention du copyright et de la licence.
Un dernier test importe tout le modèle dans un Python séparé et vérifie que PyQt5 n'est
pas chargé, même indirectement (par un module qui en importe un autre).

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import ast
import subprocess
import sys
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def modules_importes(source: str) -> set[str]:
    """Liste les modules importés par un texte Python, sous leur nom complet.

    « import x » donne x ; « from x import y » donne x et x.y, car y peut être un module
    du paquet x (par exemple « from modele import taxref » donne modele et modele.taxref).

    Paramètres :
        source : le texte du fichier Python.

    Renvoie :
        L'ensemble des noms complets des modules importés, où qu'ils soient dans le
        fichier (en tête ou à l'intérieur d'une fonction).
    """
    noms = set()
    for noeud in ast.walk(ast.parse(source)):
        if isinstance(noeud, ast.Import):
            noms.update(alias.name for alias in noeud.names)
        elif isinstance(noeud, ast.ImportFrom) and noeud.module:
            noms.add(noeud.module)
            noms.update(f"{noeud.module}.{alias.name}" for alias in noeud.names)
    return noms


def est_interdit(module: str, interdits: tuple[str, ...]) -> bool:
    """Dit si un module est l'un des modules interdits ou en fait partie.

    Paramètres :
        module : nom complet du module importé (par exemple PyQt5.QtCore).
        interdits : noms des modules ou paquets interdits (par exemple PyQt5).

    Renvoie :
        True si le module est interdit lui-même ou fait partie d'un paquet interdit.
    """
    return any(module == nom or module.startswith(nom + ".") for nom in interdits)


class LectureDesImportsTest(unittest.TestCase):
    """Les fonctions d'aide repèrent bien les imports : sinon, les règles passeraient à vide."""

    def test_les_deux_formes_d_import_sont_reperees(self):
        source = (
            "import requests\n"
            "from PyQt5.QtWidgets import QDialog\n"
            "from modele import taxref as api\n"
            "def plus_tard():\n"
            "    from vue.messages import afficher_erreur\n"
        )
        self.assertEqual(
            modules_importes(source),
            {
                "requests",
                "PyQt5.QtWidgets",
                "PyQt5.QtWidgets.QDialog",
                "modele",
                "modele.taxref",
                "vue.messages",
                "vue.messages.afficher_erreur",
            },
        )

    def test_un_sous_module_d_un_paquet_interdit_est_interdit(self):
        self.assertTrue(est_interdit("PyQt5.QtCore", ("PyQt5",)))
        self.assertTrue(est_interdit("modele.taxref", ("modele.taxref",)))
        self.assertFalse(est_interdit("modele.textes", ("modele.taxref",)))
        self.assertFalse(est_interdit("vue_bis", ("vue",)))  # même début, autre module


class ArchitectureTest(unittest.TestCase):
    """Imports permis à chaque dossier (règles en tête du fichier) et modèle sans PyQt5."""

    def verifier_dossier(self, dossier: str, interdits: tuple[str, ...]) -> None:
        """Vérifie qu'aucun fichier du dossier n'importe un module interdit."""
        fichiers = sorted((RACINE / dossier).glob("*.py"))
        self.assertIn("__init__.py", [chemin.name for chemin in fichiers])
        for chemin in fichiers:
            with self.subTest(fichier=f"{dossier}/{chemin.name}"):
                source = chemin.read_text(encoding="utf-8")
                fautifs = sorted(
                    nom for nom in modules_importes(source) if est_interdit(nom, interdits)
                )
                self.assertEqual(fautifs, [])

    def test_le_modele_n_importe_ni_fenetre_ni_controleur(self):
        self.verifier_dossier("modele", ("PyQt5", "vue", "controleur", "main"))

    def test_la_vue_ne_commande_rien_et_ne_touche_ni_fichiers_ni_internet(self):
        self.verifier_dossier(
            "vue", ("controleur", "main", "requests", "modele.taxref", "modele.fichiers")
        )

    def test_le_controleur_n_importe_pas_le_point_de_depart(self):
        self.verifier_dossier("controleur", ("main",))

    def test_le_traitement_en_arriere_plan_n_ouvre_aucune_fenetre(self):
        source = (RACINE / "controleur" / "traitement.py").read_text(encoding="utf-8")
        fautifs = sorted(
            nom
            for nom in modules_importes(source)
            if est_interdit(nom, ("vue.questions", "vue.messages", "PyQt5.QtWidgets"))
        )
        self.assertEqual(fautifs, [])

    def test_seul_main_reste_a_la_racine(self):
        self.assertEqual(sorted(chemin.name for chemin in RACINE.glob("*.py")), ["main.py"])

    def test_chaque_fichier_python_porte_la_mention_de_licence(self):
        fichiers = [RACINE / "main.py"]
        for dossier in ("controleur", "modele", "outils", "tests", "vue"):
            fichiers += sorted((RACINE / dossier).glob("*.py"))
        for chemin in fichiers:
            with self.subTest(fichier=str(chemin.relative_to(RACINE))):
                source = chemin.read_text(encoding="utf-8")
                # La mention est en commentaire, avant le texte de présentation.
                mention = source.split('"""')[0]
                self.assertIn("Copyright (C)", mention)
                self.assertIn("GNU", mention)
                self.assertTrue(ast.get_docstring(ast.parse(source)))

    def test_le_modele_seul_ne_charge_pas_pyqt5(self):
        # Importe tous les modules du modèle dans un Python neuf : PyQt5 ne doit pas être
        # chargé, même par un module importé indirectement.
        modules = sorted(
            f"modele.{chemin.stem}"
            for chemin in (RACINE / "modele").glob("*.py")
            if chemin.stem != "__init__"
        )
        code = (
            "import sys\n"
            + "".join(f"import {nom}\n" for nom in modules)
            + "print('PyQt5' in sys.modules)"
        )
        resultat = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=RACINE,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(resultat.stdout.strip(), "False")


if __name__ == "__main__":
    unittest.main()
