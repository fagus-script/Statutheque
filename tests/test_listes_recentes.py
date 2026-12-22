# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne du choix de la liste la plus récente (listes rouges régionales, ZNIEFF).

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

DOSSIER_TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER_TESTS.parent))
sys.path.insert(0, str(DOSSIER_TESTS))

import pandas as pd
from openpyxl import load_workbook

from faux_taxref import FauxTaxref, fabriquer_ligne
from modele import listes_recentes, taxref
from modele.fichiers import enregistrer_excel
from modele.listes_recentes import (
    ECARTEE_ANNEE_INCONNUE,
    ECARTEE_MEME_ANNEE,
    ECARTEE_PLUS_ANCIENNE,
    GARDEE_A_VERIFIER,
)
from modele.types_statuts import TYPES_STATUTS

# Lieux tels que TAXREF les écrit (identifiant, nom, niveau).
ETAT = ("ETATFRA", "France", "État")
METROPOLE = ("TERFXFR", "France métropolitaine", "Territoire")
GRAND_EST = ("INSEER44", "Grand Est", "Région")
ALSACE = ("INSEER42", "Alsace", "Ancienne région")
LORRAINE = ("INSEER41", "Lorraine", "Ancienne région")
CHAMPAGNE = ("INSEER21", "Champagne-Ardenne", "Ancienne région")
MEUSE = ("INSEED55", "Meuse", "Département")
VOSGES = ("INSEED88", "Vosges", "Département")
BOURGOGNE = ("INSEER26", "Bourgogne", "Ancienne région")
COTE_D_OR = ("INSEED21", "Côte-d'Or", "Département")

BROCHET = 67606
# Listes rouges des poissons du Grand Est (2025) et d'Alsace (2014) : identifiants,
# citations et années réels (API TAXREF, 21/12/2026).
POISSONS_GRAND_EST, POISSONS_ALSACE = 458441, 185869


def fiche(identifiant: int, citation: str, annee: str | None) -> dict:
    """Fiche de source au format de /sources/{id} (champs utiles seulement)."""
    return {"id": identifiant, "shortCitation": citation, "year": annee}


FICHES = {
    POISSONS_GRAND_EST: fiche(POISSONS_GRAND_EST, "Manné & Burgun (2025)", "2025"),
    POISSONS_ALSACE: fiche(POISSONS_ALSACE, "Onema <i>et al.</i> (2014)", "2014"),
}


def ligne(cd_ref, code_type, code, lieu, source, titre=None):
    """Ligne de statut ; titre remplace la citation de la source (pour les saisons)."""
    resultat = fabriquer_ligne(cd_ref, code_type, code, lieu=lieu, source=source)
    if titre is not None:
        resultat["source"] = titre
    return resultat


def statuts_de(lignes: list[dict]) -> pd.DataFrame:
    """Met des lignes de l'API sous la forme des statuts triés par région."""
    return taxref.filtrer_types_statuts(pd.json_normalize(lignes, sep="_"), TYPES_STATUTS)


class ListesRecentesTest(unittest.TestCase):
    """garder_listes_recentes : un seul niveau par taxon, type et saison."""

    def setUp(self):
        attente = mock.patch.object(taxref, "attendre")  # pas d'attente réelle
        attente.start()
        self.addCleanup(attente.stop)

    def lancer(self, lignes, fiches=None, colonnes_absentes=(), classes=None):
        """Lance garder_listes_recentes ; colonnes_absentes : champs que TAXREF omettrait.

        classes : la classe TAXREF de chaque CD_REF (colonne taxon_className, comme après
        ajouter_classe_des_taxons) ; sans elle, la colonne manque.
        """
        self.faux = FauxTaxref([], sources=FICHES if fiches is None else fiches)
        statuts = statuts_de(lignes).drop(columns=list(colonnes_absentes))
        if classes is not None:
            statuts["taxon_className"] = statuts["taxon_referenceId"].map(classes)
        with (
            mock.patch.object(taxref, "charger_url", self.faux),
            mock.patch.object(listes_recentes.journal, "info") as terminal,
        ):
            resultat = listes_recentes.garder_listes_recentes(statuts)
        self.affichage = [appel.args[0] for appel in terminal.call_args_list]
        return resultat

    @staticmethod
    def gardes_par_lieu(gardes):
        """Couples (CD_REF, lieu, valeur) des statuts gardés, triés."""
        return sorted(
            zip(gardes["taxon_referenceId"], gardes["locationName"], gardes["statusCode"])
        )

    def test_la_liste_plus_ancienne_d_une_ancienne_region_est_ecartee(self):
        gardes, controle, reserve = self.lancer(
            [
                ligne(BROCHET, "LRR", "NT", GRAND_EST, POISSONS_GRAND_EST),
                ligne(BROCHET, "LRR", "VU", ALSACE, POISSONS_ALSACE),
            ]
        )

        self.assertEqual(self.gardes_par_lieu(gardes), [(BROCHET, "Grand Est", "NT")])
        self.assertIsNone(reserve)
        self.assertEqual(
            controle.to_dict("records"),
            [
                {
                    "CD_REF": BROCHET,
                    "Nom scientifique": f"Taxon {BROCHET}",
                    "Type de statut": "Liste rouge régionale",
                    "Constat": ECARTEE_PLUS_ANCIENNE,
                    "Liste concernée": "Onema et al. (2014), source 185869",
                    "Année": 2014,
                    "Niveau": "Ancienne région",
                    "Lieu": "Alsace",
                    "Valeur": "VU",
                    "Liste retenue ou plus récente": "Manné & Burgun (2025), source 458441",
                    "Niveau de cette liste": "Région actuelle",
                    "Lieu de cette liste": "Grand Est",
                }
            ],
        )
        self.assertEqual(
            self.affichage,
            [
                (
                    "Liste rouge régionale, liste la plus récente : 1 ligne écartée, 0 taxon "
                    "gardant une liste plus ancienne (à vérifier). Détail dans la feuille "
                    "« Listes régionales »."
                )
            ],
        )

    def test_une_liste_d_ancienne_region_plus_recente_l_emporte(self):
        fiches = {1: fiche(1, "Grand Est (2017)", "2017"), 2: fiche(2, "Champagne (2019)", "2019")}
        gardes, controle, _ = self.lancer(
            [ligne(5, "LRR", "LC", GRAND_EST, 1), ligne(5, "LRR", "EN", CHAMPAGNE, 2)], fiches
        )

        self.assertEqual(self.gardes_par_lieu(gardes), [(5, "Champagne-Ardenne", "EN")])
        self.assertEqual(controle.loc[0, "Niveau"], "Région actuelle")
        self.assertEqual(controle.loc[0, "Niveau de cette liste"], "Ancienne région")

    def test_un_taxon_absent_de_la_liste_recente_garde_l_ancienne(self):
        gardes, controle, reserve = self.lancer(
            [
                ligne(BROCHET, "LRR", "NT", GRAND_EST, POISSONS_GRAND_EST),
                ligne(BROCHET, "LRR", "VU", ALSACE, POISSONS_ALSACE),
                ligne(2, "LRR", "NA", ALSACE, POISSONS_ALSACE),
            ]
        )

        self.assertEqual(
            self.gardes_par_lieu(gardes), [(2, "Alsace", "NA"), (BROCHET, "Grand Est", "NT")]
        )
        a_verifier = controle[controle["Constat"] == GARDEE_A_VERIFIER]
        self.assertEqual(list(a_verifier["CD_REF"]), [2])
        self.assertEqual(
            a_verifier.iloc[0]["Liste retenue ou plus récente"],
            "Manné & Burgun (2025), source 458441",
        )
        self.assertIn("1 taxon gardant une liste plus ancienne", self.affichage[0])
        # Réserve de la fenêtre de fin.
        self.assertEqual(
            reserve,
            "1 taxon garde une liste rouge régionale ou une liste ZNIEFF plus ancienne : la "
            "liste plus récente d'un autre niveau, sur les mêmes espèces, ne le cite pas. À "
            "vérifier dans la feuille « Listes régionales ».",
        )

    def test_une_ligne_sans_identifiant_de_source_a_une_annee_inconnue(self):
        gardes, controle, reserve = self.lancer(
            [
                ligne(BROCHET, "LRR", "NT", GRAND_EST, None),
                ligne(BROCHET, "LRR", "VU", ALSACE, POISSONS_ALSACE),
            ]
        )

        # Le niveau est préféré à l'année, et la réserve le dit.
        self.assertEqual(self.gardes_par_lieu(gardes), [(BROCHET, "Grand Est", "NT")])
        self.assertEqual(list(controle["Constat"]), [ECARTEE_ANNEE_INCONNUE])
        self.assertEqual(controle.loc[0, "Liste retenue ou plus récente"], "Source inconnue")
        self.assertTrue(
            reserve.startswith(
                "1 ligne de statut n'a pas d'identifiant de source dans TAXREF. Pour les listes "
                "rouges régionales"
            )
        )

    def test_sans_champs_de_source_le_traitement_continue(self):
        gardes, controle, reserve = self.lancer(
            [
                ligne(BROCHET, "LRR", "NT", GRAND_EST, POISSONS_GRAND_EST),
                ligne(BROCHET, "LRR", "VU", ALSACE, POISSONS_ALSACE),
            ],
            colonnes_absentes=("sourceId", "source"),
        )

        self.assertEqual(self.gardes_par_lieu(gardes), [(BROCHET, "Grand Est", "NT")])
        self.assertEqual(list(controle["Constat"]), [ECARTEE_ANNEE_INCONNUE])
        self.assertTrue(reserve.startswith("2 lignes de statut n'ont pas d'identifiant"))
        self.assertEqual(self.faux.adresses, [])

    def test_une_liste_recente_d_autres_especes_ne_signale_pas_le_taxon(self):
        # Liste fictive des mammifères d'Alsace (2014) : la liste des poissons du Grand Est
        # (2025) n'a aucun taxon en commun avec elle, elle ne dit rien du taxon 20.
        fiches = FICHES | {10: fiche(10, "Mammifères d'Alsace (2014)", "2014")}
        gardes, controle, _ = self.lancer(
            [
                ligne(BROCHET, "LRR", "NT", GRAND_EST, POISSONS_GRAND_EST),
                ligne(BROCHET, "LRR", "VU", ALSACE, POISSONS_ALSACE),
                ligne(20, "LRR", "EN", ALSACE, 10),
            ],
            fiches,
        )

        self.assertEqual(
            self.gardes_par_lieu(gardes), [(20, "Alsace", "EN"), (BROCHET, "Grand Est", "NT")]
        )
        self.assertEqual(list(controle["Constat"]), [ECARTEE_PLUS_ANCIENNE])
        self.assertIn("0 taxon gardant une liste plus ancienne", self.affichage[0])

    def test_le_signalement_cite_la_liste_recente_des_memes_especes(self):
        # Listes fictives des mammifères d'Alsace (2014) et du Grand Est (2020), qui ont le
        # taxon 21 en commun. La liste des poissons du Grand Est (2025), plus récente mais
        # sur d'autres espèces, ne compte pas.
        fiches = FICHES | {
            10: fiche(10, "Mammifères d'Alsace (2014)", "2014"),
            11: fiche(11, "Mammifères du Grand Est (2020)", "2020"),
        }
        gardes, controle, _ = self.lancer(
            [
                ligne(BROCHET, "LRR", "NT", GRAND_EST, POISSONS_GRAND_EST),
                ligne(20, "LRR", "EN", ALSACE, 10),
                ligne(21, "LRR", "VU", ALSACE, 10),
                ligne(21, "LRR", "NT", GRAND_EST, 11),
            ],
            fiches,
        )

        self.assertEqual(
            self.gardes_par_lieu(gardes),
            [(20, "Alsace", "EN"), (21, "Grand Est", "NT"), (BROCHET, "Grand Est", "NT")],
        )
        a_verifier = controle[controle["Constat"] == GARDEE_A_VERIFIER]
        self.assertEqual(list(a_verifier["CD_REF"]), [20])
        self.assertEqual(
            a_verifier.iloc[0]["Liste retenue ou plus récente"],
            "Mammifères du Grand Est (2020), source 11",
        )

    def test_a_annee_egale_la_region_actuelle_est_preferee(self):
        fiches = {1: fiche(1, "Grand Est (2020)", "2020"), 2: fiche(2, "Alsace (2020)", "2020")}
        gardes, controle, reserve = self.lancer(
            [ligne(5, "LRR", "LC", GRAND_EST, 1), ligne(5, "LRR", "VU", ALSACE, 2)], fiches
        )

        self.assertEqual(self.gardes_par_lieu(gardes), [(5, "Grand Est", "LC")])
        self.assertEqual(list(controle["Constat"]), [ECARTEE_MEME_ANNEE])
        self.assertIsNone(reserve)

    def test_une_annee_inconnue_donne_la_preference_au_niveau_et_une_reserve(self):
        # La fiche de la liste du Grand Est est introuvable (erreur 404).
        fiches = {POISSONS_ALSACE: FICHES[POISSONS_ALSACE]}
        gardes, controle, reserve = self.lancer(
            [
                ligne(BROCHET, "LRR", "NT", GRAND_EST, POISSONS_GRAND_EST),
                ligne(BROCHET, "LRR", "VU", ALSACE, POISSONS_ALSACE),
            ],
            fiches,
        )

        self.assertEqual(self.gardes_par_lieu(gardes), [(BROCHET, "Grand Est", "NT")])
        self.assertEqual(list(controle["Constat"]), [ECARTEE_ANNEE_INCONNUE])
        self.assertEqual(controle.loc[0, "Liste retenue ou plus récente"], "Source 458441")
        self.assertTrue(reserve.startswith("L'année de 1 document source n'a pas pu être lue"))

    def test_un_departement_plus_ancien_est_ecarte_et_nomme_comme_departement(self):
        fiches = {1: fiche(1, "Côte-d'Or (2010)", "2010"), 2: fiche(2, "Bourgogne (2015)", "2015")}
        gardes, controle, _ = self.lancer(
            [ligne(7, "ZDET", "true", COTE_D_OR, 1), ligne(7, "ZDET", "true", BOURGOGNE, 2)],
            fiches,
        )

        self.assertEqual(self.gardes_par_lieu(gardes), [(7, "Bourgogne", "true")])
        rangee = controle.iloc[0]
        self.assertEqual(rangee["Type de statut"], "ZNIEFF Déterminantes")
        self.assertEqual((rangee["Niveau"], rangee["Lieu"]), ("Département", "Côte-d'Or"))
        self.assertEqual(rangee["Valeur"], "Déterminante")
        self.assertEqual(rangee["Niveau de cette liste"], "Ancienne région")

    def test_a_annee_egale_l_ancienne_region_passe_avant_le_departement(self):
        fiches = {1: fiche(1, "Côte-d'Or (2015)", "2015"), 2: fiche(2, "Bourgogne (2015)", "2015")}
        gardes, controle, _ = self.lancer(
            [ligne(7, "ZDET", "true", COTE_D_OR, 1), ligne(7, "ZDET", "true", BOURGOGNE, 2)],
            fiches,
        )

        self.assertEqual(self.gardes_par_lieu(gardes), [(7, "Bourgogne", "true")])
        self.assertEqual(list(controle["Niveau"]), ["Département"])

    def test_des_saisons_differentes_ne_se_comparent_pas(self):
        fiches = {
            1: fiche(1, "Grand Est nicheurs (2024)", "2024"),
            2: fiche(2, "Alsace nicheurs (2014)", "2014"),
        }
        gardes, controle, _ = self.lancer(
            [
                ligne(
                    9, "LRR", "NT", GRAND_EST, 1, "Liste rouge des oiseaux nicheurs du Grand Est"
                ),
                ligne(9, "LRR", "VU", ALSACE, 2, "Liste rouge des oiseaux nicheurs d'Alsace"),
                ligne(9, "LRR", "NA", ALSACE, 3, "Liste rouge des oiseaux hivernants d'Alsace"),
            ],
            fiches,
        )

        # La liste des hivernants d'Alsace n'a pas d'équivalent au Grand Est : gardée, et
        # sa fiche n'est pas lue.
        self.assertEqual(
            self.gardes_par_lieu(gardes), [(9, "Alsace", "NA"), (9, "Grand Est", "NT")]
        )
        self.assertEqual(list(controle["Lieu"]), ["Alsace"])
        self.assertNotIn("https://taxref.mnhn.fr/api/sources/3", self.faux.adresses)

    def test_la_saison_ne_compte_que_pour_un_oiseau(self):
        # Listes fictives, sur le modèle de la liste réelle des oiseaux nicheurs et
        # mammifères d'Auvergne-Rhône-Alpes (2024) : vertébrés du Grand Est (2024),
        # mammifères d'Alsace (2014) et oiseaux hivernants d'Alsace (2014). Le taxon 30 est
        # un mammifère, le taxon 9 un oiseau.
        fiches = {
            12: fiche(12, "Vertébrés du Grand Est (2024)", "2024"),
            10: fiche(10, "Mammifères d'Alsace (2014)", "2014"),
            3: fiche(3, "Oiseaux hivernants d'Alsace (2014)", "2014"),
        }
        vertebres = "<em>Liste rouge des vertébrés (oiseaux nicheurs et mammifères)</em>"
        lignes = [
            ligne(30, "LRR", "LC", GRAND_EST, 12, vertebres),
            ligne(30, "LRR", "VU", ALSACE, 10, "<em>Liste rouge des mammifères d'Alsace</em>"),
            ligne(9, "LRR", "NT", GRAND_EST, 12, vertebres),
            ligne(9, "LRR", "NA", ALSACE, 3, "<em>Liste rouge des oiseaux hivernants</em>"),
        ]

        gardes, controle, _ = self.lancer(lignes, fiches, classes={30: "Mammalia", 9: "Aves"})
        # Pour le mammifère, la liste des vertébrés n'est pas une liste de nicheurs : elle
        # est comparée à celle des mammifères d'Alsace, plus ancienne. Pour l'oiseau, les
        # nicheurs et les hivernants ne se comparent pas.
        self.assertEqual(
            self.gardes_par_lieu(gardes),
            [(9, "Alsace", "NA"), (9, "Grand Est", "NT"), (30, "Grand Est", "LC")],
        )
        self.assertEqual(
            list(zip(controle["CD_REF"], controle["Lieu"], controle["Constat"])),
            [(30, "Alsace", ECARTEE_PLUS_ANCIENNE)],
        )

        # Sans la classe, la liste des vertébrés compte comme une liste de nicheurs, aussi
        # pour le mammifère : rien n'est comparé.
        gardes, controle, _ = self.lancer(lignes, fiches)
        self.assertEqual(len(gardes), 4)
        self.assertIsNone(controle)

    def test_plusieurs_listes_d_un_meme_niveau_restent_sans_lecture_de_fiche(self):
        gardes, controle, reserve = self.lancer(
            [ligne(5, "LRR", "VU", GRAND_EST, 1), ligne(5, "LRR", "EN", GRAND_EST, 2)]
        )

        self.assertEqual(len(gardes), 2)
        self.assertIsNone(controle)
        self.assertIsNone(reserve)
        self.assertEqual(self.faux.adresses, [])

    def test_les_textes_reglementaires_ne_changent_pas(self):
        # Les deux protections nationales réelles du brochet (arrêtés de 1988 et 2008),
        # à deux niveaux, et une protection régionale de Lorraine.
        lignes = [
            ligne(BROCHET, "PN", "NP1", METROPOLE, 716),
            ligne(BROCHET, "PN", "NP2", ETAT, 434721),
            ligne(BROCHET, "PR", "RV41", LORRAINE, 668),
        ]
        gardes, controle, reserve = self.lancer(lignes)

        self.assertEqual(len(gardes), 3)
        self.assertIsNone(controle)
        self.assertIsNone(reserve)
        self.assertEqual(self.faux.adresses, [])
        self.assertEqual(self.affichage, [])

    def test_une_liste_recente_qui_cite_le_taxon_ne_le_signale_pas(self):
        # Le taxon 4 est cité par la liste du Grand Est (2015), écartée pour lui parce que
        # celle des Vosges (2020) est plus récente. Cette liste du Grand Est, gardée pour
        # le taxon 5, est plus récente que celle de la Meuse (2010) : la liste de la Meuse
        # du taxon 4 n'est pas « à vérifier », car la liste du Grand Est le cite. Le
        # taxon 5, absent de la liste des Vosges (2020), l'est.
        fiches = {
            1: fiche(1, "Meuse (2010)", "2010"),
            2: fiche(2, "Vosges (2020)", "2020"),
            3: fiche(3, "Grand Est (2015)", "2015"),
        }
        gardes, controle, _ = self.lancer(
            [
                ligne(4, "ZDET", "true", MEUSE, 1),
                ligne(4, "ZDET", "true", VOSGES, 2),
                ligne(4, "ZDET", "true", GRAND_EST, 3),
                ligne(5, "ZDET", "true", GRAND_EST, 3),
            ],
            fiches,
        )

        self.assertEqual(
            self.gardes_par_lieu(gardes),
            [(4, "Meuse", "true"), (4, "Vosges", "true"), (5, "Grand Est", "true")],
        )
        self.assertEqual(
            list(zip(controle["CD_REF"], controle["Constat"])),
            [(4, ECARTEE_PLUS_ANCIENNE), (5, GARDEE_A_VERIFIER)],
        )
        self.assertEqual(controle.loc[0, "Lieu de cette liste"], "Meuse ; Vosges")
        self.assertEqual(controle.loc[1, "Lieu de cette liste"], "Vosges")

    def test_sans_liste_concernee_rien_ne_change(self):
        lignes = [ligne(5, "LRN", "LC", METROPOLE, 1)]
        gardes, controle, reserve = self.lancer(lignes)

        pd.testing.assert_frame_equal(gardes, statuts_de(lignes).reset_index(drop=True))
        self.assertIsNone(controle)
        self.assertIsNone(reserve)


class ClasseDesTaxonsTest(unittest.TestCase):
    """ajouter_classe_des_taxons : la classe des seuls taxons d'une liste à saison."""

    def ajouter(self, lignes, classes):
        """Lance ajouter_classe_des_taxons avec un faux TAXREF qui connaît ces classes."""
        self.faux = FauxTaxref([], classes=classes)
        statuts = statuts_de(lignes)
        with (
            mock.patch.object(taxref, "charger_url", self.faux),
            mock.patch.object(taxref, "attendre"),
        ):
            resultat = listes_recentes.ajouter_classe_des_taxons(statuts)
        self.assertNotIn("taxon_className", statuts.columns)  # tableau reçu intact
        return resultat

    def identifiants_lus(self):
        """Identifiants demandés à chaque lecture de fiches, triés."""
        return [
            sorted(int(i) for i in parse_qs(urlsplit(adresse).query)["taxrefIds"])
            for adresse in self.faux.adresses
        ]

    def test_seuls_les_taxons_d_une_liste_a_saison_sont_lus(self):
        nicheurs = "<em>Liste rouge des oiseaux nicheurs</em>"
        vertebres = "<em>Liste rouge des vertébrés (oiseaux nicheurs et mammifères)</em>"
        resultat = self.ajouter(
            [
                ligne(9, "LRR", "NT", GRAND_EST, 1, nicheurs),
                ligne(9, "ZDET", "true", ALSACE, 5),  # même taxon : sa classe aussi
                ligne(30, "LRR", "LC", GRAND_EST, 12, vertebres),
                ligne(BROCHET, "LRR", "VU", ALSACE, POISSONS_ALSACE),  # pas de saison
                ligne(40, "LRN", "LC", METROPOLE, 7, nicheurs),  # liste nationale
                ligne(41, "LRR", "LC", GRAND_EST, 1, nicheurs),  # fiche sans classe
                ligne(42, "LRR", "LC", GRAND_EST, 1, nicheurs),  # pas de fiche
            ],
            classes={9: "Aves", 30: "Mammalia", 40: "Aves", 41: None},
        )

        self.assertEqual(
            list(zip(resultat["taxon_referenceId"], resultat["taxon_className"])),
            [
                (9, "Aves"),
                (9, "Aves"),
                (30, "Mammalia"),
                (BROCHET, None),
                (40, None),
                (41, None),
                (42, None),
            ],
        )
        # Une seule requête, pour les taxons d'une liste régionale à saison.
        self.assertEqual(self.identifiants_lus(), [[9, 30, 41, 42]])

    def test_sans_liste_a_saison_aucune_fiche_n_est_lue(self):
        resultat = self.ajouter([ligne(BROCHET, "LRR", "VU", ALSACE, POISSONS_ALSACE)], classes={})

        self.assertEqual(resultat["taxon_className"].tolist(), [None])
        self.assertEqual(self.faux.adresses, [])


class FeuilleListesRegionalesTest(unittest.TestCase):
    """La feuille « Listes régionales » dans le fichier Excel."""

    def test_place_de_la_feuille(self):
        statuts = pd.DataFrame({"taxon_referenceId": ["67606"]})
        listes = pd.DataFrame([dict.fromkeys(listes_recentes.COLONNES_CONTROLE, "x")])
        supra = pd.DataFrame({"CD_REF": ["195005"], "Rang": ["Genre"]})
        controle = pd.DataFrame({"CD_REF": ["2962"], "Problème": ["Exemple"]})
        cas = [
            ({"listes_regionales": listes}, ["Statuts", "Listes régionales"]),
            (
                {"listes_regionales": listes, "supra_specifiques": supra, "controle": controle},
                ["Statuts", "Taxons supra-spécifiques", "Listes régionales", "Contrôle TAXREF"],
            ),
            ({"listes_regionales": None}, ["Statuts"]),
        ]
        with tempfile.TemporaryDirectory() as dossier:
            for numero, (feuilles, attendu) in enumerate(cas):
                chemin = os.path.join(dossier, f"sortie{numero}.xlsx")
                enregistrer_excel(statuts, chemin, 18, **feuilles)
                self.assertEqual(load_workbook(chemin).sheetnames, attendu)


class OutilsTest(unittest.TestCase):
    """Saisons, années et citations."""

    def test_saisons_reperees_dans_le_titre(self):
        detecter = listes_recentes.detecter_saisons
        self.assertEqual(detecter("Liste rouge des Oiseaux hivernants du Grand Est"), "hivernants")
        self.assertEqual(detecter("Oiseaux nicheurs et migrateurs"), "de passage, nicheurs")
        self.assertEqual(detecter("Liste rouge des Poissons d&rsquo;eau douce"), "")
        self.assertEqual(detecter(None), "")

    def test_seul_le_titre_en_italique_est_lu(self):
        # Citations réelles (TAXREF, 21/12/2026), abrégées : l'éditeur « Bretagne Grands
        # Migrateurs » ne fait pas de la liste des poissons une liste d'oiseaux de passage.
        detecter = listes_recentes.detecter_saisons
        poissons = (
            "Anonyme. 2015. <em>Liste rouge régionale &amp; Responsabilité biologique "
            "régionale Poissons d'eau douce de Bretagne</em>. Bretagne Environnement, "
            "Bretagne Vivante, Onema, Bretagne Grands Migrateurs."
        )
        hivernants = (
            "Buchel, E., Mionnet, A. &amp; Muller, Y. 2024. <em>Liste rouge des Oiseaux "
            "hivernants du Grand Est</em>. Collection « Les Listes rouges »."
        )
        self.assertEqual(detecter(poissons), "")
        self.assertEqual(detecter(hivernants), "hivernants")

    def test_la_saison_d_une_ligne_ne_vaut_que_pour_un_oiseau(self):
        vertebres = "<em>Liste rouge des vertébrés (oiseaux nicheurs et mammifères)</em>"
        lignes = pd.DataFrame(
            {"source": [vertebres] * 3, "taxon_className": ["Aves", "Mammalia", None]},
            index=[5, 6, 7],
        )
        saisons = listes_recentes.saisons_des_lignes
        # Le reptile n'a pas de classe dans TAXREF : pas de saison non plus.
        self.assertEqual(saisons(lignes).to_dict(), {5: "nicheurs", 6: "", 7: ""})
        # Sans la colonne de classe, la saison du titre est gardée.
        self.assertEqual(
            saisons(lignes.drop(columns="taxon_className")).tolist(), ["nicheurs"] * 3
        )
        # Sans citation, pas de saison.
        self.assertEqual(saisons(lignes.drop(columns="source")).tolist(), ["", "", ""])

    def test_annee_lue_dans_la_fiche(self):
        annee = listes_recentes.annee_de_la_fiche
        self.assertEqual(annee({"year": "2014"}), 2014)
        self.assertIsNone(annee({"year": None}))
        self.assertIsNone(annee({"year": "s.d."}))
        self.assertIsNone(annee(None))

    def test_citation_sans_balises(self):
        citer = listes_recentes.citer_source
        self.assertEqual(
            citer("185869", FICHES[POISSONS_ALSACE]), "Onema et al. (2014), source 185869"
        )
        self.assertEqual(citer("12", None), "Source 12")
        self.assertEqual(citer(None, None), "Source inconnue")


if __name__ == "__main__":
    unittest.main()
