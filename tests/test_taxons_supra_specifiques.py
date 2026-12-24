# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne du signalement des taxons de rang supérieur à l'espèce.

Repérage d'après le rang TAXREF, feuille « Taxons supra-spécifiques », « À déterminer »
dans la colonne « Enjeux » et place de la feuille dans le fichier.

Les fiches simulées reprennent les identifiants, noms et rangs réels (TAXREF v18, lus le
11/12/2026), réduites aux champs utilisés ; l'agrégat et le synonyme, signalés, sont
construits pour le test.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

DOSSIER_TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER_TESTS.parent))

import pandas as pd
from openpyxl import load_workbook

from modele import taxons_supra_specifiques as tss
from modele.fichiers import enregistrer_excel


def fiche(cd_nom, nom_html, rang_id, rang, noms_vernaculaires=None, cd_ref=None):
    """Construit une fiche TAXREF (/taxa?taxrefIds=…), champs utilisés seulement."""
    return {
        "id": cd_nom,
        "referenceId": cd_ref or cd_nom,
        "referenceNameHtml": nom_html,
        "rankId": rang_id,
        "rankName": rang,
        "frenchVernacularName": noms_vernaculaires,
    }


FICHES = {
    str(f["id"]): f
    for f in [
        fiche(186338, "Gastropoda Cuvier, 1795", "CL", "Classe", "Gastéropodes"),
        fiche(183822, "Opiliones Sundevall, 1833", "OR", "Ordre", "Opilions, Faucheux, Faucheurs"),
        fiche(185290, "Lycaenidae Leach, 1815", "FM", "Famille", "Lycènes"),
        fiche(608225, "Procridinae Boisduval, 1828", "SBFM", "Sous-Famille"),
        fiche(195005, "<i>Myotis</i> Kaup, 1829", "GN", "Genre"),
        fiche(
            11165,
            "<i>Coccinella septempunctata</i> Linnaeus, 1758",
            "ES",
            "Espèce",
            "Coccinelle à 7 points, Coccinelle, Bête à bon Dieu",
        ),
        fiche(
            251451, "<i>Cicindela campestris campestris</i> Linnaeus, 1758", "SSES", "Sous-Espèce"
        ),
        # Construits pour le test (identifiants fictifs) : un agrégat, et un synonyme de rang
        # « Espèce » dont le taxon de référence est le genre Myotis.
        fiche(999901, "<i>Rubus fruticosus</i> agg.", "AGES", "Agrégat"),
        fiche(999902, "<i>Myotis</i> Kaup, 1829", "ES", "Espèce", cd_ref=195005),
    ]
}


class FauxFiches:
    """Remplace charger_fiches_taxons, en notant les identifiants demandés."""

    def __init__(self):
        """Commence avec une liste vide."""
        self.demandes = []

    def __call__(self, identifiants):
        demandes = list(dict.fromkeys(identifiants))
        self.demandes.append(demandes)
        return {identifiant: FICHES[identifiant] for identifiant in demandes}


class RangsTest(unittest.TestCase):
    """Rangs supra-spécifiques : au-dessus de l'espèce seulement, dans l'ordre de TAXREF."""

    def test_rangs_au_dessus_de_l_espece_seulement(self):
        for rang in ["CL", "OR", "FM", "SBFM", "TR", "GN", "SSGN", "SC", "AGES"]:
            self.assertIn(rang, tss.RANGS_SUPRA_SPECIFIQUES)
        for rang in ["ES", "SSES", "VAR", "FO", "CAR"]:
            self.assertNotIn(rang, tss.RANGS_SUPRA_SPECIFIQUES)
        # Du plus élevé au plus bas, comme dans la liste de TAXREF.
        positions = [
            tss.RANGS_SUPRA_SPECIFIQUES.index(rang)
            for rang in ["KD", "CL", "OR", "FM", "SBFM", "GN", "AGES"]
        ]
        self.assertEqual(positions, sorted(positions))


class ReperageTest(unittest.TestCase):
    """Repérage et feuille « Taxons supra-spécifiques », triée par rang puis par nom."""

    def reperer(self, valeurs):
        faux = FauxFiches()
        with mock.patch.object(tss, "charger_fiches_taxons", faux):
            return tss.reperer_taxons_supra_specifiques(pd.Series(valeurs)), faux

    def test_feuille_triee_par_rang_puis_par_nom(self):
        feuille, faux = self.reperer(
            [11165, "195005", 999901, 185290, None, 195005.0, 251451, 608225, 183822, 186338]
        )
        self.assertEqual(feuille.columns.tolist(), tss.COLONNES)
        self.assertEqual(
            feuille[["CD_REF", "Rang", "Nombre de lignes"]].values.tolist(),
            [
                ["186338", "Classe", 1],
                ["183822", "Ordre", 1],
                ["185290", "Famille", 1],
                ["608225", "Sous-Famille", 1],
                ["195005", "Genre", 2],
                ["999901", "Agrégat", 1],
            ],
        )
        # Nom sans balises HTML, nom vernaculaire de TAXREF, explication sur chaque ligne.
        myotis = feuille.set_index("CD_REF").loc["195005"]
        self.assertEqual(myotis["Nom scientifique"], "Myotis Kaup, 1829")
        self.assertIsNone(myotis["Nom vernaculaire"])
        self.assertEqual(
            feuille.set_index("CD_REF").loc["183822", "Nom vernaculaire"],
            "Opilions, Faucheux, Faucheurs",
        )
        self.assertEqual(set(feuille["Conséquence et vérification"]), {tss.CONSEQUENCE})
        # Une seule lecture des fiches, chaque identifiant une fois (195005 est écrit de
        # deux façons, la valeur vide est ignorée).
        self.assertEqual(len(faux.demandes), 1)
        self.assertEqual(len(faux.demandes[0]), 8)

    def test_rang_du_taxon_de_reference_d_un_synonyme(self):
        feuille, faux = self.reperer(["999902"])
        self.assertEqual(
            feuille[["CD_REF", "Rang", "Nombre de lignes"]].values.tolist(),
            [["195005", "Genre", 1]],
        )
        # La fiche du taxon de référence est lue en plus.
        self.assertEqual(faux.demandes, [["999902"], ["195005"]])

        # Synonyme et CD_REF dans le même fichier : une seule ligne de feuille.
        feuille, faux = self.reperer(["999902", "195005"])
        self.assertEqual(feuille[["CD_REF", "Nombre de lignes"]].values.tolist(), [["195005", 2]])
        self.assertEqual(len(faux.demandes), 1)

    def test_aucun_taxon_supra_specifique(self):
        feuille, _ = self.reperer([11165, 251451])
        self.assertTrue(feuille.empty)
        self.assertEqual(feuille.columns.tolist(), tss.COLONNES)

        # Colonne sans identifiant (noms tous non rattachés) : aucune requête.
        feuille, faux = self.reperer([None, None])
        self.assertTrue(feuille.empty)
        self.assertEqual(faux.demandes, [])


class EnjeuxTest(unittest.TestCase):
    """« À déterminer » dans la colonne « Enjeux », pour un taxon supra-spécifique sans enjeu."""

    FEUILLE = pd.DataFrame({"CD_REF": ["195005"], "Rang": ["Genre"]})

    def test_a_determiner_seulement_pour_un_enjeu_vide_d_un_taxon_supra_specifique(self):
        donnees_reunies = pd.DataFrame(
            {
                "taxon_referenceId": [195005, "195005", "195005", "11165", None],
                "Enjeux": [None, "", "Modéré", None, None],
            }
        )
        resultat = tss.marquer_enjeux_a_determiner(donnees_reunies, self.FEUILLE)
        self.assertEqual(
            resultat["Enjeux"].tolist()[:3], ["À déterminer", "À déterminer", "Modéré"]
        )
        # Espèce sans statut et nom non rattaché : inchangés.
        self.assertTrue(resultat["Enjeux"].iloc[3:].isna().all())
        # Données d'origine intactes.
        self.assertTrue(pd.isna(donnees_reunies["Enjeux"].iloc[0]))

    def test_la_raison_est_ecrite_dans_le_detail(self):
        donnees_reunies = pd.DataFrame(
            {
                "taxon_referenceId": ["195005", "195005", "11165"],
                "Enjeux": [None, "Moyen", None],
                "Détail de l'enjeu": [None, "Protection Régionale : Moyen", None],
            }
        )
        resultat = tss.marquer_enjeux_a_determiner(donnees_reunies, self.FEUILLE)
        self.assertEqual(resultat["Enjeux"].tolist()[:2], ["À déterminer", "Moyen"])
        # Un enjeu déjà calculé garde son détail ; une espèce sans statut reste vide.
        self.assertEqual(
            resultat["Détail de l'enjeu"].tolist()[:2],
            [tss.DETAIL_SUPRA_SPECIFIQUE, "Protection Régionale : Moyen"],
        )
        self.assertTrue(pd.isna(resultat["Détail de l'enjeu"].iloc[2]))
        self.assertTrue(pd.isna(donnees_reunies["Détail de l'enjeu"].iloc[0]))  # intactes

    def test_colonne_des_enjeux_entierement_vide(self):
        donnees_reunies = pd.DataFrame({"taxon_referenceId": ["195005"], "Enjeux": [float("nan")]})
        resultat = tss.marquer_enjeux_a_determiner(donnees_reunies, self.FEUILLE)
        self.assertEqual(resultat["Enjeux"].tolist(), ["À déterminer"])

    def test_rien_a_marquer(self):
        donnees_reunies = pd.DataFrame({"taxon_referenceId": ["195005"], "Enjeux": [None]})
        vide = pd.DataFrame(columns=tss.COLONNES)
        self.assertIs(tss.marquer_enjeux_a_determiner(donnees_reunies, vide), donnees_reunies)
        sans_enjeux = pd.DataFrame({"taxon_referenceId": ["195005"]})
        self.assertIs(tss.marquer_enjeux_a_determiner(sans_enjeux, self.FEUILLE), sans_enjeux)


class ExportTest(unittest.TestCase):
    """Place de la feuille « Taxons supra-spécifiques » dans le fichier Excel."""

    def test_place_de_la_feuille(self):
        statuts = pd.DataFrame({"taxon_referenceId": ["195005"]})
        supra = pd.DataFrame(
            {
                "CD_REF": ["195005"],
                "Rang": ["Genre"],
                "Conséquence et vérification": [tss.CONSEQUENCE],
            }
        )
        noms = pd.DataFrame({"Nom d'entrée": ["Myotis"]})
        controle = pd.DataFrame({"CD_REF": ["2962"], "Problème": ["Exemple"]})
        cas = [
            ({"supra_specifiques": supra}, ["Statuts", tss.NOM_FEUILLE]),
            (
                {"supra_specifiques": supra, "correspondance": noms, "controle": controle},
                ["Statuts", "Correspondance des noms", tss.NOM_FEUILLE, "Contrôle TAXREF"],
            ),
            ({"supra_specifiques": pd.DataFrame(columns=tss.COLONNES)}, ["Statuts"]),
        ]
        with tempfile.TemporaryDirectory() as dossier:
            for numero, (feuilles, attendu) in enumerate(cas):
                chemin = os.path.join(dossier, f"sortie{numero}.xlsx")
                enregistrer_excel(statuts, chemin, 18, **feuilles)
                classeur = load_workbook(chemin)
                self.assertEqual(classeur.sheetnames, attendu)
            feuille = load_workbook(os.path.join(dossier, "sortie0.xlsx"))[tss.NOM_FEUILLE]
            self.assertEqual(feuille["A2"].value, "195005")
            self.assertTrue(feuille["C2"].alignment.wrap_text)


if __name__ == "__main__":
    unittest.main()
