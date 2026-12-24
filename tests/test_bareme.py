# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne du barème des enjeux, lu dans un fichier à part.

Les tests utilisent un barème fictif (faux_bareme.py). Un seul lit le vrai fichier, s'il est
présent dans le dossier du programme, pour vérifier qu'il peut être utilisé.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Fenêtres Qt sans affichage à l'écran (importées par le contrôleur).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

DOSSIER_TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER_TESTS.parent))

from controleur.traitement import TraitementEnArrierePlan
from faux_bareme import (
    BAREME_FICTIF,
    BAREME_FICTIF_OUTRE_MER,
    contenu_fictif,
    contenu_fictif_avec_outre_mer,
)
from modele import bareme
from modele.enjeux import (
    DETAIL_SANS_GROUPE,
    DETAIL_SANS_STATUT,
    determiner_enjeu,
    determiner_enjeu_et_detail,
)

LRN = "Liste rouge nationale"
# Classification d'un oiseau et d'un champignon, comme la donne synonymes_et_classification.
OISEAU = {"regne": "Animalia", "classe": "Aves", "ordre": None, "groupe": "Oiseaux"}
CHAMPIGNON = {"regne": "Fungi", "classe": None}


class LectureDuBaremeTest(unittest.TestCase):
    """bareme.lire_bareme : fichier absent, correct ou inutilisable."""

    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.chemin = Path(dossier.name) / "bareme_enjeux.json"

    def ecrire(self, contenu, encodage="utf-8"):
        texte = contenu if isinstance(contenu, str) else json.dumps(contenu, ensure_ascii=False)
        self.chemin.write_text(texte, encoding=encodage)

    def verifier_refus(self, extrait):
        """Le barème est refusé, avec ce détail, le nom du fichier et ce qu'il faut faire."""
        with self.assertRaises(ValueError) as contexte:
            bareme.lire_bareme(self.chemin)
        message = str(contexte.exception)
        for texte in (extrait, str(self.chemin), "retirez-le pour lancer"):
            self.assertIn(texte, message)

    def test_sans_fichier_pas_de_bareme(self):
        self.assertIsNone(bareme.lire_bareme(self.chemin))

    def test_un_fichier_correct_est_lu(self):
        # utf-8-sig : enregistré avec la marque invisible de certains éditeurs.
        for encodage in ("utf-8", "utf-8-sig"):
            with self.subTest(encodage):
                self.ecrire(contenu_fictif(), encodage)
                lu = bareme.lire_bareme(self.chemin)
                self.assertEqual(lu, BAREME_FICTIF)
        self.assertEqual(lu.niveaux, {"À déterminer": 0, "Bas": 1, "Moyen": 2, "Haut": 3})
        self.assertEqual(lu.groupes[0].niveaux_listes_rouges, {"VU": 3, "NT": 2, "LC": 1})
        # Sans « niveau_maximal », pas de fourchette (None).
        self.assertEqual(
            lu.groupes[0].annexes_ou_articles[0], ("Directive Oiseaux", ["Annexe I"], 2, None)
        )
        self.assertEqual(lu.groupes[1].annexes_ou_articles, [])  # rubrique facultative

    def test_une_fourchette_est_lue(self):
        contenu = contenu_fictif()
        contenu["groupes"][0]["annexes_ou_articles"][1]["niveau_maximal"] = "Haut"
        contenu["groupes"][1]["colonnes_renseignees"][0].update(
            niveau="Bas", niveau_maximal="Moyen"
        )
        self.ecrire(contenu)
        lu = bareme.lire_bareme(self.chemin)
        self.assertEqual(
            lu.groupes[0].annexes_ou_articles[1], ("Protection Nationale", ["Article 3"], 1, 3)
        )
        self.assertEqual(
            lu.groupes[1].colonnes_renseignees,
            [(["Protection Nationale", "Protection Régionale"], 1, 2)],
        )

    def test_une_erreur_d_ecriture_donne_sa_ligne(self):
        self.ecrire('{\n  "niveaux": ["Bas"]\n  "groupes": []\n}')
        self.verifier_refus("ligne 3")

    def test_un_fichier_vide_ou_mal_encode_est_refuse(self):
        self.ecrire("")
        self.verifier_refus("ligne 1")
        self.ecrire('{"niveaux": ["Modéré"]}', "cp1252")
        self.verifier_refus("UTF-8")

    def test_une_categorie_ecrite_deux_fois_est_refusee(self):
        texte = json.dumps(contenu_fictif(), ensure_ascii=False)
        self.ecrire(texte.replace('"VU": "Haut"', '"VU": "Haut", "VU": "Bas"'))
        self.verifier_refus("« VU » est écrit deux fois")

    def test_chaque_faute_est_expliquee(self):
        def niveau_inconnu(contenu):
            contenu["groupes"][0]["listes_rouges"]["niveaux"]["VU"] = "Trop haut"

        def colonne_inconnue(contenu):
            contenu["groupes"][0]["listes_rouges"]["colonnes"][2] = f"{LRN} - Nicheurs"

        def colonne_de_regle_inconnue(contenu):
            contenu["groupes"][1]["colonnes_renseignees"][0]["colonnes"] = ["Protection"]

        def rubrique_manquante(contenu):
            del contenu["groupes"][1]["listes_rouges"]

        def rubrique_mal_ecrite(contenu):
            contenu["groupes"][0]["annexes"] = contenu["groupes"][0].pop("annexes_ou_articles")

        def champ_inconnu(contenu):
            contenu["groupes"][0]["champ"] = "famille"

        def niveau_en_double(contenu):
            contenu["niveaux"].append("Bas")

        def valeurs_sans_crochets(contenu):
            contenu["groupes"][0]["valeurs"] = "Aves"

        def sans_groupe(contenu):
            contenu["groupes"] = []

        def niveau_maximal_inconnu(contenu):
            contenu["groupes"][0]["annexes_ou_articles"][1]["niveau_maximal"] = "Très haut"

        def fourchette_a_l_envers(contenu):
            contenu["groupes"][0]["annexes_ou_articles"][0]["niveau_maximal"] = "Bas"

        def fourchette_vide(contenu):
            contenu["groupes"][1]["colonnes_renseignees"][0]["niveau_maximal"] = "Haut"

        def niveau_maximal_mal_ecrit(contenu):
            contenu["groupes"][0]["annexes_ou_articles"][1]["niveau_max"] = "Haut"

        cas = {
            niveau_inconnu: "groupe n° 1 (Aves) : niveau inconnu « Trop haut »",
            colonne_inconnue: "colonne inconnue « Liste rouge nationale - Nicheurs »",
            colonne_de_regle_inconnue: "groupe n° 2 (Plantae, Fungi) : colonne inconnue",
            rubrique_manquante: "groupe n° 2 : il manque « listes_rouges »",
            rubrique_mal_ecrite: "groupe n° 1 : rubrique inconnue « annexes »",
            champ_inconnu: "« champ » doit être l'un de regne, classe, ordre, groupe",
            niveau_en_double: "chaque niveau doit être différent",
            valeurs_sans_crochets: "une liste entre crochets est attendue",
            sans_groupe: "« groupes » : une liste",
            niveau_maximal_inconnu: "groupe n° 1 (Aves) : niveau inconnu « Très haut »",
            fourchette_a_l_envers: (
                "groupe n° 1 (Aves) : « niveau_maximal » (« Bas ») doit être plus haut que "
                "« niveau » (« Moyen »)"
            ),
            fourchette_vide: "« niveau_maximal » (« Haut ») doit être plus haut",
            niveau_maximal_mal_ecrit: (
                "groupe n° 1 (Aves), « annexes_ou_articles » : rubrique inconnue « niveau_max »"
            ),
        }
        for abimer, extrait in cas.items():
            with self.subTest(abimer.__name__):
                contenu = contenu_fictif()
                abimer(contenu)
                self.ecrire(contenu)
                self.verifier_refus(extrait)

    def test_un_contenu_qui_n_est_pas_un_bareme_est_refuse(self):
        self.ecrire("[1, 2]")
        self.verifier_refus("entre accolades")

    def test_les_regles_d_outre_mer_sont_lues(self):
        self.ecrire(contenu_fictif_avec_outre_mer())
        lu = bareme.lire_bareme(self.chemin)
        self.assertEqual(lu, BAREME_FICTIF_OUTRE_MER)
        self.assertEqual(lu.groupes, BAREME_FICTIF.groupes)  # métropole inchangée
        self.assertEqual(list(lu.outre_mer), ["La Réunion", "Saint-Barthélemy"])
        reunion = lu.outre_mer["La Réunion"][0]
        self.assertEqual(reunion.niveaux_listes_rouges, {"VU": 3, "LC": 1})
        self.assertEqual(reunion.colonnes_renseignees, [(["Protection départementale"], 2, None)])
        # Saint-Barthélemy n'a pas de colonne de liste rouge : la rubrique y est facultative.
        self.assertEqual(lu.outre_mer["Saint-Barthélemy"][0].colonnes_listes_rouges, [])

    def test_un_bareme_sans_outre_mer_reste_valable(self):
        self.assertEqual(BAREME_FICTIF.outre_mer, {})

    def test_des_regles_d_outre_mer_seules_suffisent(self):
        contenu = contenu_fictif_avec_outre_mer()
        del contenu["groupes"]
        self.ecrire(contenu)
        lu = bareme.lire_bareme(self.chemin)
        self.assertEqual(lu.groupes, [])
        self.assertEqual(lu.outre_mer, BAREME_FICTIF_OUTRE_MER.outre_mer)

    def test_protection_com_permise_la_ou_elle_existe(self):
        contenu = contenu_fictif_avec_outre_mer()
        contenu["outre_mer"]["Polynésie française"] = {
            "groupes": [
                {
                    "champ": "regne",
                    "valeurs": ["Plantae"],
                    "listes_rouges": {"colonnes": [LRN], "niveaux": {"EN": "Haut"}},
                    "colonnes_renseignees": [{"colonnes": ["Protection COM"], "niveau": "Moyen"}],
                }
            ]
        }
        self.ecrire(contenu)
        self.assertIn("Polynésie française", bareme.lire_bareme(self.chemin).outre_mer)

    def test_chaque_faute_outre_mer_est_expliquee(self):
        def reunion(contenu):
            return contenu["outre_mer"]["La Réunion"]["groupes"][0]

        def ni_groupes_ni_outre_mer(contenu):
            del contenu["groupes"], contenu["outre_mer"]

        def outre_mer_sans_territoire(contenu):
            contenu["outre_mer"] = {"commentaire": "Rien pour l'instant."}

        def territoire_mal_ecrit(contenu):
            contenu["outre_mer"]["Réunion"] = contenu["outre_mer"].pop("La Réunion")

        def colonne_de_metropole(contenu):
            reunion(contenu)["listes_rouges"]["colonnes"] = ["Liste rouge régionale"]

        def territoire_sans_groupes(contenu):
            del contenu["outre_mer"]["La Réunion"]["groupes"]

        def liste_rouge_oubliee(contenu):
            del reunion(contenu)["listes_rouges"]

        def groupe_sans_regle(contenu):
            del contenu["outre_mer"]["Saint-Barthélemy"]["groupes"][0]["colonnes_renseignees"]

        def protection_com_en_metropole(contenu):
            contenu["groupes"][1]["colonnes_renseignees"][0]["colonnes"] = ["Protection COM"]

        cas = {
            ni_groupes_ni_outre_mer: "il manque « groupes » (règles de métropole) ou « outre",
            outre_mer_sans_territoire: "« outre_mer » : les règles d'au moins un territoire",
            territoire_mal_ecrit: "territoire inconnu « Réunion ». Territoires possibles",
            colonne_de_metropole: (
                "La Réunion, groupe n° 1 (Aves) : colonne inconnue « Liste rouge régionale ». "
                f"Colonnes possibles : {LRN},"
            ),
            territoire_sans_groupes: "« outre_mer », La Réunion : il manque « groupes »",
            liste_rouge_oubliee: "La Réunion, groupe n° 1 : il manque « listes_rouges »",
            groupe_sans_regle: "Saint-Barthélemy, groupe n° 1 (Plantae) : aucune règle",
            protection_com_en_metropole: (
                "groupe n° 2 (Plantae, Fungi) : colonne inconnue « Protection COM »"
            ),
        }
        for abimer, extrait in cas.items():
            with self.subTest(abimer.__name__):
                contenu = contenu_fictif_avec_outre_mer()
                abimer(contenu)
                self.ecrire(contenu)
                self.verifier_refus(extrait)


class EmplacementDuBaremeTest(unittest.TestCase):
    """Où le fichier est cherché, et ce que le programme en dit."""

    def test_a_cote_de_main_ou_de_l_executable(self):
        self.assertEqual(
            bareme.chemin_bareme(), DOSSIER_TESTS.parent.resolve() / "bareme_enjeux.json"
        )
        with tempfile.TemporaryDirectory() as dossier:
            executable = Path(dossier).resolve() / "Statuthèque.exe"
            with (
                mock.patch.object(sys, "frozen", True, create=True),
                mock.patch.object(sys, "executable", str(executable)),
            ):
                self.assertEqual(
                    bareme.chemin_bareme(), executable.with_name("bareme_enjeux.json")
                )

    def test_git_ignore_le_fichier(self):
        # Un barème propre à une entreprise ne doit pas partir dans un dépôt public.
        lignes = (DOSSIER_TESTS.parent / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(bareme.NOM_FICHIER, lignes)

    def test_les_colonnes_de_saison_sont_celles_du_tableau(self):
        saisons = {f"{LRN} - {mot}" for mot in TraitementEnArrierePlan.mots_cles}
        self.assertEqual({c for c in bareme.COLONNES if c.startswith(f"{LRN} - ")}, saisons)

    @unittest.skipUnless(bareme.chemin_bareme().exists(), "pas de fichier de barème ici")
    def test_le_bareme_present_peut_etre_utilise(self):
        self.assertIsNotNone(bareme.lire_bareme())


class ReglesDuBaremeTest(unittest.TestCase):
    """enjeux.determiner_enjeu applique les règles du barème fictif."""

    def verifier(self, attendu, **statuts):
        """Compare l'enjeu d'un oiseau, ou du taxon décrit, à celui attendu."""
        ligne = {"regne": "Animalia", "classe": "Aves", "ordre": None, "groupe": "Oiseaux"}
        ligne.update(statuts)
        self.assertEqual(determiner_enjeu(ligne, BAREME_FICTIF), attendu)

    def test_le_plus_haut_niveau_l_emporte(self):
        self.verifier("Moyen", **{LRN: "LC", "Directive Oiseaux": "Annexe I"})
        self.verifier("Haut", **{LRN: "LC", f"{LRN} - Nicheur": "VU"})

    def test_une_case_a_plusieurs_categories(self):
        # La plus haute pourrait dépasser le niveau certain : à déterminer.
        self.verifier("À déterminer", **{LRN: "LC; NT"})
        self.verifier("Haut", **{LRN: "LC; NT", "Liste rouge régionale": "VU"})
        # Catégorie absente du barème : l'ambiguïté ne peut pas être bornée.
        self.verifier("À déterminer", **{LRN: "LC; DD", "Liste rouge régionale": "VU"})

    def test_categorie_precedee_d_une_saison_ou_d_un_departement(self):
        # Cases de liste rouge régionale (tableau_statuts.formater_listes_rouges_regionales) :
        # la catégorie suit le dernier « : » ; l'enjeu est celui de la case sans étiquette.
        lrr = "Liste rouge régionale"
        self.verifier("Haut", **{lrr: "hivernants : VU"})
        self.verifier("Haut", **{lrr: "Cher : VU"})
        oiseau = {"regne": "Animalia", "classe": "Aves", "ordre": None, "groupe": "Oiseaux"}
        for avec, sans in [
            ("hivernants : NA; nicheurs : NT", "NA; NT"),
            ("de passage : LC", "LC"),
        ]:
            with self.subTest(avec):
                self.assertEqual(
                    determiner_enjeu(oiseau | {lrr: avec}, BAREME_FICTIF),
                    determiner_enjeu(oiseau | {lrr: sans}, BAREME_FICTIF),
                )

    def test_annexes_et_articles(self):
        self.verifier("Moyen", **{"Directive Oiseaux": "Annexe I/2"})  # subdivision
        self.verifier("À déterminer", **{"Directive Oiseaux": "Annexe II"})
        self.verifier("Bas", **{"Protection Nationale": "Corse : Article 3; Article 5"})

    def test_colonne_remplie_quel_que_soit_son_contenu(self):
        plante = {"regne": "Fungi", "classe": None}
        self.verifier("Haut", **plante, **{"Protection Régionale": "Article 1"})
        self.verifier("À déterminer", **plante, **{"Protection Régionale": " "})

    def test_sans_statut_lu_ou_sans_groupe_reconnu(self):
        self.verifier("À déterminer", **{LRN: "DD"})
        self.verifier("À déterminer", classe="Mammalia", **{LRN: "VU"})
        self.verifier("À déterminer", classe=float("nan"), **{LRN: "VU"})


class DetailDeLEnjeuTest(unittest.TestCase):
    """enjeux.determiner_enjeu_et_detail : l'enjeu et le niveau proposé par chaque statut."""

    def calculer(self, statuts, bareme_utilise=BAREME_FICTIF, taxon=None):
        """Renvoie l'enjeu et le détail d'un oiseau, ou du taxon décrit."""
        return determiner_enjeu_et_detail((taxon or OISEAU) | statuts, bareme_utilise)

    @staticmethod
    def avec_fourchettes():
        """Renvoie le barème fictif, avec deux fourchettes.

        De « Bas » à « Haut » pour la protection nationale des oiseaux, de « Bas » à
        « Moyen » pour les protections des plantes et des champignons.
        """
        contenu = contenu_fictif()
        contenu["groupes"][0]["annexes_ou_articles"][1]["niveau_maximal"] = "Haut"
        contenu["groupes"][1]["colonnes_renseignees"][0].update(
            niveau="Bas", niveau_maximal="Moyen"
        )
        return bareme.interpreter_bareme(contenu)

    def test_du_plus_haut_niveau_au_plus_bas(self):
        statuts = {
            LRN: "LC",
            "Directive Oiseaux": "Annexe I",
            "Protection Nationale": "Article 3",
        }
        # À niveau égal (« Bas »), l'ordre des règles du barème : listes rouges d'abord.
        self.assertEqual(
            self.calculer(statuts),
            (
                "Moyen",
                (
                    "Directive Oiseaux (Annexe I) : Moyen | Liste rouge nationale (LC) : Bas | "
                    "Protection Nationale (Article 3) : Bas"
                ),
            ),
        )

    def test_une_fourchette_donne_son_minimum_a_l_enjeu(self):
        fourchettes = self.avec_fourchettes()
        protection = {"Protection Nationale": "Article 3"}
        self.assertEqual(
            self.calculer(protection, fourchettes),
            ("Bas", "Protection Nationale (Article 3) : de « Bas » à « Haut »"),
        )
        # Une liste rouge plus haute que le minimum l'emporte, et passe devant.
        self.assertEqual(
            self.calculer(protection | {LRN: "NT"}, fourchettes),
            (
                "Moyen",
                (
                    "Liste rouge nationale (NT) : Moyen | "
                    "Protection Nationale (Article 3) : de « Bas » à « Haut »"
                ),
            ),
        )
        # Fourchette d'une règle « colonnes_renseignees » : les colonnes remplies sont citées.
        protections = {"Protection Nationale": "Article 1", "Protection Régionale": "Article 4"}
        self.assertEqual(
            self.calculer(protections, fourchettes, CHAMPIGNON),
            ("Bas", "Protection Nationale, Protection Régionale : de « Bas » à « Moyen »"),
        )

    def test_annexes_articles_et_colonnes_citees(self):
        # Subdivision (« Annexe I/2 ») et préfixe géographique : le texte du barème est cité.
        statuts = {"Directive Oiseaux": "Annexe I/2", "Protection Nationale": "Corse : Article 3"}
        self.assertEqual(
            self.calculer(statuts)[1],
            "Directive Oiseaux (Annexe I) : Moyen | Protection Nationale (Article 3) : Bas",
        )
        # Une colonne remplie d'un espace n'est pas citée.
        statuts = {"Protection Régionale": "Article 1", "Protection Nationale": " "}
        self.assertEqual(
            self.calculer(statuts, taxon=CHAMPIGNON), ("Haut", "Protection Régionale : Haut")
        )

    def test_case_a_plusieurs_categories(self):
        lrr = {"Liste rouge régionale": "hivernants : LC; nicheurs : NT"}
        texte_lrr = (
            "Liste rouge régionale (hivernants : LC; nicheurs : NT) : Bas ou Moyen selon la "
            "catégorie"
        )
        # Classée d'après sa plus haute catégorie : avant un statut plus bas, après un plus
        # haut.
        self.assertEqual(
            self.calculer(lrr | {"Protection Nationale": "Article 3"}),
            ("À déterminer", f"{texte_lrr} | Protection Nationale (Article 3) : Bas"),
        )
        self.assertEqual(
            self.calculer(lrr | {LRN: "VU"}),
            ("Haut", f"Liste rouge nationale (VU) : Haut | {texte_lrr}"),
        )

    def test_categorie_absente_du_bareme(self):
        self.assertEqual(
            self.calculer({LRN: "DD"}),
            ("À déterminer", "Liste rouge nationale (DD) : pas de niveau, DD absent du barème"),
        )
        # Classée en dernier ; elle rend l'enjeu « À déterminer » dans une case à plusieurs
        # catégories.
        self.assertEqual(
            self.calculer({LRN: "LC; DD; NE", "Liste rouge régionale": "VU"}),
            (
                "À déterminer",
                (
                    "Liste rouge régionale (VU) : Haut | Liste rouge nationale (LC; DD; NE) : "
                    "pas de niveau, DD, NE absents du barème"
                ),
            ),
        )

    def test_raison_d_un_enjeu_a_determiner_sans_statut_examine(self):
        mammifere = OISEAU | {"classe": "Mammalia"}
        self.assertEqual(
            self.calculer({LRN: "VU"}, taxon=mammifere), ("À déterminer", DETAIL_SANS_GROUPE)
        )
        # Annexe que le barème ne cite pas.
        self.assertEqual(
            self.calculer({"Directive Oiseaux": "Annexe II"}), ("À déterminer", DETAIL_SANS_STATUT)
        )

    def test_determiner_enjeu_donne_le_meme_enjeu(self):
        statuts = {LRN: "LC", "Directive Oiseaux": "Annexe I"}
        self.assertEqual(
            determiner_enjeu(OISEAU | statuts, BAREME_FICTIF), self.calculer(statuts)[0]
        )


class ReglesDuLieuTest(unittest.TestCase):
    """Bareme.pour_le_lieu : les règles de la région ou du territoire choisi."""

    def test_metropole_et_territoire(self):
        metropole = BAREME_FICTIF_OUTRE_MER.pour_le_lieu("Rhône-Alpes")
        self.assertEqual(metropole.groupes, BAREME_FICTIF.groupes)
        self.assertEqual(metropole.outre_mer, {})
        reunion = BAREME_FICTIF_OUTRE_MER.pour_le_lieu("La Réunion")
        self.assertEqual(reunion.groupes, BAREME_FICTIF_OUTRE_MER.outre_mer["La Réunion"])
        self.assertEqual(reunion.niveaux, BAREME_FICTIF.niveaux)  # niveaux communs

    def test_un_lieu_sans_regles_n_a_pas_de_bareme(self):
        self.assertIsNone(BAREME_FICTIF.pour_le_lieu("La Réunion"))  # barème sans outre-mer
        self.assertIsNone(BAREME_FICTIF_OUTRE_MER.pour_le_lieu("Guadeloupe"))
        sans_metropole = bareme.Bareme(
            BAREME_FICTIF.niveaux, [], BAREME_FICTIF_OUTRE_MER.outre_mer
        )
        self.assertIsNone(sans_metropole.pour_le_lieu("Rhône-Alpes"))

    def test_seules_les_regles_du_territoire_s_appliquent(self):
        reunion = BAREME_FICTIF_OUTRE_MER.pour_le_lieu("La Réunion")
        oiseau = {"regne": "Animalia", "classe": "Aves", "ordre": None, "groupe": "Oiseaux"}
        self.assertEqual(determiner_enjeu(oiseau | {LRN: "VU"}, reunion), "Haut")
        protege = oiseau | {"Protection départementale": "Article 1"}
        self.assertEqual(determiner_enjeu(protege, reunion), "Moyen")
        # La règle de métropole sur la directive Oiseaux n'est pas lue à La Réunion.
        annexe_i = oiseau | {"Directive Oiseaux": "Annexe I"}
        self.assertEqual(determiner_enjeu(annexe_i, reunion), "À déterminer")
        self.assertEqual(determiner_enjeu(annexe_i, BAREME_FICTIF), "Moyen")


if __name__ == "__main__":
    unittest.main()
