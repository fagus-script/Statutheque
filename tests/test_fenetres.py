# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne des fenêtres.

Textes, annulation d'une fenêtre de choix et messages d'erreur affichés.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import io
import logging
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Fenêtres Qt sans affichage à l'écran.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

DOSSIER_TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER_TESTS.parent))

import pandas as pd
from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDialog, QLabel, QMessageBox

import main as programme
from controleur import (
    deroulement,
    traitement,
)
from faux_bareme import BAREME_FICTIF, BAREME_FICTIF_OUTRE_MER
from modele import correspondance_noms as cn
from modele import taxref
from modele.bareme import Bareme
from modele.erreurs import ErreurInitialisation, ErreurTaxref, TraitementAnnule
from modele.fichiers import garder_colonnes, lire_fichier
from modele.regions import NOUVELLES_REGIONS
from modele.territoires_outre_mer import TERRITOIRES_OUTRE_MER
from modele.version import VERSION
from vue import preferences, questions
from vue.fenetres import FenetreAttente, FenetreOptions
from vue.messages import (
    afficher_annulation,
    afficher_fin,
    afficher_fin_avec_reserves,
    chemin_a_afficher,
)

APPLICATION = QApplication.instance() or QApplication([])

FICHIER_VIDE = "Le fichier choisi ne contient aucune ligne de données."


class OptionsDuTraitementTest(unittest.TestCase):
    """Fenêtre « Options du traitement » : région ou territoire, lignes d'origine et enjeux.

    Ces options sont demandées avant le traitement.
    """

    def test_textes_et_choix_par_defaut(self):
        fenetre = FenetreOptions(bareme=BAREME_FICTIF)
        self.assertEqual(fenetre.windowTitle(), "Options du traitement")
        # La case ne commande que les lignes d'origine ; les enjeux dépendent du barème.
        self.assertEqual(fenetre.case_enjeux.text(), "Garder les lignes d'origine")
        self.assertTrue(fenetre.case_enjeux.isChecked())
        textes = self.textes(fenetre)
        self.assertIn(
            "Les lignes d'origine ne sont gardées que si 500 taxons au plus ont un statut "
            "dans la région : au-delà, le programme fait automatiquement une ligne par taxon.",
            textes,
        )
        self.assertIn(
            "Les enjeux sont calculés dans les deux cas, d'après le fichier "
            "bareme_enjeux.json : les colonnes « Enjeux » et « Détail de l'enjeu » sont "
            "ajoutées.",
            textes,
        )
        fenetre.liste_regions.setCurrentText("Rhône-Alpes")
        fenetre.valider()
        self.assertEqual((fenetre.region_choisie, fenetre.enjeux), ("Rhône-Alpes", True))
        self.assertEqual(fenetre.result(), QDialog.Accepted)

    def test_sans_enjeux(self):
        fenetre = FenetreOptions(bareme=BAREME_FICTIF)
        fenetre.case_enjeux.click()
        fenetre.valider()
        self.assertIs(fenetre.enjeux, False)

    def test_territoires_apres_les_regions(self):
        fenetre = FenetreOptions(
            bareme=BAREME_FICTIF
        )  # gardée : sans elle, Qt supprimerait aussi la liste
        liste = fenetre.liste_regions
        textes = [liste.itemText(numero) for numero in range(liste.count())]
        self.assertEqual(textes, [*NOUVELLES_REGIONS, "", *TERRITOIRES_OUTRE_MER])
        self.assertEqual(liste.count(), 22 + 1 + 15)
        # Le trait de séparation ne peut pas être choisi.
        self.assertFalse(liste.model().item(len(NOUVELLES_REGIONS)).isEnabled())

    def test_textes_d_un_territoire_puis_retour_en_metropole(self):
        # Barème sans rubrique « outre_mer » : pas de règles pour la Guadeloupe.
        fenetre = FenetreOptions(bareme=BAREME_FICTIF)
        fenetre.case_enjeux.click()  # décochée : l'état reste le même d'un choix à l'autre
        fenetre.liste_regions.setCurrentText("Guadeloupe")
        self.assertEqual(fenetre.case_enjeux.text(), "Garder les lignes d'origine")
        textes = self.textes(fenetre)
        self.assertIn(
            "Colonnes du tableau, fixées pour ce territoire : Protection Nationale, "
            "Protection Régionale, Liste rouge nationale, ZNIEFF Déterminantes, "
            "Plan National d'Action.",
            textes,
        )
        self.assertIn(
            "Les enjeux ne sont pas calculés : le barème n'a pas de règles pour ce territoire "
            "(rubrique « outre_mer » du fichier bareme_enjeux.json).",
            textes,
        )
        self.assertNotIn("« Enjeux »", textes)
        self.assertFalse(fenetre.case_enjeux.isChecked())

        fenetre.liste_regions.setCurrentText("Rhône-Alpes")
        self.assertEqual(fenetre.case_enjeux.text(), "Garder les lignes d'origine")
        textes = self.textes(fenetre)
        self.assertIn("aux départements de la région choisie.", textes)
        self.assertIn("Les enjeux sont calculés dans les deux cas", textes)
        self.assertNotIn("outre-mer", textes)
        self.assertFalse(fenetre.case_enjeux.isChecked())

    def test_un_territoire_avec_ses_regles_calcule_les_enjeux(self):
        fenetre = FenetreOptions(bareme=BAREME_FICTIF_OUTRE_MER)
        fenetre.liste_regions.setCurrentText("La Réunion")
        self.assertEqual(fenetre.case_enjeux.text(), "Garder les lignes d'origine")
        textes = self.textes(fenetre)
        self.assertIn("Les enjeux sont calculés dans les deux cas", textes)
        self.assertIn(
            "Les lignes d'origine ne sont gardées que si 500 taxons au plus ont un statut "
            "dans le territoire : au-delà,",
            textes,
        )
        self.assertNotIn("pas de règles", textes)
        # Territoire absent de la rubrique « outre_mer » du même barème.
        fenetre.liste_regions.setCurrentText("Guadeloupe")
        self.assertEqual(fenetre.case_enjeux.text(), "Garder les lignes d'origine")
        self.assertIn("pas de règles pour ce territoire", self.textes(fenetre))

    def test_un_bareme_sans_regles_de_metropole_le_dit(self):
        sans_metropole = Bareme(BAREME_FICTIF.niveaux, [], BAREME_FICTIF_OUTRE_MER.outre_mer)
        fenetre = FenetreOptions(bareme=sans_metropole)
        fenetre.liste_regions.setCurrentText("Rhône-Alpes")
        self.assertEqual(fenetre.case_enjeux.text(), "Garder les lignes d'origine")
        self.assertIn(
            "Les enjeux ne sont pas calculés : le barème n'a pas de règles pour la métropole "
            "(rubrique « groupes » du fichier bareme_enjeux.json).",
            self.textes(fenetre),
        )

    def test_aucune_explication_coupee(self):
        # Chaque texte reçoit la hauteur dont il a besoin à cette largeur, quel que soit
        # le choix : avant correction, la fin de la dernière explication était coupée.
        for bareme in (BAREME_FICTIF, BAREME_FICTIF_OUTRE_MER, None):
            fenetre = FenetreOptions(bareme)
            fenetre.show()  # placée comme à l'écran (affichage « offscreen » des tests)
            self.addCleanup(fenetre.close)
            for choix in ("Rhône-Alpes", "Guadeloupe", "La Réunion", "Rhône-Alpes"):
                fenetre.liste_regions.setCurrentText(choix)
                APPLICATION.processEvents()
                for libelle in fenetre.findChildren(QLabel):
                    texte = libelle.text()[:30]
                    with self.subTest(bareme=bareme is not None, choix=choix, texte=texte):
                        self.assertGreaterEqual(
                            libelle.height(), libelle.heightForWidth(libelle.width())
                        )

    def test_sans_bareme_la_fenetre_ne_parle_pas_des_enjeux(self):
        fenetre = FenetreOptions(bareme=None)
        for choix, lieu in (("Rhône-Alpes", "la région"), ("Guadeloupe", "le territoire")):
            with self.subTest(choix=choix):
                fenetre.liste_regions.setCurrentText(choix)
                self.assertEqual(fenetre.case_enjeux.text(), "Garder les lignes d'origine")
                textes = self.textes(fenetre)
                self.assertNotIn("enjeu", textes.lower())
                self.assertIn(
                    "Les lignes d'origine ne sont gardées que si 500 taxons au plus ont un "
                    f"statut dans {lieu} : au-delà,",
                    textes,
                )
        # La case garde les lignes d'origine, comme avec un barème.
        self.assertTrue(fenetre.case_enjeux.isChecked())

    def test_un_territoire_choisi_est_renvoye(self):
        fenetre = FenetreOptions(bareme=BAREME_FICTIF)
        fenetre.liste_regions.setCurrentText("TAAF – Terre-Adélie")
        fenetre.valider()
        self.assertEqual((fenetre.region_choisie, fenetre.enjeux), ("TAAF – Terre-Adélie", True))

    def test_la_fonction_renvoie_region_et_enjeux_ou_rien(self):
        for resultat, attendu in ((QDialog.Accepted, ("Corse", False)), (QDialog.Rejected, None)):
            with self.subTest(resultat=resultat):
                fausse = mock.Mock(region_choisie="Corse", enjeux=False)
                fausse.exec_.return_value = resultat
                with (
                    mock.patch.object(questions, "FenetreOptions", return_value=fausse) as fenetre,
                    mock.patch.object(questions, "lire_derniere_region", lambda: "Alsace"),
                    mock.patch.object(questions, "noter_derniere_region") as noter,
                ):
                    self.assertEqual(questions.demander_options(bareme=None), attendu)
                fenetre.assert_called_once_with(None, "Alsace")
                # Fenêtre fermée sans valider : le choix précédent reste en mémoire.
                self.assertEqual(noter.call_args_list, [mock.call("Corse")] if attendu else [])

    @staticmethod
    def textes(fenetre):
        return " ".join(libelle.text() for libelle in fenetre.findChildren(QLabel))


class EmplacementDesPreferencesTest(unittest.TestCase):
    """Le fichier des préférences est dans le dossier de l'utilisateur."""

    def test_emplacement_du_fichier(self):
        # Le fichier n'est ni lu ni créé ici.
        chemin = Path(preferences.ouvrir_preferences().fileName())
        self.assertEqual(chemin.parts[-2:], ("Statutheque", "preferences.ini"))
        # Sous Windows, dans %APPDATA% ; ailleurs, Qt choisit le dossier habituel du
        # système (~/.config sous Linux).
        if sys.platform == "win32":
            self.assertIn("AppData", chemin.parts)


class DerniereRegionTest(unittest.TestCase):
    """La liste s'ouvre sur la région validée la fois précédente.

    Les préférences de ces tests sont dans un dossier temporaire, jamais dans celui de
    l'utilisateur.
    """

    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.fichier = Path(dossier.name) / "preferences.ini"

        def ouvrir():
            reglages = QSettings(str(self.fichier), QSettings.IniFormat)
            reglages.setIniCodec("UTF-8")
            return reglages

        remplacement = mock.patch.object(preferences, "ouvrir_preferences", ouvrir)
        remplacement.start()
        self.addCleanup(remplacement.stop)

    def test_premiere_utilisation(self):
        self.assertEqual(preferences.lire_derniere_region(), "")
        self.assertFalse(self.fichier.exists())  # lire ne crée pas le fichier

    def test_chaque_choix_est_retrouve_avec_ses_accents(self):
        for region in [*NOUVELLES_REGIONS, *TERRITOIRES_OUTRE_MER]:
            with self.subTest(region=region):
                preferences.noter_derniere_region(region)
                self.assertEqual(preferences.lire_derniere_region(), region)
                fenetre = FenetreOptions(BAREME_FICTIF, preferences.lire_derniere_region())
                self.assertEqual(fenetre.liste_regions.currentText(), region)

    def test_une_region_absente_de_la_liste_laisse_la_premiere(self):
        for region in ("", "Atlantide"):
            with self.subTest(region=region):
                fenetre = FenetreOptions(BAREME_FICTIF, region)
                self.assertEqual(
                    fenetre.liste_regions.currentText(), next(iter(NOUVELLES_REGIONS))
                )

    def test_un_fichier_illisible_n_arrete_pas_le_programme(self):
        self.fichier.write_bytes(b"\xff\xfe\x00 ceci n'est pas un fichier ini [[[")
        self.assertEqual(preferences.lire_derniere_region(), "")

    def test_un_fichier_impossible_a_ecrire_n_arrete_pas_le_programme(self):
        self.fichier.mkdir()  # un dossier à la place du fichier
        preferences.noter_derniere_region("Corse")
        self.assertEqual(preferences.lire_derniere_region(), "")

    def test_les_textes_suivent_le_territoire_propose(self):
        fenetre = FenetreOptions(bareme=BAREME_FICTIF, region_proposee="Guadeloupe")
        self.assertEqual(fenetre.case_enjeux.text(), "Garder les lignes d'origine")


class AnnulationTest(unittest.TestCase):
    """Une fenêtre du début annulée ou fermée arrête le programme, sans erreur Python."""

    def test_la_fenetre_du_fichier_d_entree_renvoie_le_chemin_ou_rien(self):
        # La vue pose seulement la question : c'est le contrôleur qui lit le fichier.
        for chemin in ("taxons.csv", ""):
            with (
                self.subTest(chemin=chemin),
                mock.patch.object(
                    questions.QFileDialog, "getOpenFileName", return_value=(chemin, "")
                ),
            ):
                self.assertEqual(questions.demander_fichier_entree(), chemin)

    def test_fichier_d_entree_non_choisi(self):
        with (
            mock.patch.object(questions.QFileDialog, "getOpenFileName", return_value=("", "")),
            self.assertRaisesRegex(TraitementAnnule, "aucun fichier d'entrée choisi"),
        ):
            deroulement.obtenir_donnees_entree()

    def test_colonne_non_choisie(self):
        with (
            mock.patch.multiple(
                deroulement,
                demander_fichier_entree=lambda: "taxons.csv",
                lire_fichier=lambda chemin: pd.DataFrame({"cd_ref": [2962]}),
                demander_colonne=lambda entree: None,
            ),
            self.assertRaisesRegex(TraitementAnnule, "aucune colonne choisie"),
        ):
            deroulement.obtenir_donnees_entree()

    def test_le_fichier_d_entree_donne_aussi_le_contenu_de_la_colonne(self):
        entree = pd.DataFrame({"cd_ref": [2962], "commune": ["A"], "date": ["2026"]})
        with mock.patch.multiple(
            deroulement,
            demander_fichier_entree=lambda: "taxons.csv",
            lire_fichier=lambda chemin: entree,
            demander_colonne=lambda entree: ("cd_ref", ["commune"], cn.TYPE_IDENTIFIANTS),
        ):
            donnees, colonne, type_entree = deroulement.obtenir_donnees_entree()
        self.assertEqual(donnees.columns.tolist(), ["cd_ref", "commune"])
        self.assertEqual((colonne, type_entree), ("cd_ref", cn.TYPE_IDENTIFIANTS))

    def lancer_controleur(self, **fenetres):
        reponses = {
            "obtenir_donnees_entree": lambda: (
                pd.DataFrame({"cd_ref": [2962]}),
                "cd_ref",
                cn.TYPE_IDENTIFIANTS,
            ),
            "lire_bareme": lambda: BAREME_FICTIF,
            "demander_options": lambda bareme: ("Rhône-Alpes", True),
            "demander_fichier_sortie": lambda: "sortie.xlsx",
        }
        reponses.update(fenetres)
        with mock.patch.multiple(deroulement, **reponses):
            return deroulement.demander_parametres()

    def test_les_reponses_sont_reunies_dans_les_parametres(self):
        parametres = self.lancer_controleur()
        self.assertEqual(parametres.donnees["cd_ref"].tolist(), [2962])
        self.assertEqual(
            (
                parametres.colonne,
                parametres.type_entree,
                parametres.region,
                parametres.avec_lignes_origine,
                parametres.chemin_sortie,
            ),
            ("cd_ref", cn.TYPE_IDENTIFIANTS, "Rhône-Alpes", True, "sortie.xlsx"),
        )

    def test_la_fenetre_des_options_sait_s_il_y_a_un_bareme(self):
        for bareme, enjeux in (
            (BAREME_FICTIF, "Enjeux : oui (d'après bareme_enjeux.json)"),
            (None, "Enjeux : non (pas de fichier bareme_enjeux.json)"),
        ):
            options = mock.Mock(return_value=("Rhône-Alpes", True))
            with (
                self.subTest(bareme=bareme is not None),
                self.assertLogs(level="INFO") as journal,
            ):
                parametres = self.lancer_controleur(
                    lire_bareme=lambda bareme=bareme: bareme, demander_options=options
                )
                options.assert_called_once_with(bareme=bareme)
                self.assertIs(parametres.bareme, bareme)
                messages = [message.getMessage() for message in journal.records]
                self.assertIn("Lignes d'origine : oui", messages)
                self.assertIn(enjeux, messages)

    def test_le_terminal_dit_si_les_enjeux_sont_calcules_pour_le_lieu(self):
        sans_metropole = Bareme(BAREME_FICTIF.niveaux, [], BAREME_FICTIF_OUTRE_MER.outre_mer)
        # Lieu, barème, case cochée, puis les deux lignes attendues dans le terminal.
        cas = [
            (
                "La Réunion",
                BAREME_FICTIF_OUTRE_MER,
                True,
                "oui",
                "oui (d'après bareme_enjeux.json)",
            ),
            # Case décochée : une ligne par taxon, mais les enjeux sont calculés.
            ("Rhône-Alpes", BAREME_FICTIF, False, "non", "oui (d'après bareme_enjeux.json)"),
            (
                "Guadeloupe",
                BAREME_FICTIF_OUTRE_MER,
                True,
                "oui",
                "non (pas de règles pour ce territoire dans bareme_enjeux.json)",
            ),
            (
                "Rhône-Alpes",
                sans_metropole,
                False,
                "non",
                "non (pas de règles pour la métropole dans bareme_enjeux.json)",
            ),
            ("Guadeloupe", None, True, "oui", "non (pas de fichier bareme_enjeux.json)"),
        ]
        for region, bareme, coche, lignes_origine, enjeux in cas:
            with (
                self.subTest(region=region, bareme=bareme is not None, coche=coche),
                self.assertLogs(level="INFO") as journal,
            ):
                self.lancer_controleur(
                    lire_bareme=lambda bareme=bareme: bareme,
                    demander_options=lambda bareme, region=region, coche=coche: (region, coche),
                )
                messages = [message.getMessage() for message in journal.records]
                self.assertIn(f"Lignes d'origine : {lignes_origine}", messages)
                self.assertIn(f"Enjeux : {enjeux}", messages)
                lieu = "Territoire" if region != "Rhône-Alpes" else "Région"
                self.assertIn(f"{lieu} : {region}", messages)

    def test_un_bareme_abime_est_signale_avant_toute_question(self):
        question = mock.Mock()
        with self.assertRaisesRegex(ValueError, "barème abîmé"):
            self.lancer_controleur(
                lire_bareme=mock.Mock(side_effect=ValueError("barème abîmé")),
                obtenir_donnees_entree=question,
            )
        question.assert_not_called()

    def test_le_traitement_ne_pose_aucune_question(self):
        # Les questions sont posées avant (demander_parametres) : créer le traitement
        # n'ouvre aucune fenêtre de choix.
        piege = mock.Mock(side_effect=AssertionError("question posée par le traitement"))
        parametres = traitement.ParametresTraitement(
            donnees=pd.DataFrame({"cd_ref": [2962]}),
            colonne="cd_ref",
            type_entree=cn.TYPE_IDENTIFIANTS,
            region="Corse",
            avec_lignes_origine=False,
            bareme=None,
            chemin_sortie="sortie.xlsx",
        )
        with mock.patch.multiple(
            deroulement,
            obtenir_donnees_entree=piege,
            demander_options=piege,
            demander_fichier_sortie=piege,
        ):
            fil_traitement = traitement.TraitementEnArrierePlan(
                parametres, fenetre_attente=mock.Mock()
            )
        piege.assert_not_called()
        self.assertEqual(
            (
                fil_traitement.colonne_choisie,
                fil_traitement.region,
                fil_traitement.avec_lignes_origine,
                fil_traitement.chemin_sortie,
            ),
            ("cd_ref", "Corse", False, "sortie.xlsx"),
        )

    def test_options_ou_fichier_de_sortie_non_choisis(self):
        cas = {
            "options du traitement non validées": {"demander_options": lambda bareme: None},
            "aucun fichier de sortie choisi": {"demander_fichier_sortie": lambda: ""},
        }
        for raison, fenetre in cas.items():
            with self.subTest(raison), self.assertRaisesRegex(TraitementAnnule, raison):
                self.lancer_controleur(**fenetre)

    def test_fichier_sans_donnees_reste_une_erreur(self):
        with self.assertRaises(ErreurInitialisation) as contexte:
            self.lancer_controleur(
                obtenir_donnees_entree=lambda: (
                    pd.DataFrame({"cd_ref": []}),
                    "cd_ref",
                    cn.TYPE_IDENTIFIANTS,
                )
            )
        self.assertEqual(str(contexte.exception), FICHIER_VIDE)


class DemarrageTest(unittest.TestCase):
    """Démarrage par main.main, puis deroulement.executer_programme.

    Annulation d'une fenêtre du début, sans fenêtre d'erreur ; erreur au démarrage en
    clair.
    """

    def lancer_main(self, erreur):
        fenetre_erreur = mock.Mock()
        self.fenetre_annulation = mock.Mock()
        with (
            mock.patch.object(programme, "QApplication"),
            mock.patch.multiple(
                deroulement,
                FenetreAttente=mock.Mock(),
                demander_parametres=mock.Mock(side_effect=erreur),
                TraitementEnArrierePlan=mock.Mock(),
                afficher_erreur=fenetre_erreur,
                afficher_annulation=self.fenetre_annulation,
            ),
            self.assertLogs(level="INFO") as journal,
        ):
            programme.main([])
        # Messages notés avec logging : niveau, texte et détail Python éventuel.
        return fenetre_erreur, [
            (message.levelno, message.getMessage(), message.exc_info)
            for message in journal.records
        ]

    def test_annulation_fenetre_avec_la_raison_sans_fenetre_d_erreur(self):
        fenetre_erreur, messages = self.lancer_main(
            TraitementAnnule("options du traitement non validées")
        )
        fenetre_erreur.assert_not_called()
        # Un seul message, ordinaire, sans détail Python.
        self.assertEqual(
            messages,
            [(logging.INFO, "Traitement annulé : options du traitement non validées.", None)],
        )
        self.fenetre_annulation.assert_called_once_with(
            raison="options du traitement non validées"
        )

    def test_traitement_en_cours_apparait_apres_les_questions(self):
        fenetre_attente = mock.Mock()

        def questions():
            # Pendant les fenêtres de choix, « Traitement en cours » n'est pas affichée.
            fenetre_attente.show.assert_not_called()
            return mock.Mock()

        with (
            mock.patch.object(programme, "QApplication"),
            mock.patch.multiple(
                deroulement,
                FenetreAttente=mock.Mock(return_value=fenetre_attente),
                demander_parametres=mock.Mock(side_effect=questions),
                TraitementEnArrierePlan=mock.Mock(),
            ),
        ):
            programme.main([])
        fenetre_attente.show.assert_called_once_with()

    def test_main_cree_l_application_et_la_confie_au_controleur(self):
        # main.py ne fait que créer l'application, appeler le contrôleur, puis fermer
        # l'application, même si une erreur imprévue s'échappe du contrôleur.
        with (
            mock.patch.object(programme, "QApplication") as application,
            mock.patch.object(
                programme, "executer_programme", side_effect=RuntimeError("imprévu")
            ) as controleur,
            self.assertRaises(RuntimeError),
        ):
            programme.main(["Statuthèque"])
        application.assert_called_once_with(["Statuthèque"])
        controleur.assert_called_once_with(application.return_value)
        application.return_value.exit.assert_called_once_with()

    def test_arret_deja_explique_sans_seconde_fenetre(self):
        # Fichier illisible : sa fenêtre d'erreur a déjà été affichée par le contrôleur
        # (obtenir_donnees_entree).
        fenetre_erreur, messages = self.lancer_main(
            TraitementAnnule("le fichier d'entrée n'a pas pu être lu", deja_signale=True)
        )
        fenetre_erreur.assert_not_called()
        self.fenetre_annulation.assert_not_called()
        self.assertEqual(
            messages,
            [(logging.INFO, "Traitement annulé : le fichier d'entrée n'a pas pu être lu.", None)],
        )

    def test_erreur_au_demarrage_en_clair(self):
        erreur = ErreurInitialisation(texte_reponse=FICHIER_VIDE)
        fenetre_erreur, messages = self.lancer_main(erreur)
        # La fenêtre ne montre que la phrase ; le détail Python va dans le terminal.
        fenetre_erreur.assert_called_once_with(FICHIER_VIDE)
        ((niveau, texte, detail_python),) = messages
        self.assertEqual(niveau, logging.ERROR)
        self.assertTrue(
            texte.startswith(f"\nLe traitement n'a pas pu démarrer : {FICHIER_VIDE}\n")
        )
        self.assertIs(detail_python[1], erreur)


class TerminalTest(unittest.TestCase):
    """main.configurer_terminal : messages affichés tels quels.

    Les erreurs vont sur la sortie d'erreur, avec le détail Python (sorties de test, pas
    le vrai terminal).
    """

    def setUp(self):
        # Le réglage modifie la configuration générale de logging : elle est remise dans
        # son état d'origine après chaque test.
        racine = logging.getLogger()
        self.etat_d_origine = racine.handlers[:], racine.level
        racine.handlers.clear()  # basicConfig ne fait rien si des destinations existent déjà
        self.addCleanup(self.remettre_en_etat)
        self.sortie, self.erreurs = io.StringIO(), io.StringIO()
        programme.configurer_terminal(self.sortie, self.erreurs)

    def remettre_en_etat(self):
        racine = logging.getLogger()
        destinations, niveau = self.etat_d_origine
        racine.handlers[:] = destinations
        racine.setLevel(niveau)

    def test_message_ordinaire_tel_quel_sur_la_sortie_normale(self):
        deroulement.journal.info("Calcul des enjeux…")
        self.assertEqual(self.sortie.getvalue(), "Calcul des enjeux…\n")
        self.assertEqual(self.erreurs.getvalue(), "")

    def test_la_licence_est_affichee_au_lancement(self):
        # Lance main.py comme « python main.py », sans fenêtre ni traitement.
        with (
            mock.patch.object(deroulement, "executer_programme") as executer,
            mock.patch("PyQt5.QtWidgets.QApplication"),
        ):
            runpy.run_path(programme.__file__, run_name="__main__")
        executer.assert_called_once()
        self.assertEqual(self.sortie.getvalue(), programme.MENTION_LICENCE + "\n")
        self.assertIn("SANS AUCUNE GARANTIE", programme.MENTION_LICENCE)
        self.assertTrue(programme.MENTION_LICENCE.startswith(f"Statuthèque {VERSION} - "))

    def test_le_numero_de_version_convient_aux_proprietes_de_l_executable(self):
        # Deux à quatre nombres : Statutheque.spec les complète à quatre.
        self.assertRegex(VERSION, r"^\d+(\.\d+){1,3}$")

    def test_erreur_avec_le_detail_python_sur_la_sortie_d_erreur(self):
        try:
            raise ValueError("TAXREF indisponible.")
        except ValueError as erreur:
            deroulement.journal.error(
                "\nLe traitement s'est arrêté : TAXREF indisponible.\n"
                "Détail technique, utile pour corriger le programme :",
                exc_info=erreur,
            )
        texte = self.erreurs.getvalue()
        # Même texte qu'avant : la phrase, puis le détail Python juste dessous.
        self.assertTrue(
            texte.startswith(
                "\nLe traitement s'est arrêté : TAXREF indisponible.\n"
                "Détail technique, utile pour corriger le programme :\n"
                "Traceback (most recent call last):\n"
            ),
            texte,
        )
        self.assertTrue(texte.endswith("ValueError: TAXREF indisponible.\n"), texte)
        self.assertEqual(self.sortie.getvalue(), "")


class FinTraitementTest(unittest.TestCase):
    """Fenêtre affichée à la fin du traitement, selon son issue."""

    def terminer(self, **etat):
        fil_traitement = mock.Mock(
            erreur_traitement=None,
            avertissement_traitement=None,
            annule=False,
            enregistrement_commence=False,
            chemin_sortie="sortie.xlsx",
            remarque_traitement=None,
        )
        fil_traitement.configure_mock(**etat)
        fenetres = {
            nom: mock.Mock()
            for nom in (
                "afficher_erreur",
                "afficher_fin_avec_reserves",
                "afficher_fin",
                "afficher_annulation",
            )
        }
        self.fenetres = fenetres
        self.application = mock.Mock()
        with (
            mock.patch.object(programme, "QApplication", self.application),
            mock.patch.multiple(
                deroulement,
                FenetreAttente=mock.Mock(),
                demander_parametres=mock.Mock(),
                TraitementEnArrierePlan=mock.Mock(return_value=fil_traitement),
                **fenetres,
            ),
            mock.patch.object(deroulement, "journal"),
        ):  # messages du terminal non vérifiés ici
            programme.main([])
            # Fonction appelée par Qt quand le traitement s'arrête.
            fil_traitement.finished.connect.call_args.args[0]()
        return {
            nom: fenetre.call_args.args if fenetre.called else None
            for nom, fenetre in fenetres.items()
        }

    def test_sans_reserve_le_fichier_enregistre_est_confirme(self):
        self.assertEqual(
            self.terminer(),
            {
                "afficher_erreur": None,
                "afficher_fin_avec_reserves": None,
                "afficher_fin": ("sortie.xlsx",),
                "afficher_annulation": None,
            },
        )

    def test_le_programme_ne_se_ferme_pas_avec_sa_derniere_fenetre(self):
        self.terminer()
        self.application.return_value.setQuitOnLastWindowClosed.assert_called_once_with(False)

    def test_avec_reserves(self):
        fenetres = self.terminer(avertissement_traitement="1 nom non rattaché.")
        self.assertEqual(
            fenetres["afficher_fin_avec_reserves"], ("1 nom non rattaché.", "sortie.xlsx")
        )
        self.assertIsNone(fenetres["afficher_fin"])

    def test_remarque_plus_de_500_taxons_transmise(self):
        for avertissement, fenetre in (
            (None, "afficher_fin"),
            ("1 nom non rattaché.", "afficher_fin_avec_reserves"),
        ):
            with self.subTest(fenetre=fenetre):
                self.terminer(
                    avertissement_traitement=avertissement,
                    remarque_traitement="501 taxons ont au moins un statut.",
                )
                self.assertEqual(
                    self.fenetres[fenetre].call_args.kwargs,
                    {"remarque": "501 taxons ont au moins un statut."},
                )

    def texte_de_fin(self, afficher, *args, **kwargs):
        textes = {}
        with mock.patch.object(
            QMessageBox, "exec_", lambda boite: textes.update(detail=boite.informativeText())
        ):
            afficher(*args, **kwargs)
        return textes["detail"]

    def test_texte_de_fin_avec_ou_sans_remarque(self):
        chemin = chemin_a_afficher("C:/Users/Exemple/sortie.xlsx")
        self.assertEqual(
            self.texte_de_fin(afficher_fin, "C:/Users/Exemple/sortie.xlsx"),
            f"Le fichier a été enregistré :\n{chemin}",
        )
        self.assertEqual(
            self.texte_de_fin(
                afficher_fin, "C:/Users/Exemple/sortie.xlsx", remarque="501 taxons."
            ),
            f"Le fichier a été enregistré :\n{chemin}\n\n501 taxons.",
        )
        self.assertEqual(
            self.texte_de_fin(
                afficher_fin_avec_reserves,
                "1 nom non rattaché.",
                "C:/Users/Exemple/sortie.xlsx",
                remarque="501 taxons.",
            ),
            f"Le fichier a été enregistré :\n{chemin}\n\n501 taxons.\n\n"
            "Points à vérifier :\n\n1 nom non rattaché.",
        )

    def test_erreur(self):
        fenetres = self.terminer(erreur_traitement=ValueError("TAXREF indisponible."))
        self.assertEqual(
            fenetres["afficher_erreur"],
            ("Le traitement n'a pas pu être terminé.\n\nTAXREF indisponible.",),
        )
        self.assertIsNone(fenetres["afficher_fin"])

    def test_annulation_pendant_le_traitement(self):
        for commence in (False, True):
            with self.subTest(enregistrement_commence=commence):
                fenetres = self.terminer(annule=True, enregistrement_commence=commence)
                self.assertEqual(fenetres.pop("afficher_annulation"), (commence, "sortie.xlsx"))
                self.assertEqual(set(fenetres.values()), {None})  # aucune autre fenêtre

    def test_annulation_arretee_avant_l_enregistrement(self):
        # Le traitement s'arrête de lui-même au point de contrôle suivant (annulation.py).
        fenetres = self.terminer(
            annule=True, erreur_traitement=TraitementAnnule("annulé pendant le traitement")
        )
        self.assertEqual(fenetres.pop("afficher_annulation"), (False, "sortie.xlsx"))
        self.assertEqual(set(fenetres.values()), {None})

    def test_une_erreur_pendant_l_enregistrement_reste_une_erreur_apres_annuler(self):
        fenetres = self.terminer(
            annule=True, enregistrement_commence=True, erreur_traitement=OSError("Disque plein.")
        )
        self.assertEqual(
            fenetres["afficher_erreur"],
            ("Le traitement n'a pas pu être terminé.\n\nDisque plein.",),
        )
        self.assertIsNone(fenetres["afficher_annulation"])

    def test_chemin_ecrit_comme_dans_l_explorateur_sans_coupure_apres_le_lecteur(self):
        chemin = chemin_a_afficher("C:/Users/Exemple/Études/sortie.xlsx")
        self.assertTrue(chemin.startswith("C:\u2060"))
        # Les « \ » de l'explorateur sous Windows ; ailleurs, le séparateur du système.
        if sys.platform == "win32":
            self.assertEqual(chemin, "C:\u2060\\Users\\Exemple\\Études\\sortie.xlsx")
        # Le caractère ajouté est invisible : seul le gluon de mots s'ajoute au chemin.
        self.assertEqual(
            chemin.replace("\u2060", ""), os.path.normpath("C:/Users/Exemple/Études/sortie.xlsx")
        )


class AnnulationPendantTraitementTest(unittest.TestCase):
    """« Traitement en cours » : « Annuler », la croix et Échap annulent ; la fin normale non.

    Textes de la fenêtre « Traitement annulé ».
    """

    def fenetre_et_annulations(self, geste):
        fenetre = FenetreAttente()
        fenetre.show()
        self.addCleanup(fenetre.deleteLater)
        self.addCleanup(fenetre.hide)  # exécuté en premier
        annulations = mock.Mock()
        fenetre.demande_annulation.connect(annulations)
        geste(fenetre)
        self.fenetre = fenetre
        return annulations.call_count

    def test_les_trois_gestes_annulent_une_fois(self):
        # La fenêtre reste ouverte jusqu'à l'arrêt effectif du traitement ; main.py la
        # ferme ensuite (accept).
        gestes = {
            "bouton Annuler": lambda f: f.bouton_annuler.click(),
            "croix": lambda f: f.close(),
            "Échap": lambda f: QTest.keyClick(f, Qt.Key_Escape),
        }
        for nom, geste in gestes.items():
            with self.subTest(geste=nom):
                self.assertEqual(self.fenetre_et_annulations(geste), 1)
                fenetre = self.fenetre
                self.assertTrue(fenetre.isVisible())
                self.assertEqual(fenetre.texte_etape.text(), "Annulation en cours…")
                self.assertFalse(fenetre.bouton_annuler.isEnabled())
                fenetre.accept()
                self.assertFalse(fenetre.isVisible())

    def test_un_second_geste_n_annule_pas_de_nouveau(self):
        def plusieurs_gestes(fenetre):
            fenetre.bouton_annuler.click()
            fenetre.bouton_annuler.click()  # bouton grisé : sans effet
            fenetre.close()
            QTest.keyClick(fenetre, Qt.Key_Escape)

        self.assertEqual(self.fenetre_et_annulations(plusieurs_gestes), 1)
        self.assertTrue(self.fenetre.isVisible())

    def test_apres_annuler_les_textes_ne_changent_plus(self):
        # Le traitement peut encore envoyer une étape ou un temps restant avant de s'arrêter.
        self.fenetre_et_annulations(lambda f: f.bouton_annuler.click())
        fenetre = self.fenetre
        fenetre.afficher_etape("Calcul des enjeux")
        fenetre.afficher_avancement(60, "Temps restant estimé : environ 1 min")
        self.assertEqual(fenetre.texte_etape.text(), "Annulation en cours…")
        self.assertEqual(
            fenetre.texte_temps_restant.text(),
            "Le traitement s'arrête dès la fin de l'opération en cours.",
        )
        self.assertEqual(fenetre.barre_progression.text(), "60 %")

    def test_la_fin_normale_n_annule_pas(self):
        self.assertEqual(self.fenetre_et_annulations(lambda f: f.accept()), 0)
        self.assertFalse(self.fenetre.isVisible())

    def test_une_barre_avec_l_etape_et_le_temps_restant(self):
        fenetre = FenetreAttente()
        self.assertEqual(fenetre.texte_etape.text(), "Étape : démarrage")
        self.assertEqual(
            fenetre.texte_temps_restant.text(), "Temps restant estimé : pas encore calculé"
        )
        fenetre.afficher_etape("Lecture des statuts dans TAXREF")
        self.assertEqual(fenetre.texte_etape.text(), "Étape : Lecture des statuts dans TAXREF")
        fenetre.afficher_avancement(45.6, "Temps restant estimé : environ 3 min")
        # Entier arrondi à l'inférieur par Qt (jamais 100 % avant la fin), espace insécable.
        self.assertEqual(fenetre.barre_progression.text(), "45\u00a0%")
        self.assertEqual(
            fenetre.texte_temps_restant.text(), "Temps restant estimé : environ 3 min"
        )
        fenetre.afficher_avancement(100, "Temps restant : aucun")
        self.assertEqual(fenetre.barre_progression.text(), "100\u00a0%")
        fenetre.deleteLater()

    # Sous macOS, Qt ignore le titre des boîtes de message, comme le veulent les règles
    # d'Apple : windowTitle() y renvoie une chaîne vide. Le texte reprend l'information.
    TITRE = "" if sys.platform == "darwin" else "Traitement annulé"

    def texte_de_la_fenetre(self, enregistrement_commence=False, raison=None):
        textes = {}

        def exec_(boite):
            textes.update(
                titre=boite.windowTitle(), texte=boite.text(), detail=boite.informativeText()
            )

        with mock.patch.object(QMessageBox, "exec_", exec_):
            if raison is None:
                afficher_annulation(enregistrement_commence, "C:/Users/Exemple/sortie.xlsx")
            else:
                afficher_annulation(raison=raison)
        return textes

    def test_fenetre_annulation_d_une_fenetre_du_debut(self):
        self.assertEqual(
            self.texte_de_la_fenetre(raison="aucun fichier de sortie choisi"),
            {
                "titre": self.TITRE,
                "texte": "Le traitement a été annulé : aucun fichier de sortie choisi.",
                "detail": "Aucun fichier de résultats n'a été écrit.",
            },
        )

    def test_fenetre_annulation_avant_l_enregistrement(self):
        self.assertEqual(
            self.texte_de_la_fenetre(False),
            {
                "titre": self.TITRE,
                "texte": "Le traitement a été annulé.",
                "detail": "Aucun fichier de résultats n'a été écrit.",
            },
        )

    def test_fenetre_annulation_pendant_l_enregistrement(self):
        # L'enregistrement, une fois commencé, va jusqu'au bout : le fichier est complet.
        self.assertEqual(
            self.texte_de_la_fenetre(True),
            {
                "titre": self.TITRE,
                "texte": "L'annulation est arrivée trop tard : le traitement était presque fini.",
                "detail": "Le fichier\n"
                + chemin_a_afficher("C:/Users/Exemple/sortie.xlsx")
                + "\na été enregistré en entier : vous pouvez l'utiliser.",
            },
        )


class LectureFichierTest(unittest.TestCase):
    """Fichier d'entrée illisible ou d'un type non pris en charge : une seule fenêtre."""

    def test_type_non_pris_en_charge_sans_fenetre_en_double(self):
        with (
            mock.patch("vue.messages.afficher_erreur") as fenetre,
            self.assertRaisesRegex(ValueError, r"^Type de fichier non pris en charge \(\.txt\)"),
        ):
            lire_fichier("taxons.txt")
        fenetre.assert_not_called()  # La fenêtre est affichée par le contrôleur.

    def test_fichier_illisible_une_seule_fenetre_avec_le_detail(self):
        with (
            # Chemin écrit avec le séparateur du système (« \ » sous Windows).
            mock.patch.object(
                deroulement,
                "demander_fichier_entree",
                return_value=str(Path("C:/donnees/taxons.txt")),
            ),
            mock.patch.object(deroulement, "afficher_erreur") as fenetre,
            self.assertRaisesRegex(
                TraitementAnnule, "le fichier d'entrée n'a pas pu être lu"
            ) as arret,
        ):
            deroulement.obtenir_donnees_entree()
        # Pas de fenêtre « Traitement annulé » en plus de la fenêtre d'erreur.
        self.assertTrue(arret.exception.deja_signale)
        fenetre.assert_called_once_with(
            "Impossible de lire le fichier « taxons.txt ».\n\nDétail : Type de fichier non pris "
            "en charge (.txt) : choisissez un fichier Excel (.xlsx, .xls) ou CSV (.csv)."
        )


class ColonnesGardeesTest(unittest.TestCase):
    """garder_colonnes : seules la colonne des taxons et les colonnes à recopier restent."""

    TABLEAU = pd.DataFrame(
        {"commune": ["A"], "cd_ref": [2962], "date": ["2026"], "observateur": ["X"]}
    )

    def colonnes(self, colonnes_a_recopier):
        return garder_colonnes(self.TABLEAU, "cd_ref", colonnes_a_recopier).columns.tolist()

    def test_sans_colonne_a_recopier(self):
        self.assertEqual(self.colonnes([]), ["cd_ref"])

    def test_la_colonne_des_taxons_vient_en_premier(self):
        self.assertEqual(self.colonnes(["date", "commune"]), ["cd_ref", "commune", "date"])

    def test_colonne_des_taxons_deja_parmi_les_colonnes_a_recopier(self):
        self.assertEqual(
            self.colonnes(["date", "cd_ref", "commune"]), ["commune", "cd_ref", "date"]
        )

    def test_colonnes_a_recopier_dans_l_ordre_du_fichier(self):
        # La fenêtre de choix les donne dans un ordre qui change d'un lancement à l'autre
        # (ensemble Python) : le résultat suit toujours l'ordre du fichier d'entrée.
        for ordre_recu in (
            ["observateur", "date", "commune"],
            ["date", "commune", "observateur"],
            ["commune", "observateur", "date"],
        ):
            with self.subTest(ordre_recu=ordre_recu):
                self.assertEqual(
                    self.colonnes(ordre_recu), ["cd_ref", "commune", "date", "observateur"]
                )


class LectureCsvTest(unittest.TestCase):
    """Séparateur de colonnes d'un CSV : point-virgule, virgule ou tabulation.

    Les fichiers d'essai sont écrits dans un dossier temporaire.
    """

    def lire(self, texte, encodage="utf-8"):
        with tempfile.TemporaryDirectory() as dossier:
            chemin = os.path.join(dossier, "essai.csv")
            with open(chemin, "w", encoding=encodage, newline="") as fichier:
                fichier.write(texte)
            with self.assertLogs(level="INFO") as journal:
                entree = lire_fichier(chemin)
        # Dernier message noté, qui s'afficherait dans le terminal.
        self.terminal = journal.records[-1].getMessage()
        return entree

    def test_point_virgule_sans_aucune_virgule(self):
        # Cas corrigé : lu avant comme une seule colonne « cd_ref;commune ».
        entree = self.lire("cd_ref;commune\n2962;A\n61098;B\n")
        self.assertEqual(entree.columns.tolist(), ["cd_ref", "commune"])
        self.assertEqual(entree["cd_ref"].tolist(), [2962, 61098])
        self.assertEqual(
            self.terminal, "Fichier CSV : encodage UTF-8, colonnes séparées par : point-virgule."
        )

    def test_point_virgule_avec_des_virgules_dans_les_valeurs(self):
        entree = self.lire(
            "cd_ref;nom;effectif\n2962;Lyrurus tetrix (Linnaeus, 1758);1,5\n"
            "61098;Capra ibex Linnaeus, 1758;2\n"
        )
        self.assertEqual(entree.columns.tolist(), ["cd_ref", "nom", "effectif"])
        self.assertEqual(
            entree["nom"].tolist(),
            ["Lyrurus tetrix (Linnaeus, 1758)", "Capra ibex Linnaeus, 1758"],
        )

    def test_point_virgule_avec_une_virgule_dans_un_titre(self):
        entree = self.lire("Nom, auteur;cd_ref\nCapra ibex L.;61098\nBufo bufo;259\n")
        self.assertEqual(entree.columns.tolist(), ["Nom, auteur", "cd_ref"])

    def test_csv_utf8_d_excel_avec_sa_marque_de_debut(self):
        # « CSV UTF-8 » d'Excel : marque (BOM) au début, invisible dans le titre lu.
        entree = self.lire(
            "cd_ref;nom_vernaculaire\n4117;Merle noir\n351;Grenouille rousse (La)\n",
            encodage="utf-8-sig",
        )
        self.assertEqual(entree.columns.tolist(), ["cd_ref", "nom_vernaculaire"])

    def test_virgule_inchangee(self):
        entree = self.lire('cd_ref,remarque\n2962,"vu;revu"\n61098,vu\n')
        self.assertEqual(entree.columns.tolist(), ["cd_ref", "remarque"])
        self.assertEqual(entree["remarque"].tolist(), ["vu;revu", "vu"])
        self.assertEqual(
            self.terminal, "Fichier CSV : encodage UTF-8, colonnes séparées par : virgule."
        )

    def test_tabulation(self):
        entree = self.lire("cd_ref\tcommune\n2962\tA\n")
        self.assertEqual(entree.columns.tolist(), ["cd_ref", "commune"])
        self.assertEqual(
            self.terminal, "Fichier CSV : encodage UTF-8, colonnes séparées par : tabulation."
        )

    def test_une_seule_colonne(self):
        entree = self.lire("cd_ref\n2962\n61098\n")
        self.assertEqual(entree.columns.tolist(), ["cd_ref"])
        self.assertEqual(
            self.terminal,
            "Fichier CSV : encodage UTF-8, aucun séparateur de "
            "colonnes trouvé : lu comme une seule colonne.",
        )

    def test_encodage_windows_d_excel(self):
        # « CSV (séparateur : point-virgule) » d'Excel : Windows-1252, retours à la ligne
        # Windows ; l'accent n'apparaît qu'après les premières lignes.
        lignes = ["cd_ref;nom_vernaculaire;commune"] + [
            f"{i};Merle noir;Lyon" for i in range(1, 80)
        ]
        texte = "\r\n".join(lignes + ["351;Grenouille rousse (La);Saint-Étienne"]) + "\r\n"
        entree = self.lire(texte, encodage="cp1252")
        self.assertEqual(entree.columns.tolist(), ["cd_ref", "nom_vernaculaire", "commune"])
        self.assertEqual(entree["commune"].iloc[-1], "Saint-Étienne")
        self.assertEqual(
            self.terminal,
            "Fichier CSV : encodage Windows-1252, colonnes séparées par : point-virgule.",
        )

    def test_utf8_avec_accents_reste_lu_en_utf8(self):
        entree = self.lire("cd_ref;commune\n351;Saint-Étienne\n4117;Évian\n")
        self.assertEqual(entree["commune"].tolist(), ["Saint-Étienne", "Évian"])
        self.assertTrue(self.terminal.startswith("Fichier CSV : encodage UTF-8,"))

    def test_encodage_non_reconnu_message_en_clair(self):
        with tempfile.TemporaryDirectory() as dossier:
            chemin = os.path.join(dossier, "essai.csv")
            with open(chemin, "wb") as fichier:
                # 0x81 n'existe ni en UTF-8 seul, ni en Windows-1252.
                fichier.write(b"cd_ref;commune\n351;\x81\n")
            with self.assertRaisesRegex(ValueError, "^Encodage du fichier non reconnu"):
                lire_fichier(chemin)

    def test_lignes_irregulieres_separateur_des_titres(self):
        # Le détecteur ne conclut pas (valeurs manquantes en fin de ligne, nombre de « ; »
        # variable) : le séparateur des titres est retenu.
        entree = self.lire("cd_ref;commune;remarque\n2962\n61098;B;vu\n259;C\n")
        self.assertEqual(entree.columns.tolist(), ["cd_ref", "commune", "remarque"])
        self.assertEqual(len(entree), 3)


class MessageTaxrefTest(unittest.TestCase):
    """Message d'une erreur TAXREF : page web non citée, texte simple cité, attente refusée."""

    def test_service_indisponible_sans_page_web(self):
        erreur = ErreurTaxref(521, "<!DOCTYPE html><html><head><title>521</title></head></html>")
        self.assertEqual(
            str(erreur),
            "TAXREF n'a pas répondu correctement (code HTTP 521). Le "
            "service est peut-être momentanément indisponible : "
            "réessayez plus tard.",
        )

    def test_texte_simple_cite(self):
        erreur = ErreurTaxref(texte_reponse="Le délai d'attente de l'API TAXREF a été dépassé.")
        self.assertEqual(
            str(erreur),
            "TAXREF n'a pas répondu correctement. Le délai d'attente "
            "de l'API TAXREF a été dépassé.",
        )

    def test_attente_trop_longue_avec_la_vraie_limite(self):
        demande = ErreurTaxref(429, "", attente_demandee="120")
        with (
            mock.patch.object(taxref, "attendre") as attente,
            self.assertRaises(ErreurTaxref) as contexte,
        ):
            taxref.attendre_avant_nouvel_essai(1, demande)
        attente.assert_not_called()
        self.assertEqual(
            str(contexte.exception),
            "TAXREF n'a pas répondu correctement (code HTTP 429). TAXREF demande une "
            f"attente supérieure à {taxref.DELAI_MAX_NOUVEL_ESSAI} secondes. Le "
            "traitement est interrompu ; réessayez plus tard.",
        )


if __name__ == "__main__":
    unittest.main()
