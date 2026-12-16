# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne du rattachement des identifiants du fichier à leur CD_REF.

Synonymes remplacés par leur CD_REF, identifiants absents de TAXREF signalés sans arrêter
le traitement, feuille « Contrôle des identifiants ».

Les réponses simulées reprennent la forme de celles de TAXREF (v18, lues le 14/12/2026) :
un identifiant inconnu est omis de la réponse, sans erreur. 2960 (Tetrao tetrix) est un
synonyme de 2962 (Lyrurus tetrix) ; 65002 n'existe pas dans TAXREF.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

DOSSIER_TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER_TESTS.parent))

import pandas as pd
from openpyxl import load_workbook

from modele import identifiants as ident
from modele import taxref
from modele.fichiers import enregistrer_excel

# CD_REF de chaque identifiant connu du faux TAXREF.
CD_REFS = {"2962": 2962, "2960": 2962, "2852": 2852, "61098": 61098}


class FauxTaxref:
    """Répond comme /taxa?taxrefIds=… : les identifiants inconnus sont omis."""

    def __init__(self, oublies_une_fois=()):
        """oublies_une_fois : identifiants connus, omis de la première réponse."""
        self.oublies = set(oublies_une_fois)
        self.lots = []

    def charger_url(self, url):
        lot = parse_qs(urlsplit(url).query)["taxrefIds"]
        self.lots.append(lot)
        donnes = [i for i in lot if i in CD_REFS and i not in self.oublies]
        self.oublies.clear()
        return {
            "_embedded": {
                "taxa": [
                    {"id": int(i), "referenceId": CD_REFS[i], "frenchVernacularName": None}
                    for i in donnes
                ]
            },
            "page": {
                "size": 100,
                "totalElements": len(donnes),
                "totalPages": 1 if donnes else 0,
                "number": 1,
            },
        }


class RattachementTest(unittest.TestCase):
    """rattacher_identifiants, avec un faux TAXREF."""

    def rattacher(self, valeurs, faux=None, **colonnes):
        """Rattache ces valeurs et renvoie le tableau d'entrée, le résultat et le faux."""
        faux = faux or FauxTaxref()
        tableau = pd.DataFrame({"cd": valeurs, **colonnes})
        with (
            mock.patch.object(taxref, "charger_url", faux.charger_url),
            self.assertLogs("modele.identifiants", level="INFO") as terminal,
        ):
            resultat = ident.rattacher_identifiants(tableau, "cd")
        self.terminal = [message.getMessage() for message in terminal.records]
        return tableau, resultat, faux

    def test_que_des_cd_ref_rien_ne_change(self):
        tableau, (donnees, colonne, feuille, avertissement), faux = self.rattacher(
            [2962, 2852, None, 2962]
        )
        self.assertIs(donnees, tableau)
        self.assertEqual((colonne, feuille, avertissement), ("cd", None, None))
        self.assertEqual(faux.lots, [["2962", "2852"]])  # une seule lecture, sans doublon
        self.assertEqual(
            self.terminal, ["Vérification des identifiants dans TAXREF : 2 identifiants."]
        )

    def test_synonyme_remplace_par_son_cd_ref(self):
        tableau, (donnees, colonne, feuille, avertissement), _ = self.rattacher(
            [2960, 2962, 2960, 2852]
        )
        self.assertEqual(donnees[colonne].tolist(), ["2962", "2962", "2962", "2852"])
        # Les identifiants d'origine restent intacts, dans les deux tableaux.
        self.assertEqual(donnees["cd"].tolist(), [2960, 2962, 2960, 2852])
        self.assertEqual(tableau.columns.tolist(), ["cd"])
        self.assertEqual(feuille.columns.tolist(), ident.COLONNES)
        self.assertEqual(
            feuille.values.tolist(),
            [["2960", "2962", 2, ident.SYNONYME, ident.CONSEQUENCES[ident.SYNONYME]]],
        )
        # Les statuts sont bien ceux du taxon : rien à signaler dans la fenêtre de fin.
        self.assertIsNone(avertissement)
        self.assertEqual(
            self.terminal[1:],
            ["  1 synonyme remplacé par le CD_REF du taxon de référence : 2960 par 2962."],
        )

    def test_identifiant_absent_signale_sans_arret(self):
        _, (donnees, colonne, feuille, avertissement), faux = self.rattacher(
            ["65002", "2960", "2852", "65002"]
        )
        self.assertEqual(donnees[colonne].isna().tolist(), [True, False, False, True])
        self.assertEqual(donnees[colonne].dropna().tolist(), ["2962", "2852"])
        # Les absents d'abord, puis les synonymes.
        self.assertEqual(
            feuille[["Identifiant du fichier", "Nombre de lignes", "Résultat"]].values.tolist(),
            [["65002", 2, ident.ABSENT], ["2960", 1, ident.SYNONYME]],
        )
        self.assertIsNone(feuille["CD_REF"].iloc[0])
        self.assertIn("ne veut pas dire que le taxon n'en a pas", feuille.iloc[0, -1])
        self.assertEqual(
            avertissement,
            "1 identifiant est absent de TAXREF : 65002. Sans statut dans le fichier, ce qui ne "
            "veut pas dire que le taxon n'en a pas. Voir la feuille « Contrôle des "
            "identifiants ».",
        )
        self.assertEqual(faux.lots[1:], [["65002"]])  # demandé une seconde fois

    def test_identifiant_retrouve_a_la_seconde_lecture(self):
        _, (_, colonne, feuille, avertissement), faux = self.rattacher(
            [2962, 2852], faux=FauxTaxref(oublies_une_fois=["2852"])
        )
        self.assertEqual((colonne, feuille, avertissement), ("cd", None, None))
        self.assertEqual(faux.lots, [["2962", "2852"], ["2852"]])

    def test_aucun_identifiant_connu_arrete_le_traitement(self):
        faux = FauxTaxref()
        with (
            mock.patch.object(taxref, "charger_url", faux.charger_url),
            self.assertRaisesRegex(ValueError, r"« cd » n'existe dans TAXREF \(65002, 65003\)"),
        ):
            ident.rattacher_identifiants(pd.DataFrame({"cd": [65003, 65002]}), "cd")

    def test_colonne_vide_ou_identifiant_invalide(self):
        faux = FauxTaxref()
        for valeurs, message in (([None, None], "aucun identifiant"), (["abc"], "abc")):
            with (
                self.subTest(valeurs=valeurs),
                mock.patch.object(taxref, "charger_url", faux.charger_url),
                self.assertRaisesRegex(ValueError, message),
            ):
                ident.rattacher_identifiants(pd.DataFrame({"cd": valeurs}), "cd")
        self.assertEqual(faux.lots, [])  # TAXREF n'est pas interrogé

    def test_colonne_technique_sans_ecraser_une_colonne_existante(self):
        _, (donnees, colonne, _, _), _ = self.rattacher([2960], _cd_ref_rattache=["à garder"])
        self.assertEqual(colonne, "_cd_ref_rattache_")
        self.assertEqual(donnees["_cd_ref_rattache"].tolist(), ["à garder"])

    def test_dix_identifiants_cites_au_plus(self):
        absents = [str(i) for i in range(900001, 900013)]
        _, (_, _, feuille, avertissement), _ = self.rattacher(["2962", *absents])
        self.assertIn("12 identifiants sont absents de TAXREF : 900001, ", avertissement)
        self.assertIn("900010 et 2 autres. ", avertissement)
        self.assertNotIn("900011", avertissement)
        self.assertEqual(feuille["Identifiant du fichier"].tolist(), absents)  # tous


class LectureDesFichesTest(unittest.TestCase):
    """charger_fiches_taxons : un identifiant sans fiche n'est accepté que sur demande."""

    def lire(self, valeurs, **options):
        with mock.patch.object(taxref, "charger_url", FauxTaxref().charger_url):
            return taxref.charger_fiches_taxons(pd.Series(valeurs), **options)

    def test_absent_refuse_par_defaut(self):
        with self.assertRaisesRegex(ValueError, "incomplète ou incohérente"):
            self.lire(["2962", "65002"])

    def test_absent_accepte_sur_demande(self):
        self.assertEqual(
            list(self.lire(["2962", "65002"], absents_permis=True)),
            ["2962"],
        )
        self.assertEqual(self.lire(["65002"], absents_permis=True), {})

    def test_une_reponse_contradictoire_reste_refusee(self):
        # TAXREF annonce deux fiches et n'en donne qu'une : réponse tronquée, et non absence.
        reponse = {
            "_embedded": {"taxa": [{"id": 2962, "referenceId": 2962}]},
            "page": {"size": 100, "totalElements": 2, "totalPages": 1, "number": 1},
        }
        with (
            mock.patch.object(taxref, "charger_url", lambda url: reponse),
            self.assertRaisesRegex(ValueError, "incomplète ou incohérente"),
        ):
            taxref.charger_fiches_taxons(pd.Series(["2962", "2852"]), absents_permis=True)


class FeuilleTest(unittest.TestCase):
    """Place de la feuille « Contrôle des identifiants » dans le fichier Excel."""

    def test_feuille_ecrite_seulement_s_il_y_a_lieu(self):
        feuille = pd.DataFrame(
            [("65002", None, 1, ident.ABSENT, ident.CONSEQUENCES[ident.ABSENT])],
            columns=ident.COLONNES,
        )
        tableau = pd.DataFrame({"taxon_referenceId": ["2962"]})
        with tempfile.TemporaryDirectory() as dossier:
            for identifiants in (feuille, None):
                with self.subTest(avec_feuille=identifiants is not None):
                    chemin = str(Path(dossier) / "resultats.xlsx")
                    enregistrer_excel(tableau, chemin, 18, identifiants=identifiants)
                    classeur = load_workbook(chemin)
                    self.assertEqual(
                        "Contrôle des identifiants" in classeur.sheetnames,
                        identifiants is not None,
                    )
                    if identifiants is not None:
                        lignes = list(classeur["Contrôle des identifiants"].values)
                        self.assertEqual(list(lignes[0]), ident.COLONNES)
                        self.assertEqual(lignes[1][:3], ("65002", None, 1))
                    classeur.close()


if __name__ == "__main__":
    unittest.main()
