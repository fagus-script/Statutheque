# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne de la collecte des statuts TAXREF.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

DOSSIER_TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER_TESTS.parent))
sys.path.insert(0, str(DOSSIER_TESTS))

import pandas as pd

from faux_taxref import FauxTaxref, cle_fusion, fabriquer_ligne, type_de
from modele import annulation, taxref
from modele.erreurs import ErreurTaxref, TraitementAnnule
from modele.fichiers import AVERTISSEMENT_SYNONYMES, enregistrer_excel, feuille_informations
from modele.tableau_statuts import contenu_case_statut
from modele.textes import quantite
from modele.types_statuts import (
    CONVENTION_BERNE,
    CONVENTION_BONN,
    DETERMINANT_ZNIEFF,
    LISTE_ROUGE_EUROPEENNE,
    LISTE_ROUGE_NATIONALE,
    PROTECTION_NATIONALE,
    REGLEMENTATION,
    REGLEMENTATION_SANS_OBJET,
    TYPES_STATUTS,
)
from modele.version import VERSION

ETAT = ("ETATFRA", "France", "État")
AURA = ("INSEER84", "Auvergne-Rhône-Alpes", "Région")
SAVOIE = ("INSEED73", "Savoie", "Département")
ISERE = ("INSEED38", "Isère", "Département")
GUADELOUPE = ("TER971", "Guadeloupe", "Territoire")
EUROPE = ("EUROPE", "Europe", None)
PINSON, FAUCON, SANS_STATUT = 4564, 2669, 183822


def jeu_de_donnees(
    nb_autres: int = 30, fusion_lrn: bool = True, fusion_bern: bool = True
) -> list[dict]:
    """Renvoie des lignes « vraies » de la base, sur le modèle de cas réels."""
    L = fabriquer_ligne
    pinson = {"nom": "Fringilla coelebs"}
    faucon = {"nom": "Falco tinnunculus"}
    lignes = [
        L(PINSON, "LRN", "LC", "Nicheur", source=165208, **pinson),
        L(PINSON, "LRN", "NA", "d - Hivernant", source=31343, **pinson),
        L(PINSON, "PN", "NO3", None, lieu=ETAT, source=600, **pinson),
        L(PINSON, "LRR", "LC", None, lieu=AURA, source=900, **pinson),
        L(FAUCON, "LRN", "NT", "pr. A2b - Nicheur", source=165208, **faucon),
        L(FAUCON, "LRN", "NA", "d - Hivernant", source=31343, **faucon),
        L(FAUCON, "LRN", "NA", "Visiteur occasionnel", lieu=GUADELOUPE, source=367849, **faucon),
        L(
            FAUCON,
            "ZDET",
            "true",
            "Continentale - Massif central : Déterminante",
            lieu=SAVOIE,
            source=319830,
            **faucon,
        ),
        L(
            FAUCON,
            "ZDET",
            "true",
            "Continentale - Plaine rhodanienne : Déterminante",
            lieu=SAVOIE,
            source=319830,
            **faucon,
        ),
    ]
    if fusion_lrn:
        # Même taxon, type, territoire, source et code que « d - Hivernant ».
        lignes += [
            L(PINSON, "LRN", "NA", "d - Visiteur", source=31343, **pinson),
            L(FAUCON, "LRN", "NA", "d - Visiteur", source=31343, **faucon),
        ]
    for rang in range(nb_autres):
        cd_ref = 100000 + rang
        lignes += [
            L(cd_ref, "LRN", "LC", None, source=200),
            L(cd_ref, "ZDET", "true", None, lieu=ISERE, source=319830),
        ]
    if fusion_bern:
        # Fusion sur un type que le programme ne demande pas.
        lignes += [
            L(100000, "BERN", "IBE2", "a", lieu=EUROPE, source=700),
            L(100000, "BERN", "IBE2", "b", lieu=EUROPE, source=700),
        ]
    return lignes


def identifiants(lignes: list[dict]) -> list[int]:
    """Renvoie les CD_REF des lignes, triés, suivis d'un CD_REF sans aucun statut."""
    return sorted({ligne["taxon"]["referenceId"] for ligne in lignes}) + [SANS_STATUT]


class FauxSignal:
    """Remplace l'avancement : garde les pourcentages reçus."""

    def __init__(self):
        """Commence avec une liste vide."""
        self.valeurs = []

    def emit(self, valeur):
        self.valeurs.append(valeur)


class CollecteTaxrefTest(unittest.TestCase):
    """charger_statuts sur un faux TAXREF : lignes fusionnées, écarts signalés, terminal."""

    def lancer(self, lignes, types_statuts=TYPES_STATUTS, **options):
        faux = FauxTaxref(lignes, noms={SANS_STATUT: "Opilions"}, **options)
        signal = FauxSignal()
        entree = pd.DataFrame({"cd_ref": identifiants(lignes)})
        with (
            mock.patch.object(taxref, "charger_url", faux),
            self.assertLogs(level="INFO") as journal,
        ):
            resultat, controle, avertissement = taxref.charger_statuts(
                entree, "cd_ref", types_statuts, signal
            )
        # Texte qui aurait été écrit dans le terminal, un message par ligne.
        self.affichage = [message.getMessage() for message in journal.records]
        return resultat, controle, avertissement, faux, signal

    def test_les_lignes_fusionnees_par_taxref_sont_toutes_recuperees(self):
        lignes = jeu_de_donnees()
        resultat, controle, avertissement, faux, signal = self.lancer(lignes)

        # Le premier passage reproduit bien le défaut de l'API : des taxons ont dû
        # être relus avec d'autres tailles de page.
        tailles = {recherche["size"][0] for recherche in faux.recherches()}
        self.assertTrue(tailles - {str(taxref.TAILLE_PAGE_MAX)})

        # Tout a été vérifié : ni feuille de contrôle, ni avertissement.
        self.assertIsNone(controle)
        self.assertIsNone(avertissement)

        demandes = {statut.code_type for statut in TYPES_STATUTS}
        champs = [
            "taxon_id",
            "statusTypeId",
            "locationId",
            "sourceId",
            "statusCode",
            "statusRemarks",
        ]
        attendues = sorted(
            (
                ligne["taxon"]["id"],
                type_de(ligne),
                ligne["locationId"],
                ligne["sourceId"],
                ligne["statusCode"],
                ligne["statusRemarks"],
            )
            for ligne in lignes
            if type_de(ligne) in demandes
        )
        recues = sorted(
            tuple(None if pd.isna(v) else v for v in ligne)
            for ligne in resultat[champs].itertuples(index=False)
        )
        self.assertEqual(recues, attendues)
        saisons = set(
            resultat.loc[
                (resultat["taxon_id"] == PINSON) & (resultat["statusTypeId"] == "LRN"),
                "statusRemarks",
            ]
        )
        self.assertEqual(saisons, {"Nicheur", "d - Hivernant", "d - Visiteur"})
        self.assertEqual(signal.valeurs[-1], 100)
        self.assertEqual(signal.valeurs, sorted(signal.valeurs))

    def test_un_type_sans_ligne_repond_404_sans_arreter_le_traitement(self):
        resultat, controle, avertissement, faux, _ = self.lancer(jeu_de_donnees())
        # TAXREF a bien été interrogé sur ce type ; sa réponse 404 vaut « aucune ligne ».
        self.assertIn(["REGLLUTTE"], [r.get("statusTypeId") for r in faux.recherches()])
        self.assertNotIn("REGLLUTTE", set(resultat["statusTypeId"]))
        self.assertIsNone(controle)
        self.assertIsNone(avertissement)

    def test_une_fusion_irrecuperable_est_signalee_et_le_fichier_reste_exporte(self):
        lignes = jeu_de_donnees()
        tenace = next(
            ligne
            for ligne in lignes
            if ligne["taxon"]["id"] == PINSON and ligne["statusRemarks"] == "d - Visiteur"
        )
        resultat, controle, avertissement, _, _ = self.lancer(
            lignes, fusions_tenaces={cle_fusion(tenace)}
        )

        self.assertIsNotNone(avertissement)
        self.assertIn("4564 (Fringilla coelebs) : Liste rouge nationale", avertissement)
        # Une seule ligne dans la feuille : le CD_REF concerné, son problème expliqué.
        self.assertEqual(len(controle), 1)
        detail = controle.iloc[0]
        self.assertEqual(detail["CD_REF"], "4564")
        self.assertEqual(detail["Nom scientifique"], "Fringilla coelebs")
        self.assertEqual(detail["Type de statut"], LISTE_ROUGE_NATIONALE.nom)
        self.assertIn("annonce 3 lignes mais n'en renvoie que 2", detail["Problème"])
        self.assertEqual(detail["Conséquence et vérification"], taxref.CONSEQUENCE_FUSION)
        # Les codes restent tous présents : seule une remarque manque.
        codes = set(
            resultat.loc[
                (resultat["taxon_id"] == PINSON) & (resultat["statusTypeId"] == "LRN"),
                "statusCode",
            ]
        )
        self.assertEqual(codes, {"LC", "NA"})

    def test_un_ecart_sur_un_type_non_demande_ne_declenche_aucune_relecture(self):
        lignes = jeu_de_donnees(fusion_lrn=False)
        types = [PROTECTION_NATIONALE, LISTE_ROUGE_NATIONALE]
        _, _controle, avertissement, faux, _ = self.lancer(lignes, types_statuts=types)

        self.assertIsNone(avertissement)
        recherches = faux.recherches()
        # Recherche générale incomplète (à cause de BERN), puis un contrôle par type demandé.
        self.assertEqual(len(recherches), 3)
        self.assertNotIn(["BERN"], [r.get("statusTypeId") for r in recherches])

    def test_une_contradiction_de_taxref_est_signalee_sans_arret(self):
        lignes = jeu_de_donnees()
        _, controle, avertissement, _, _ = self.lancer(lignes, types_toujours_vides={"LRN"})
        self.assertIsNotNone(avertissement)
        # TAXREF n'annonce aucune ligne LRN pour le lot, alors qu'il en a renvoyé :
        # chaque CD_REF du lot est signalé, avec l'explication du contrôle groupé.
        self.assertEqual(set(controle["Type de statut"]), {LISTE_ROUGE_NATIONALE.nom})
        self.assertEqual(
            sorted(controle["CD_REF"], key=int), [str(i) for i in sorted(identifiants(lignes))]
        )
        self.assertTrue(controle["Problème"].str.startswith("Vérification groupée").all())
        self.assertIn("alors qu'il en annonce 0", controle["Problème"].iloc[0])
        self.assertTrue(
            (controle["Conséquence et vérification"] == taxref.CONSEQUENCE_CONTRADICTION).all()
        )

    def test_le_terminal_raconte_la_collecte_en_clair(self):
        lignes = jeu_de_donnees()
        self.lancer(lignes)
        demandes = {statut.code_type for statut in TYPES_STATUTS}
        recus = sum(type_de(ligne) in demandes for ligne in lignes)
        self.assertEqual(
            self.affichage,
            [
                "Lecture des statuts dans TAXREF : 33 identifiants, en 1 paquet.",
                (
                    f"  Paquet 1 sur 1 (33 identifiants) : {recus} statuts reçus pour les types "
                    "recherchés, aucun manquant."
                ),
                (
                    "  Aucun statut des types recherchés dans TAXREF, quelle que soit la région, "
                    "pour 1 identifiant : 183822."
                ),
                (
                    "  Parmi eux, 1 identifiant n'a aucun statut, quel qu'en soit le type "
                    "(existence dans TAXREF vérifiée)."
                ),
            ],
        )

    def test_un_probleme_restant_est_annonce_dans_le_terminal(self):
        lignes = jeu_de_donnees()
        tenace = next(
            ligne
            for ligne in lignes
            if ligne["taxon"]["id"] == PINSON and ligne["statusRemarks"] == "d - Visiteur"
        )
        self.lancer(lignes, fusions_tenaces={cle_fusion(tenace)})
        self.assertTrue(
            self.affichage[1].endswith(
                ", vérification incomplète pour : Liste rouge nationale (voir la feuille "
                "« Contrôle TAXREF »)."
            )
        )
        self.assertEqual(
            self.affichage[2],
            "  Attention : pour 1 identifiant, TAXREF n'a pas permis de vérifier "
            "que tous les statuts ont été reçus. Détail dans la feuille "
            "« Contrôle TAXREF » du fichier.",
        )

    def test_la_localisation_des_ecarts_reste_economique(self):
        # 64 taxons dont un seul présente une fusion.
        lignes = [
            ligne
            for ligne in jeu_de_donnees(nb_autres=62, fusion_bern=False)
            if ligne["taxon"]["id"] != FAUCON
        ]
        _, _, avertissement, faux, _ = self.lancer(lignes)
        self.assertIsNone(avertissement)
        self.assertLess(len(faux.recherches()), 40)


class QuantiteTest(unittest.TestCase):
    """quantite : un nombre suivi du mot accordé."""

    def test_nombre_suivi_du_mot_accorde(self):
        self.assertEqual(quantite(0, "paquet"), "0 paquet")
        self.assertEqual(quantite(1, "paquet"), "1 paquet")
        self.assertEqual(quantite(4, "paquet"), "4 paquets")
        self.assertEqual(quantite(4085, "statut reçu", "statuts reçus"), "4 085 statuts reçus")


class AffichageEtExportTest(unittest.TestCase):
    """Contenu des cases de statut (contenu_case_statut) et feuilles du fichier Excel."""

    @staticmethod
    def regrouper(lignes: list[dict]):
        statuts = pd.DataFrame(lignes)
        statuts["Nom scientifique"] = "Taxon"
        statuts["taxon_referenceId"] = "1"
        return statuts.groupby(["taxon_referenceId", "Nom scientifique", "statusTypeName"])

    def test_un_meme_texte_n_est_ecrit_qu_une_fois(self):
        groupes = self.regrouper(
            [
                {
                    "statusTypeName": DETERMINANT_ZNIEFF.nom,
                    "locationName": "Savoie",
                    "statusCode": "true",
                    "statusName": "",
                    "statusRemarks": "a",
                    "locationAdminLevel": "Département",
                },
                {
                    "statusTypeName": DETERMINANT_ZNIEFF.nom,
                    "locationName": "Savoie",
                    "statusCode": "true",
                    "statusName": "",
                    "statusRemarks": "b",
                    "locationAdminLevel": "Département",
                },
            ]
        )
        valeur = contenu_case_statut("1", "Taxon", groupes, DETERMINANT_ZNIEFF, [])
        self.assertEqual(valeur, "Savoie")

    def test_les_saisons_differentes_restent_distinctes(self):
        commun = {
            "statusTypeName": LISTE_ROUGE_NATIONALE.nom,
            "statusCode": "NA",
            "statusName": "Non applicable",
            "locationName": "France métropolitaine",
            "locationAdminLevel": "Territoire",
        }
        groupes = self.regrouper(
            [
                dict(commun, statusRemarks="d - Hivernant"),
                dict(commun, statusRemarks="d - Visiteur"),
            ]
        )
        valeur = contenu_case_statut(
            "1", "Taxon", groupes, LISTE_ROUGE_NATIONALE, ["Hivernant", "Nicheur", "Visiteur"]
        )
        self.assertEqual(valeur, "NA : d - Hivernant; NA : d - Visiteur")

    def test_meme_case_quel_que_soit_l_ordre_d_arrivee_des_lignes(self):
        # TAXREF ne renvoie pas toujours ses lignes dans le même ordre (constaté sur
        # 4564.csv : départements ZNIEFF et annexes de la directive Oiseaux).
        departements = ["Savoie", "Isère", "Ain", "Haute-Savoie", "Ardèche", "Drôme"]
        lignes = [
            {
                "statusTypeName": DETERMINANT_ZNIEFF.nom,
                "locationName": departement,
                "statusCode": "true",
                "statusName": "",
                "statusRemarks": None,
                "locationAdminLevel": "Département",
            }
            for departement in departements
        ]
        attendu = "Ain; Ardèche; Drôme; Haute-Savoie; Isère; Savoie"  # accents ignorés
        for ordre in (lignes, lignes[::-1], lignes[2:] + lignes[:2]):
            groupes = self.regrouper(ordre)
            self.assertEqual(
                contenu_case_statut("1", "Taxon", groupes, DETERMINANT_ZNIEFF, []), attendu
            )

    def test_les_nombres_sont_ranges_dans_l_ordre_numerique(self):
        commun = {
            "statusTypeName": PROTECTION_NATIONALE.nom,
            "statusCode": "x",
            "statusRemarks": None,
            "locationName": "France",
            "locationAdminLevel": "État",
        }
        groupes = self.regrouper(
            [
                dict(commun, statusName="Protection : Article 13"),
                dict(commun, statusName="Protection : Article 3"),
            ]
        )
        self.assertEqual(
            contenu_case_statut("1", "Taxon", groupes, PROTECTION_NATIONALE, []),
            "Article 3; Article 13",
        )

    def test_une_convention_donne_son_annexe_ou_son_accord_sans_l_intitule(self):
        # Intitulés tels que TAXREF les écrit (relevés le 12/12/2026).
        bonn = (
            "Convention sur la conservation des espèces migratrices appartenant à la faune "
            "sauvage (CMS - Convention de Bonn)"
        )
        commun = {
            "statusTypeName": CONVENTION_BONN.nom,
            "statusCode": "x",
            "statusRemarks": None,
            "locationName": "France",
            "locationAdminLevel": "État",
        }
        groupes = self.regrouper(
            [
                dict(commun, statusName=f"{bonn} : Annexe II"),
                dict(commun, statusName=f"{bonn} : Accord AEWA [1999]"),
                dict(commun, statusName=f"{bonn} : Accord EUROBATS - ANNEXE 1"),
            ]
        )
        self.assertEqual(
            contenu_case_statut("1", "Taxon", groupes, CONVENTION_BONN, []),
            "Accord AEWA [1999]; Accord EUROBATS - ANNEXE 1; Annexe II",
        )

    def test_une_convention_sans_reference_garde_son_intitule(self):
        berne = (
            "Convention relative à la conservation de la vie sauvage et du milieu naturel de "
            "l'Europe (Convention de Berne)"
        )
        for intitule, attendu in [
            (f"{berne} : Annexe II", "Annexe II"),
            (f"{berne} :", berne),  # rien après « : » : l'intitulé, sans « : »
            ("Convention de Berne", "Convention de Berne"),
        ]:
            with self.subTest(intitule=intitule):
                groupes = self.regrouper(
                    [
                        {
                            "statusTypeName": CONVENTION_BERNE.nom,
                            "statusCode": "IBE2",
                            "statusName": intitule,
                            "statusRemarks": None,
                            "locationName": "France métropolitaine",
                            "locationAdminLevel": "Territoire",
                        }
                    ]
                )
                self.assertEqual(
                    contenu_case_statut("1", "Taxon", groupes, CONVENTION_BERNE, []), attendu
                )

    def test_ordre_des_types_en_metropole(self):
        # Ordre des colonnes choisi le 13/12/2026 : conventions entre l'interdiction
        # d'introduction et la réglementation.
        codes = [type_statut.code_type for type_statut in TYPES_STATUTS]
        self.assertEqual(
            codes,
            [
                "DH",
                "DO",
                "PN",
                "PR",
                "PD",
                "LRM",
                "LRE",
                "LRN",
                "LRR",
                "ZDET",
                "PNA",
                "REGLLUTTE",
                "REGLII",
                "BERN",
                "BONN",
                "BARC",
                "OSPAR",
                "REGL",
                "REGLSO",
            ],
        )

    def test_les_listes_rouges_vont_de_la_mondiale_a_la_regionale(self):
        codes = [type_statut.code_type for type_statut in TYPES_STATUTS]
        debut = codes.index("LRM")
        self.assertEqual(codes[debut - 1 : debut + 4], ["PD", "LRM", "LRE", "LRN", "LRR"])

    def test_une_reglementation_donne_l_intitule_complet_de_chaque_texte(self):
        # Intitulés tels que TAXREF les écrit (relevés le 12/12/2026).
        cites = (
            "Application de la Convention CITES (Convention de Washington) au sein de l'Union "
            "européenne : Annexe A"
        )
        gibier = "Liste des espèces de gibier dont la chasse est autorisée : Premier"
        commun = {
            "statusTypeName": REGLEMENTATION.nom,
            "statusRemarks": None,
            "locationName": "France métropolitaine",
            "locationAdminLevel": "Territoire",
        }
        groupes = self.regrouper(
            [
                dict(commun, statusCode="Ngib_ch_1", statusName=gibier),
                dict(commun, statusCode="CCA", statusName=cites),
            ]
        )
        self.assertEqual(
            contenu_case_statut("1", "Taxon", groupes, REGLEMENTATION, []), f"{cites}; {gibier}"
        )

    def test_une_reglementation_sans_intitule_donne_son_code(self):
        # Une case vide laisserait croire à une absence de statut.
        for intitule in ("", None):
            with self.subTest(intitule=intitule):
                groupes = self.regrouper(
                    [
                        {
                            "statusTypeName": REGLEMENTATION_SANS_OBJET.nom,
                            "statusCode": "CNPN1",
                            "statusName": intitule,
                            "statusRemarks": None,
                            "locationName": "France",
                            "locationAdminLevel": "État",
                        }
                    ]
                )
                self.assertEqual(
                    contenu_case_statut("1", "Taxon", groupes, REGLEMENTATION_SANS_OBJET, []),
                    "CNPN1",
                )

    def test_une_liste_rouge_europeenne_donne_sa_categorie_sans_critere(self):
        # Les remarques des listes européenne et mondiale sont des critères UICN.
        groupes = self.regrouper(
            [
                {
                    "statusTypeName": LISTE_ROUGE_EUROPEENNE.nom,
                    "statusCode": "VU",
                    "statusName": "Vulnérable",
                    "statusRemarks": "A2b",
                    "locationName": "Europe",
                    "locationAdminLevel": None,
                }
            ]
        )
        valeur = contenu_case_statut(
            "1", "Taxon", groupes, LISTE_ROUGE_EUROPEENNE, ["Hivernant", "Nicheur", "Visiteur"]
        )
        self.assertEqual(valeur, "VU")

    def test_le_controle_est_ecrit_dans_une_feuille_a_part(self):
        from openpyxl import load_workbook

        statuts = pd.DataFrame({"taxon_referenceId": ["4564"], "Liste rouge nationale": ["LC"]})
        controle = pd.DataFrame({"CD_REF": ["4564"], "Problème": ["Un problème expliqué."]})
        with tempfile.TemporaryDirectory() as dossier:
            chemin = str(Path(dossier) / "sortie.xlsx")
            enregistrer_excel(statuts, chemin, 18, controle)
            classeur = load_workbook(chemin)
            self.assertEqual(classeur.sheetnames, ["Statuts", "Contrôle TAXREF"])
            # Pas de colonne de numéros de ligne : le tableau commence en A1.
            self.assertEqual(
                list(classeur["Statuts"].values),
                [("CD_REF_v18", "Liste rouge nationale"), ("4564", "LC")],
            )
            # Les textes longs passent à la ligne dans la cellule.
            self.assertTrue(classeur["Contrôle TAXREF"]["B2"].alignment.wrap_text)

    def test_sans_probleme_le_fichier_n_a_que_la_feuille_des_statuts(self):
        from openpyxl import load_workbook

        statuts = pd.DataFrame({"taxon_referenceId": ["4564"], "Liste rouge nationale": ["LC"]})
        with tempfile.TemporaryDirectory() as dossier:
            chemin = str(Path(dossier) / "sortie.xlsx")
            for controle in (None, pd.DataFrame()):
                enregistrer_excel(statuts, chemin, 18, controle)
                classeur = load_workbook(chemin)
                self.assertEqual(classeur.sheetnames, ["Statuts"])
                # Une seule feuille : pas de colonne de numéros de ligne non plus.
                self.assertEqual(
                    list(classeur["Statuts"].values),
                    [("CD_REF_v18", "Liste rouge nationale"), ("4564", "LC")],
                )

    def test_les_informations_sont_dans_la_derniere_feuille(self):
        from openpyxl import load_workbook

        statuts = pd.DataFrame({"taxon_referenceId": ["4564"], "Liste rouge nationale": ["LC"]})
        controle = pd.DataFrame({"CD_REF": ["4564"], "Problème": ["Un problème expliqué."]})
        informations = feuille_informations("Région", "Auvergne", date(2026, 3, 5), 18)
        with tempfile.TemporaryDirectory() as dossier:
            chemin = str(Path(dossier) / "sortie.xlsx")
            enregistrer_excel(statuts, chemin, 18, controle, informations=informations)
            classeur = load_workbook(chemin)
            self.assertEqual(classeur.sheetnames, ["Statuts", "Contrôle TAXREF", "Informations"])
            self.assertEqual(
                list(classeur["Informations"].values),
                [
                    ("Information", "Valeur"),
                    ("Région", "Auvergne"),
                    ("Date de la recherche", "05/03/2026"),
                    ("Source des statuts", "TAXREF v18 (https://taxref.mnhn.fr)"),
                    ("Programme", f"Statuthèque {VERSION}"),
                    ("Avertissement", AVERTISSEMENT_SYNONYMES),
                ],
            )


class FeuilleControleTest(unittest.TestCase):
    """Contenu de la feuille « Contrôle TAXREF » et du message d'avertissement."""

    def test_un_probleme_de_groupe_donne_une_ligne_par_cd_ref(self):
        ecart = taxref.ecart_taxref(
            ["10", "9"],
            "LRN",
            None,
            0,
            "Relecture impossible : exemple.",
            taxref.CONSEQUENCE_INCOMPLET,
        )
        ecart["noms"] = {"9": "Taxon neuf", "10": None}
        controle = taxref.construire_controle([ecart], TYPES_STATUTS)

        self.assertEqual(list(controle["CD_REF"]), ["9", "10"])  # ordre numérique
        self.assertEqual(controle["Nom scientifique"].tolist(), ["Taxon neuf", None])
        self.assertTrue(
            controle["Problème"]
            .str.startswith("Vérification groupée de 2 identifiants (dont celui-ci)")
            .all()
        )
        self.assertIsNone(taxref.construire_controle([], TYPES_STATUTS))

    def test_le_nom_affiche_est_le_nom_de_reference(self):
        # Statut publié sous le synonyme 2960 « Tetrao tetrix » du CD_REF 2962.
        ligne = {
            "taxon": {
                "id": 2960,
                "referenceId": 2962,
                "scientificName": "Tetrao tetrix",
                "referenceNameHtml": "<i>Lyrurus tetrix</i> (Linnaeus, 1758)",
            },
            "_links": {"statusType": {"href": "https://taxref.mnhn.fr/api/status/types/LRN"}},
        }
        reunies = taxref.LignesReunies(["2962"])
        with mock.patch.object(taxref, "charger_pages_statuts", return_value=(1, {"cle": ligne})):
            reunies.lire(["2962"])
        self.assertEqual(reunies.nom_taxon("2962"), "Lyrurus tetrix (Linnaeus, 1758)")

    def test_l_avertissement_liste_au_plus_dix_cd_ref(self):
        identifiants = [str(i) for i in range(1, 13)]
        ecart = taxref.ecart_taxref(
            identifiants,
            "LRN",
            None,
            0,
            "Contrôle impossible : exemple.",
            taxref.CONSEQUENCE_INCOMPLET,
        )
        ecart["noms"] = {i: f"Taxon {i}" for i in identifiants}
        message = taxref.resumer_ecarts([ecart], TYPES_STATUTS)

        self.assertTrue(message.startswith("Pour 12 CD_REF, TAXREF n'a pas permis"))
        self.assertIn("- 10 (Taxon 10) : Liste rouge nationale", message)
        self.assertNotIn("(Taxon 11)", message)
        self.assertIn("- et 2 autres : voir la feuille.", message)
        self.assertIsNone(taxref.resumer_ecarts([], TYPES_STATUTS))


# Fiches réelles de deux sources (API TAXREF, /sources/{id}, lues le 21/12/2026) : les
# listes rouges des poissons du Grand Est (2025) et d'Alsace (2014), raccourcies.
FICHE_POISSONS_GRAND_EST = {
    "id": 458441,
    "shortCitation": "Manné & Burgun (2025)",
    "year": "2025",
}
FICHE_POISSONS_ALSACE = {
    "id": 185869,
    "shortCitation": "Onema <i>et al.</i> (2014)",
    "year": "2014",
}


class FichesSourcesTest(unittest.TestCase):
    """charger_fiches_sources : une lecture par source, et aucun arrêt si une fiche manque."""

    def setUp(self):
        attente = mock.patch.object(taxref, "attendre")  # pas d'attente réelle
        attente.start()
        self.addCleanup(attente.stop)

    def lire(self, identifiants, faux):
        with (
            mock.patch.object(taxref, "charger_url", faux),
            mock.patch.object(taxref.journal, "info") as terminal,
        ):
            fiches = taxref.charger_fiches_sources(identifiants)
        # Texte qui aurait été écrit dans le terminal, un message par appel.
        self.affichage = [appel.args[0] for appel in terminal.call_args_list]
        return fiches

    def test_chaque_source_n_est_lue_qu_une_fois(self):
        faux = FauxTaxref(
            [], sources={458441: FICHE_POISSONS_GRAND_EST, 185869: FICHE_POISSONS_ALSACE}
        )
        # Le même identifiant sous plusieurs formes, et des valeurs vides ignorées.
        fiches = self.lire([458441, "458441", 458441.0, None, float("nan"), "", 185869], faux)

        self.assertEqual(
            fiches, {"458441": FICHE_POISSONS_GRAND_EST, "185869": FICHE_POISSONS_ALSACE}
        )
        self.assertEqual(
            faux.adresses,
            [
                "https://taxref.mnhn.fr/api/sources/458441",
                "https://taxref.mnhn.fr/api/sources/185869",
            ],
        )
        self.assertEqual(self.affichage, [])

    def test_une_fiche_absente_vaut_none_sans_arreter_la_lecture(self):
        faux = FauxTaxref([], sources={185869: FICHE_POISSONS_ALSACE})
        fiches = self.lire([999999, 185869], faux)

        self.assertEqual(fiches, {"999999": None, "185869": FICHE_POISSONS_ALSACE})
        self.assertEqual(len(self.affichage), 1)
        self.assertTrue(
            self.affichage[0].startswith("  Fiche de la source 999999 illisible : TAXREF n'a pas")
        )
        self.assertIn("code HTTP 404", self.affichage[0])

    def test_une_erreur_passagere_est_suivie_d_un_nouvel_essai(self):
        faux = mock.Mock(side_effect=[ErreurTaxref(503, "<html>"), FICHE_POISSONS_ALSACE])
        fiches = self.lire([185869], faux)

        self.assertEqual(fiches, {"185869": FICHE_POISSONS_ALSACE})
        self.assertEqual(faux.call_count, 2)

    def test_une_erreur_passagere_repetee_vaut_none(self):
        essais = taxref.NOMBRE_TENTATIVES_TAXREF
        faux = mock.Mock(side_effect=[ErreurTaxref(503, "<html>")] * essais)
        fiches = self.lire([185869], faux)

        self.assertEqual(fiches, {"185869": None})
        self.assertEqual(faux.call_count, essais)
        self.assertEqual(len(self.affichage), 1)
        self.assertIn("code HTTP 503", self.affichage[0])

    def test_la_fiche_d_une_autre_source_est_refusee(self):
        reponses = {
            185869: FICHE_POISSONS_GRAND_EST,  # autre identifiant
            1: {"year": "2014"},  # identifiant absent
            2: ["pas", "une", "fiche"],  # pas un dictionnaire
        }
        fiches = self.lire([185869, 1, 2], FauxTaxref([], sources=reponses))

        self.assertEqual(fiches, {"185869": None, "1": None, "2": None})
        self.assertEqual(len(self.affichage), 3)
        self.assertIn("ne décrit pas cette source", self.affichage[0])

    def test_un_identifiant_invalide_est_une_erreur(self):
        with self.assertRaises(ValueError):
            taxref.charger_fiches_sources(["abc"])

    def test_l_annulation_arrete_la_lecture(self):
        annulation.annulation_demandee.set()
        self.addCleanup(annulation.annulation_demandee.clear)
        with (
            mock.patch.object(taxref.requests, "get") as requete,
            self.assertRaises(TraitementAnnule),
        ):
            taxref.charger_fiches_sources([185869])
        requete.assert_not_called()


if __name__ == "__main__":
    unittest.main()
