# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne des enjeux et du tableau des statuts.

Nouveaux essais pour les appels TAXREF des enjeux, points de contrôle de l'annulation, une
seule ligne par CD_REF dans le tableau des statuts, listes rouges régionales et ZNIEFF
choisies avant le tableau, avancement des enjeux, CD_REF à jour et
noms des identifiants sans statut, tableau condensé et ses enjeux, filtre par région ou
territoire, articles des protections, et tableau d'un territoire d'outre-mer.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import sys
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

DOSSIER_TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER_TESTS.parent))
sys.path.insert(0, str(DOSSIER_TESTS))

import pandas as pd
import requests

from faux_bareme import BAREME_FICTIF
from faux_taxref import FauxTaxref, fabriquer_ligne
from modele import (
    annulation,
    enjeux,
    listes_recentes,
    regions,
    tableau_statuts,
    taxref,
)
from modele.bareme import A_DETERMINER
from modele.erreurs import ErreurTaxref, TraitementAnnule
from modele.plans_nationaux import PLANS_LOCAUX
from modele.territoires_outre_mer import TERRITOIRES_OUTRE_MER
from modele.textes import quantite
from modele.types_statuts import (
    DETERMINANT_ZNIEFF,
    LISTE_ROUGE_EUROPEENNE,
    LISTE_ROUGE_MONDIALE,
    LISTE_ROUGE_NATIONALE,
    LISTE_ROUGE_REGIONALE,
    PLAN_NATIONAL_ACTION,
    PROTECTION_COM,
    PROTECTION_NATIONALE,
    TYPES_STATUTS,
)

MOTS_CLES = ["Hivernant", "Nicheur", "Visiteur"]
ETAT = ("ETATFRA", "France", "État")
# Cas réel : le Tétras lyre (CD_REF 2962) a des statuts publiés sous son nom de
# référence « Lyrurus tetrix » et sous son synonyme « Tetrao tetrix » (CD_NOM 2960).
TETRAS, SYNONYME_TETRAS = 2962, 2960
NOM_TETRAS = "Lyrurus tetrix (Linnaeus, 1758)"
FICHE_TETRAS = {
    "id": TETRAS,
    "kingdomName": "Animalia",
    "orderName": "Galliformes",
    "className": "Aves",
    "vernacularGroup2": "Oiseaux",
}
CLASSIFICATION_TETRAS = ("Animalia", "Galliformes", "Aves", "Oiseaux")
# Fiches TAXREF v18 lues le 10/12/2026 (champs utilisés seulement) de deux taxons sans
# statut des types demandés : l'ordre des Opilions, et Phalaena pusiella, synonyme
# (CD_NOM 849740) d'Ethmia pusiella (CD_REF 245878).
FICHE_OPILIONS = {
    "id": 183822,
    "referenceId": 183822,
    "scientificName": "Opiliones",
    "referenceNameHtml": "Opiliones Sundevall, 1833",
    "frenchVernacularName": "Opilions, Faucheux, Faucheurs",
}
FICHE_PHALAENA = {
    "id": 849740,
    "referenceId": 245878,
    "scientificName": "Phalaena pusiella",
    "referenceNameHtml": "<i>Ethmia pusiella</i> (Linnaeus, 1758)",
    "frenchVernacularName": None,
}


def delai_depasse() -> ErreurTaxref:
    """Renvoie l'erreur que lève taxref.charger_url quand TAXREF met plus de 30 s à répondre."""
    erreur = ErreurTaxref(texte_reponse="Le délai d'attente de l'API TAXREF a été dépassé.")
    erreur.__cause__ = requests.exceptions.ReadTimeout("Read timed out. (read timeout=30)")
    return erreur


def lignes_du_tetras() -> list[dict]:
    """Renvoie deux lignes de statut du Tétras lyre.

    Une ligne publiée sous le nom de référence, une autre sous le synonyme.
    """
    protection = fabriquer_ligne(TETRAS, "PN", "NO3", lieu=ETAT, nom=NOM_TETRAS)
    protection["statusName"] = "Article 3"
    liste_rouge = fabriquer_ligne(TETRAS, "LRN", "NT", "Nicheur", nom=NOM_TETRAS)
    liste_rouge["taxon"].update(
        id=SYNONYME_TETRAS,
        scientificName="Tetrao tetrix",
        fullNameHtml="<i>Tetrao tetrix</i> Linnaeus, 1758",
    )
    return [protection, liste_rouge]


# Détail de l'enjeu du Tétras lyre avec le barème fictif : la liste rouge, plus haute,
# d'abord.
DETAIL_TETRAS = (
    "Liste rouge nationale - Nicheur (NT) : Moyen | Protection Nationale (Article 3) : Bas"
)


class FauxSignal:
    """Remplace l'avancement : ignore les valeurs reçues."""

    def emit(self, valeur):
        pass


class NouveauxEssaisTest(unittest.TestCase):
    """Une lenteur passagère de TAXREF ne doit plus arrêter le calcul des enjeux."""

    def setUp(self):
        attente = mock.patch.object(taxref, "attendre")  # pas d'attente réelle
        attente.start()
        self.addCleanup(attente.stop)

    @contextmanager
    def reponses_taxref(self, *reponses):
        """Remplace TAXREF : chaque appel renvoie (ou lève) la réponse suivante."""
        faux = mock.Mock(side_effect=list(reponses))
        with mock.patch.object(taxref, "charger_url", faux):
            yield faux

    def test_un_delai_depasse_est_suivi_d_un_nouvel_essai(self):
        synonymes = {"_embedded": {"taxa": [dict(FICHE_TETRAS, id=SYNONYME_TETRAS)]}}
        with self.reponses_taxref(delai_depasse(), synonymes) as faux:
            synonymes_recus, *classification = enjeux.synonymes_et_classification(str(TETRAS))
        self.assertEqual(faux.call_count, 2)
        self.assertEqual(sorted(synonymes_recus), ["2960", "2962"])
        self.assertEqual(tuple(classification), CLASSIFICATION_TETRAS)

    def test_un_taxon_sans_synonyme_lit_sa_fiche_avec_nouvel_essai(self):
        # Les deux formes de réponse « sans synonyme » gérées par synonymes_et_classification.
        for sans_synonyme in ({"_links": {}}, {"_embedded": {"taxa": []}}):
            with (
                self.subTest(reponse=sans_synonyme),
                self.reponses_taxref(sans_synonyme, delai_depasse(), FICHE_TETRAS) as faux,
            ):
                synonymes_recus, *classification = enjeux.synonymes_et_classification(str(TETRAS))
                self.assertEqual(faux.call_count, 3)
                self.assertEqual(synonymes_recus, [str(TETRAS)])
                self.assertEqual(tuple(classification), CLASSIFICATION_TETRAS)

    def test_la_version_de_taxref_est_lue_avec_nouvel_essai(self):
        with self.reponses_taxref(delai_depasse(), {"id": 18}) as faux:
            self.assertEqual(enjeux.version_taxref_actuelle(), 18)
        self.assertEqual(faux.call_count, 2)

    def test_une_erreur_de_cloudflare_est_suivie_d_un_nouvel_essai(self):
        # Codes 520 à 524 : Cloudflare, devant le site de TAXREF, signale que le serveur de
        # TAXREF n'a pas répondu (521 rencontré lors d'essais réels, avec une page HTML).
        for code in (520, 521, 522, 523, 524):
            with (
                self.subTest(code=code),
                self.reponses_taxref(ErreurTaxref(code, "<!DOCTYPE html>"), {"id": 18}) as faux,
            ):
                self.assertEqual(enjeux.version_taxref_actuelle(), 18)
                self.assertEqual(faux.call_count, 2)

    def test_une_erreur_definitive_n_est_pas_repetee(self):
        with (
            self.reponses_taxref(ErreurTaxref(400, "Bad Request")) as faux,
            self.assertRaises(ErreurTaxref),
        ):
            enjeux.synonymes_et_classification(str(TETRAS))
        self.assertEqual(faux.call_count, 1)

    def test_trois_delais_depasses_arretent_le_traitement(self):
        with (
            self.reponses_taxref(delai_depasse(), delai_depasse(), delai_depasse()) as faux,
            self.assertRaises(ErreurTaxref),
        ):
            enjeux.version_taxref_actuelle()
        self.assertEqual(faux.call_count, 3)


class PointsDeControleAnnulationTest(unittest.TestCase):
    """Après « Annuler », plus aucun appel à TAXREF, et la pause en cours s'interrompt.

    L'annulation est signalée par annulation.annulation_demandee ; une pause entre deux
    essais s'interrompt aussitôt.
    """

    def setUp(self):
        annulation.annulation_demandee.set()
        self.addCleanup(annulation.annulation_demandee.clear)

    def test_plus_aucun_appel_a_taxref(self):
        with (
            mock.patch.object(taxref.requests, "get") as requete,
            self.assertRaisesRegex(TraitementAnnule, "annulé pendant le traitement"),
        ):
            taxref.charger_url("https://taxref.mnhn.fr/api/taxa/2962")
        requete.assert_not_called()

    def test_une_pause_entre_deux_essais_s_interrompt_aussitot(self):
        debut = time.monotonic()
        with self.assertRaises(TraitementAnnule):
            annulation.attendre(30)
        with self.assertRaises(TraitementAnnule):
            taxref.attendre_avant_nouvel_essai(1, delai_depasse())  # pause prévue : 2 s
        self.assertLess(time.monotonic() - debut, 1)

    def test_un_nouvel_essai_s_arrete_pendant_sa_pause(self):
        faux = mock.Mock(side_effect=[delai_depasse(), {"id": 18}])
        with mock.patch.object(taxref, "charger_url", faux), self.assertRaises(TraitementAnnule):
            enjeux.version_taxref_actuelle()
        self.assertEqual(faux.call_count, 1)  # pas de second appel après l'annulation

    def test_sans_annulation_la_pause_a_lieu(self):
        annulation.annulation_demandee.clear()
        debut = time.monotonic()
        annulation.attendre(0.2)
        self.assertGreaterEqual(time.monotonic() - debut, 0.15)


class UneLigneParCdRefTest(unittest.TestCase):
    """Un taxon dont des statuts sont publiés sous un synonyme reste sur une seule ligne."""

    @staticmethod
    def tableau(lignes: list[dict], types_statuts=TYPES_STATUTS) -> pd.DataFrame:
        # Mêmes traitements que le programme entre la collecte et l'export.
        statuts = pd.json_normalize(lignes, sep="_")
        statuts["taxon_referenceId"] = statuts["taxon_referenceId"].astype(str)
        statuts = taxref.filtrer_types_statuts(statuts, types_statuts)
        statuts = tableau_statuts.filtrer_par_region(statuts, region="Rhône-Alpes")

        def noms(identifiants):
            return {taxref.normaliser_identifiant_taxref(i): None for i in identifiants}

        with mock.patch.object(tableau_statuts, "charger_noms_vernaculaires", noms):
            return tableau_statuts.construire_tableau_statuts(statuts, types_statuts, MOTS_CLES)

    def test_un_taxon_publie_sous_un_synonyme_reste_sur_une_ligne(self):
        tableau = self.tableau(lignes_du_tetras())
        self.assertEqual(len(tableau), 1)
        ligne = tableau.iloc[0]
        self.assertEqual(ligne["Nom scientifique"], NOM_TETRAS)
        # Les statuts des deux lignes TAXREF sont réunis sur la même ligne.
        self.assertEqual(ligne[PROTECTION_NATIONALE.nom], "Article 3")
        self.assertEqual(ligne[f"{LISTE_ROUGE_NATIONALE.nom} - Nicheur"], "NT")

    def test_ordre_des_colonnes_en_metropole(self):
        # Ordre choisi le 13/12/2026 : saisons après la liste rouge régionale, conventions
        # entre l'interdiction d'introduction et la réglementation.
        tableau = self.tableau(lignes_du_tetras())
        self.assertEqual(
            list(tableau.columns),
            [
                "taxon_referenceId",
                "Nom scientifique",
                "Nom vernaculaire",
                "Directive Habitats",
                "Directive Oiseaux",
                "Protection Nationale",
                "Protection Régionale",
                "Protection départementale",
                "Liste rouge mondiale",
                "Liste rouge européenne",
                "Liste rouge nationale",
                "Liste rouge régionale",
                "Liste rouge nationale - Hivernant",
                "Liste rouge nationale - Nicheur",
                "Liste rouge nationale - Visiteur",
                "ZNIEFF Déterminantes",
                "Plan National d'Action",
                "Lutte contre certaines espèces",
                "Interdiction d'introduction",
                "Convention de Berne",
                "Convention de Bonn",
                "Convention de Barcelone",
                "Convention OSPAR",
                "Réglementation",
                "Réglementation sans objet",
            ],
        )

    def test_sans_liste_rouge_regionale_les_saisons_suivent_la_nationale(self):
        types = [type_statut for type_statut in TYPES_STATUTS if type_statut.code_type != "LRR"]
        colonnes = list(self.tableau(lignes_du_tetras(), types).columns)
        debut = colonnes.index("Liste rouge nationale")
        self.assertEqual(
            colonnes[debut : debut + 5],
            [
                "Liste rouge nationale",
                "Liste rouge nationale - Hivernant",
                "Liste rouge nationale - Nicheur",
                "Liste rouge nationale - Visiteur",
                "ZNIEFF Déterminantes",
            ],
        )

    def test_le_calcul_des_enjeux_aboutit_pour_ce_taxon(self):
        tableau = self.tableau(lignes_du_tetras())
        # Le CD_REF et son synonyme en entrée, comme dans un fichier d'observations.
        entree = pd.DataFrame({"cd_ref": [TETRAS, SYNONYME_TETRAS, TETRAS]})
        reponse = ([str(TETRAS), str(SYNONYME_TETRAS)], *CLASSIFICATION_TETRAS)
        with mock.patch.object(enjeux, "synonymes_et_classification", return_value=reponse):
            resultat = enjeux.calcul_enjeux(tableau, entree, "cd_ref", FauxSignal(), BAREME_FICTIF)
        self.assertEqual(len(resultat), 3)  # une ligne par ligne d'entrée
        self.assertEqual(set(resultat["Nom scientifique"]), {NOM_TETRAS})
        # LRN nicheur NT (ligne du synonyme) l'emporte sur la protection nationale.
        self.assertEqual(set(resultat["Enjeux"]), {"Moyen"})
        self.assertEqual(set(resultat[enjeux.COLONNE_DETAIL]), {DETAIL_TETRAS})
        self.assertEqual(resultat.columns.tolist()[-2:], enjeux.COLONNES_ENJEU)

    def test_lignes_d_origine_gardees_sans_enjeux(self):
        # Outre-mer ou sans fichier de barème : les statuts sont rattachés aux lignes
        # d'origine, sans enjeu.
        tableau = self.tableau(lignes_du_tetras())
        entree = pd.DataFrame({"cd_ref": [TETRAS, SYNONYME_TETRAS, TETRAS]})
        reponse = ([str(TETRAS), str(SYNONYME_TETRAS)], *CLASSIFICATION_TETRAS)
        with (
            mock.patch.object(enjeux, "synonymes_et_classification", return_value=reponse),
            mock.patch.object(enjeux, "determiner_enjeu_et_detail") as determiner,
        ):
            resultat = enjeux.calcul_enjeux(tableau, entree, "cd_ref", FauxSignal())
            vide = enjeux.enjeux_par_identifiant(pd.Series([], dtype=object), tableau)
        determiner.assert_not_called()
        self.assertEqual(len(resultat), 3)  # une ligne par ligne d'entrée
        self.assertEqual(resultat.columns.tolist(), ["cd_ref", *tableau.columns])
        self.assertEqual(set(resultat[PROTECTION_NATIONALE.nom]), {"Article 3"})
        self.assertNotIn("Enjeux", vide.columns)


class ListesRegionalesDuTableauTest(unittest.TestCase):
    """Listes rouges régionales et ZNIEFF : le niveau est choisi avant le tableau."""

    AURA = ("INSEER84", "Auvergne-Rhône-Alpes", "Région")
    RHONE_ALPES = ("INSEER82", "Rhône-Alpes", "Ancienne région")
    SAVOIE = ("INSEED73", "Savoie", "Département")

    def ligne_du_tableau(
        self, lignes: list[dict], fiches: dict | None = None, classes: dict | None = None
    ) -> pd.Series:
        """Ligne du tableau en Rhône-Alpes ; avec fiches, après garder_listes_recentes.

        fiches : les fiches des sources que renvoie le faux TAXREF ; la feuille de contrôle
        est gardée dans self.controle. classes : la classe de chaque CD_REF dans les
        fiches des taxons, lue d'abord (ajouter_classe_des_taxons).
        """
        statuts = pd.json_normalize(lignes, sep="_")
        statuts["taxon_referenceId"] = statuts["taxon_referenceId"].astype(str)
        statuts = taxref.filtrer_types_statuts(statuts, TYPES_STATUTS)
        statuts = tableau_statuts.filtrer_par_region(statuts, region="Rhône-Alpes")
        if classes is not None:
            with (
                mock.patch.object(taxref, "charger_url", FauxTaxref([], classes=classes)),
                mock.patch.object(taxref, "attendre"),
            ):
                statuts = listes_recentes.ajouter_classe_des_taxons(statuts)
        if fiches is not None:
            with (
                mock.patch.object(taxref, "charger_url", FauxTaxref([], sources=fiches)),
                mock.patch.object(taxref, "attendre"),
            ):
                statuts, self.controle, _ = listes_recentes.garder_listes_recentes(statuts)

        def noms(identifiants):
            return {taxref.normaliser_identifiant_taxref(i): None for i in identifiants}

        with mock.patch.object(tableau_statuts, "charger_noms_vernaculaires", noms):
            tableau = tableau_statuts.construire_tableau_statuts(statuts, TYPES_STATUTS, MOTS_CLES)
        return tableau.iloc[0]

    def test_la_case_ne_porte_plus_de_repere_de_niveau(self):
        # Sans choix préalable, les deux listes restent, sans « Région! » ni choix.
        ligne = self.ligne_du_tableau(
            [
                fabriquer_ligne(TETRAS, "LRR", "LC", lieu=self.AURA, source=1),
                fabriquer_ligne(TETRAS, "LRR", "VU", lieu=self.RHONE_ALPES, source=2),
            ]
        )
        self.assertEqual(ligne[LISTE_ROUGE_REGIONALE.nom], "LC; VU")

    def test_une_liste_de_departement_est_precedee_de_son_nom(self):
        # TAXREF n'en a aucune (relevé du 21/12/2026) ; l'ancien choix s'arrêtait alors
        # sur une erreur (IndexError).
        ligne = self.ligne_du_tableau(
            [fabriquer_ligne(TETRAS, "LRR", "EN", lieu=self.SAVOIE, source=1)]
        )
        self.assertEqual(ligne[LISTE_ROUGE_REGIONALE.nom], "Savoie : EN")

    def test_saison_ecrite_devant_la_categorie(self):
        # Titres sur le modèle des citations de TAXREF (titre en italique).
        nicheurs = "Auteurs. 2024. <em>Liste rouge des Oiseaux nicheurs</em>. Éditeur."
        hivernants = "Auteurs. 2024. <em>Liste rouge des Oiseaux hivernants</em>. Éditeur."
        passage = "Auteurs. 2024. <em>Liste rouge des oiseaux de passage</em>. Éditeur."
        trois_saisons = "<em>Liste rouge des oiseaux nicheurs, de passage et hivernants</em>"
        vertebres = "<em>Liste rouge des vertébrés (oiseaux nicheurs et mammifères)</em>"
        mammiferes = "<em>Liste rouge des mammifères</em>"
        cas = [
            # Deux saisons dans la case : chacune est écrite.
            ([("NT", 1, nicheurs), ("NA", 2, hivernants)], "hivernants : NA; nicheurs : NT"),
            # Hivernants ou oiseaux de passage : toujours écrit.
            ([("NT", 2, hivernants)], "hivernants : NT"),
            ([("NA", 3, passage)], "de passage : NA"),
            # Nicheurs seuls : rien d'écrit, comme avant.
            ([("VU", 1, nicheurs)], "VU"),
            # Une liste de plusieurs saisons ne dit pas à laquelle va chaque catégorie.
            ([("LC", 4, trois_saisons), ("NA", 4, trois_saisons)], "LC; NA"),
            # Une liste sans saison ne fait pas une seconde saison (mammifère).
            ([("LC", 5, vertebres), ("VU", 6, mammiferes)], "LC; VU"),
        ]
        for listes, attendu in cas:
            with self.subTest(attendu):
                lignes = []
                for code, source, titre in listes:
                    lignes.append(
                        fabriquer_ligne(TETRAS, "LRR", code, lieu=self.AURA, source=source)
                    )
                    lignes[-1]["source"] = titre
                ligne = self.ligne_du_tableau(lignes)
                self.assertEqual(ligne[LISTE_ROUGE_REGIONALE.nom], attendu)

    def test_la_saison_n_est_ecrite_que_pour_un_oiseau(self):
        # Cas fictif : une liste des vertébrés (oiseaux nicheurs et mammifères) et une liste
        # d'hivernants dans la même case. Le taxon reçoit tour à tour la classe d'un oiseau,
        # celle d'un mammifère et aucune, comme un reptile (fiches TAXREF du 21/12/2026).
        vertebres = "<em>Liste rouge des vertébrés (oiseaux nicheurs et mammifères)</em>"
        hivernants = "<em>Liste rouge des Oiseaux hivernants</em>"
        cas = [
            ("Aves", "hivernants : NA; nicheurs : LC"),
            ("Mammalia", "LC; NA"),
            (None, "LC; NA"),
        ]
        for classe, attendu in cas:
            with self.subTest(classe=classe):
                lignes = [
                    fabriquer_ligne(TETRAS, "LRR", "LC", lieu=self.AURA, source=1),
                    fabriquer_ligne(TETRAS, "LRR", "NA", lieu=self.AURA, source=2),
                ]
                lignes[0]["source"], lignes[1]["source"] = vertebres, hivernants
                ligne = self.ligne_du_tableau(lignes, classes={TETRAS: classe})
                self.assertEqual(ligne[LISTE_ROUGE_REGIONALE.nom], attendu)

    def test_seule_la_liste_la_plus_recente_arrive_dans_le_tableau(self):
        fiches = {
            1: {"id": 1, "shortCitation": "Liste rouge AURA (2024)", "year": "2024"},
            2: {"id": 2, "shortCitation": "Liste rouge Rhône-Alpes (2014)", "year": "2014"},
            3: {"id": 3, "shortCitation": "ZNIEFF Rhône-Alpes (2018)", "year": "2018"},
            4: {"id": 4, "shortCitation": "ZNIEFF AURA (2010)", "year": "2010"},
        }
        ligne = self.ligne_du_tableau(
            [
                fabriquer_ligne(TETRAS, "LRR", "LC", lieu=self.AURA, source=1),
                fabriquer_ligne(TETRAS, "LRR", "VU", lieu=self.RHONE_ALPES, source=2),
                fabriquer_ligne(TETRAS, "ZDET", "true", lieu=self.RHONE_ALPES, source=3),
                fabriquer_ligne(TETRAS, "ZDET", "true", lieu=self.AURA, source=4),
            ],
            fiches,
        )
        self.assertEqual(ligne[LISTE_ROUGE_REGIONALE.nom], "LC")
        self.assertEqual(ligne[DETERMINANT_ZNIEFF.nom], "Rhône-Alpes")
        self.assertEqual(
            list(zip(self.controle["Lieu"], self.controle["Niveau"])),
            [("Rhône-Alpes", "Ancienne région"), ("Auvergne-Rhône-Alpes", "Région actuelle")],
        )


class AvancementDesEnjeuxTest(unittest.TestCase):
    """Le calcul des enjeux fait avancer la barre après chaque taxon lu dans TAXREF."""

    def test_un_avancement_par_taxon(self):
        tableau = pd.DataFrame({"taxon_referenceId": ["1", "2", "3", "4"]})
        progression = mock.Mock()

        def classification(cd_ref):
            return [str(cd_ref)], "Animalia", None, "Aves", "Oiseaux"

        with (
            mock.patch.object(enjeux, "synonymes_et_classification", side_effect=classification),
            mock.patch.object(
                enjeux, "determiner_enjeu_et_detail", lambda ligne, bareme: ("Bas", "Détail")
            ),
        ):
            resultat = enjeux.enjeux_par_identifiant(
                pd.Series(["1", "2", "3", "4"]), tableau, progression, BAREME_FICTIF
            )
        self.assertEqual(
            [appel.args[0] for appel in progression.emit.call_args_list], [25, 50, 75, 100]
        )
        self.assertEqual(resultat["_identifiant_entree"].tolist(), ["1", "2", "3", "4"])
        self.assertEqual(resultat["Enjeux"].tolist(), ["Bas"] * 4)
        self.assertEqual(resultat[enjeux.COLONNE_DETAIL].tolist(), ["Détail"] * 4)


class TaxonSansStatutTest(unittest.TestCase):
    """Un identifiant sans statut garde au moins son CD_REF à jour et ses noms."""

    @staticmethod
    def calculer(identifiants_entree: list[int], *fiches: dict):
        """Enjeux pour ces identifiants ; seul le Tétras lyre a des statuts."""
        tableau = UneLigneParCdRefTest.tableau(lignes_du_tetras())
        entree = pd.DataFrame({"cd_ref": identifiants_entree})
        reponse = ([str(TETRAS), str(SYNONYME_TETRAS)], *CLASSIFICATION_TETRAS)
        par_identifiant = {str(fiche["id"]): fiche for fiche in fiches}

        def fiches_taxref(url):
            # Comme TAXREF : les fiches demandées, sur une seule page.
            demandes = parse_qs(urlsplit(url).query)["taxrefIds"]
            return {
                "_embedded": {"taxa": [par_identifiant[i] for i in demandes]},
                "page": {"number": 1, "totalPages": 1, "totalElements": len(demandes)},
            }

        faux = mock.Mock(side_effect=fiches_taxref)
        with (
            mock.patch.object(enjeux, "synonymes_et_classification", return_value=reponse),
            mock.patch.object(taxref, "charger_url", faux),
        ):
            resultat = enjeux.calcul_enjeux(tableau, entree, "cd_ref", FauxSignal(), BAREME_FICTIF)
        return resultat, faux

    def test_un_taxon_sans_statut_recoit_son_cd_ref_et_ses_noms(self):
        resultat, _ = self.calculer([TETRAS, 183822], FICHE_OPILIONS)
        opilions = resultat[resultat["cd_ref"] == 183822].iloc[0]
        self.assertEqual(opilions["taxon_referenceId"], "183822")
        self.assertEqual(opilions["Nom scientifique"], "Opiliones Sundevall, 1833")
        self.assertEqual(opilions["Nom vernaculaire"], "Opilions, Faucheux, Faucheurs")
        # Les statuts et l'enjeu restent vides : rien n'est déduit de l'absence de statut.
        identite = {"cd_ref", "taxon_referenceId", "Nom scientifique", "Nom vernaculaire"}
        self.assertTrue(opilions[[c for c in resultat.columns if c not in identite]].isna().all())
        # La ligne du Tétras lyre, qui a des statuts, ne change pas.
        tetras = resultat[resultat["cd_ref"] == TETRAS].iloc[0]
        self.assertEqual(tetras["Nom scientifique"], NOM_TETRAS)
        self.assertEqual(tetras["Enjeux"], "Moyen")

    def test_un_synonyme_sans_statut_recoit_le_cd_ref_a_jour(self):
        resultat, _ = self.calculer([849740], FICHE_PHALAENA)
        ligne = resultat.iloc[0]
        self.assertEqual(ligne["cd_ref"], 849740)  # l'identifiant d'entrée reste intact
        self.assertEqual(ligne["taxon_referenceId"], "245878")
        self.assertEqual(ligne["Nom scientifique"], "Ethmia pusiella (Linnaeus, 1758)")
        self.assertTrue(pd.isna(ligne["Nom vernaculaire"]))

    def test_les_fiches_sont_lues_en_une_seule_requete(self):
        resultat, faux = self.calculer(
            [TETRAS, 183822, 849740, 183822], FICHE_OPILIONS, FICHE_PHALAENA
        )
        self.assertEqual(len(resultat), 4)  # une ligne par ligne d'entrée
        self.assertEqual(faux.call_count, 1)
        demandes = parse_qs(urlsplit(faux.call_args.args[0]).query)["taxrefIds"]
        self.assertEqual(sorted(demandes), ["183822", "849740"])


# Fiche réduite construite d'après le cas réel décrit plus haut : Tetrao tetrix (CD_NOM 2960),
# synonyme du Tétras lyre (CD_REF 2962).
FICHE_SYNONYME_TETRAS = {
    "id": SYNONYME_TETRAS,
    "referenceId": TETRAS,
    "referenceNameHtml": "<i>Lyrurus tetrix</i> (Linnaeus, 1758)",
    "frenchVernacularName": "Tétras lyre",
}


class TableauCondenseTest(unittest.TestCase):
    """Sans les lignes d'origine : une ligne par taxon, qu'il ait ou non un statut."""

    @staticmethod
    def condenser(identifiants_entree: list, *fiches: dict):
        """Tableau condensé pour ces identifiants ; seul le Tétras lyre a des statuts."""
        tableau = UneLigneParCdRefTest.tableau(lignes_du_tetras())
        par_identifiant = {str(fiche["id"]): fiche for fiche in fiches}

        def fiches_taxref(url):
            demandes = parse_qs(urlsplit(url).query)["taxrefIds"]
            return {
                "_embedded": {"taxa": [par_identifiant[i] for i in demandes]},
                "page": {"number": 1, "totalPages": 1, "totalElements": len(demandes)},
            }

        faux = mock.Mock(side_effect=fiches_taxref)
        with mock.patch.object(taxref, "charger_url", faux):
            resultat = enjeux.ajouter_taxons_sans_statut(tableau, pd.Series(identifiants_entree))
        return tableau, resultat, faux

    def test_un_taxon_sans_statut_a_sa_ligne_apres_ceux_qui_en_ont(self):
        tableau, resultat, _ = self.condenser([183822, TETRAS], FICHE_OPILIONS)
        self.assertEqual(resultat["taxon_referenceId"].tolist(), [str(TETRAS), "183822"])
        # La ligne du Tétras lyre ne change pas.
        pd.testing.assert_series_equal(resultat.iloc[0], tableau.astype(object).iloc[0])
        opilions = resultat.iloc[1]
        self.assertEqual(opilions["Nom scientifique"], "Opiliones Sundevall, 1833")
        self.assertEqual(opilions["Nom vernaculaire"], "Opilions, Faucheux, Faucheurs")
        # Statuts vides : rien n'est déduit de l'absence de statut.
        identite = {"taxon_referenceId", "Nom scientifique", "Nom vernaculaire"}
        self.assertTrue(opilions[[c for c in resultat.columns if c not in identite]].isna().all())

    def test_seuls_les_identifiants_absents_du_tableau_sont_lus(self):
        _, _, faux = self.condenser([TETRAS, 183822, 183822], FICHE_OPILIONS)
        self.assertEqual(faux.call_count, 1)
        demandes = parse_qs(urlsplit(faux.call_args.args[0]).query)["taxrefIds"]
        self.assertEqual(demandes, ["183822"])

    def test_tous_les_taxons_ont_un_statut(self):
        tableau, resultat, faux = self.condenser([TETRAS, TETRAS])
        self.assertIs(resultat, tableau)
        faux.assert_not_called()

    def test_un_synonyme_d_un_taxon_present_n_ajoute_pas_de_ligne(self):
        tableau, resultat, _ = self.condenser([SYNONYME_TETRAS], FICHE_SYNONYME_TETRAS)
        self.assertIs(resultat, tableau)

    def test_un_synonyme_sans_statut_et_son_cd_ref_ne_donnent_qu_une_ligne(self):
        # Ordre du fichier : l'ordre des Opilions, puis Ethmia pusiella (synonyme, puis
        # CD_REF), puis des cases vides, ignorées.
        fiche_ethmia = dict(FICHE_PHALAENA, id=245878, scientificName="Ethmia pusiella")
        _, resultat, _ = self.condenser(
            [183822, 849740, None, 245878], FICHE_OPILIONS, FICHE_PHALAENA, fiche_ethmia
        )
        self.assertEqual(resultat["taxon_referenceId"].tolist(), [str(TETRAS), "183822", "245878"])
        self.assertEqual(resultat["Nom scientifique"].iloc[2], "Ethmia pusiella (Linnaeus, 1758)")
        self.assertTrue(pd.isna(resultat["Nom vernaculaire"].iloc[2]))


class EnjeuxParTaxonTest(unittest.TestCase):
    """Sans les lignes d'origine : l'enjeu de chaque taxon, classification lue par lots."""

    @staticmethod
    def faux_taxref(*fiches: dict) -> mock.Mock:
        """Remplace taxref.charger_url : renvoie les fiches demandées, sur une seule page."""
        par_identifiant = {str(fiche["id"]): fiche for fiche in fiches}

        def fiches_taxref(url):
            demandes = parse_qs(urlsplit(url).query)["taxrefIds"]
            return {
                "_embedded": {"taxa": [par_identifiant[i] for i in demandes]},
                "page": {"number": 1, "totalPages": 1, "totalElements": len(demandes)},
            }

        return mock.Mock(side_effect=fiches_taxref)

    def calculer(self, tableau: pd.DataFrame, *fiches: dict):
        """Enjeux du tableau avec le barème fictif ; renvoie aussi le faux TAXREF."""
        faux = self.faux_taxref(*fiches)
        with mock.patch.object(taxref, "charger_url", faux):
            return enjeux.enjeux_par_taxon(tableau, BAREME_FICTIF), faux

    def test_meme_enjeu_qu_avec_les_lignes_d_origine(self):
        tableau = UneLigneParCdRefTest.tableau(lignes_du_tetras())
        resultat, faux = self.calculer(tableau, FICHE_TETRAS)
        # LRN nicheur NT : « Moyen », comme avec les lignes d'origine
        # (UneLigneParCdRefTest.test_le_calcul_des_enjeux_aboutit_pour_ce_taxon).
        self.assertEqual(resultat["Enjeux"].tolist(), ["Moyen"])
        self.assertEqual(resultat[enjeux.COLONNE_DETAIL].tolist(), [DETAIL_TETRAS])
        self.assertEqual(resultat.columns.tolist(), [*tableau.columns, *enjeux.COLONNES_ENJEU])
        self.assertNotIn("Enjeux", tableau.columns)  # le tableau reçu n'est pas modifié
        # Une seule requête, pour la fiche du CD_REF ; aucune pour les synonymes.
        self.assertEqual(faux.call_count, 1)
        demandes = parse_qs(urlsplit(faux.call_args.args[0]).query)["taxrefIds"]
        self.assertEqual(demandes, [str(TETRAS)])

    def test_une_requete_pour_100_taxons_et_pas_de_limite_de_500(self):
        identifiants = range(1, 652)
        tableau = pd.DataFrame({"taxon_referenceId": [str(n) for n in identifiants]})
        fiches = [dict(FICHE_TETRAS, id=n) for n in identifiants]
        recues = []

        def determiner(ligne, bareme):
            recues.append(tuple(ligne[["regne", "ordre", "classe", "groupe"]]))
            return "Bas", "Détail"

        with mock.patch.object(enjeux, "determiner_enjeu_et_detail", determiner):
            resultat, faux = self.calculer(tableau, *fiches)
        self.assertEqual(faux.call_count, 7)  # 651 taxons : 7 lots de 100 au plus
        self.assertEqual(resultat["Enjeux"].tolist(), ["Bas"] * 651)
        # Chaque taxon reçoit la classification de sa fiche.
        self.assertEqual(set(recues), {CLASSIFICATION_TETRAS})

    def test_une_rubrique_absente_laisse_le_taxon_hors_des_groupes(self):
        # Lézard à deux raies : pas de classe dans TAXREF (fiche lue le 16/12/2026). Le
        # barème fictif ne reconnaît que la classe Aves et les règnes Plantae et Fungi.
        tableau = pd.DataFrame({"taxon_referenceId": ["77619"]})
        fiche = {
            "id": 77619,
            "kingdomName": "Animalia",
            "orderName": "Squamata",
            "vernacularGroup2": "Reptiles",
        }
        resultat, _ = self.calculer(tableau, fiche)
        self.assertEqual(resultat["Enjeux"].tolist(), [A_DETERMINER])
        self.assertEqual(resultat[enjeux.COLONNE_DETAIL].tolist(), [enjeux.DETAIL_SANS_GROUPE])

    def test_un_tableau_vide_ne_demande_rien(self):
        tableau = pd.DataFrame(columns=["taxon_referenceId", "Nom scientifique"])
        resultat, faux = self.calculer(tableau)
        faux.assert_not_called()
        self.assertTrue(resultat.empty)
        self.assertEqual(
            resultat.columns.tolist(),
            ["taxon_referenceId", "Nom scientifique", *enjeux.COLONNES_ENJEU],
        )

    def test_un_taxon_sans_statut_ajoute_ensuite_a_un_enjeu_vide(self):
        # Même ordre que le traitement sans les lignes d'origine : enjeux des taxons ayant
        # un statut, puis ajout des taxons sans statut.
        tableau = UneLigneParCdRefTest.tableau(lignes_du_tetras())
        faux = self.faux_taxref(FICHE_TETRAS, FICHE_OPILIONS)
        with mock.patch.object(taxref, "charger_url", faux):
            resultat = enjeux.ajouter_taxons_sans_statut(
                enjeux.enjeux_par_taxon(tableau, BAREME_FICTIF), pd.Series([183822, TETRAS])
            )
        self.assertEqual(resultat["taxon_referenceId"].tolist(), [str(TETRAS), "183822"])
        self.assertEqual(resultat["Enjeux"].iloc[0], "Moyen")
        # Rien n'est déduit de l'absence de statut : l'enjeu et son détail restent vides.
        self.assertTrue(pd.isna(resultat["Enjeux"].iloc[1]))
        self.assertTrue(pd.isna(resultat[enjeux.COLONNE_DETAIL].iloc[1]))


class FiltreParRegionTest(unittest.TestCase):
    """Le filtre garde les statuts de la région choisie, sous les noms écrits par TAXREF."""

    @staticmethod
    def tableau(lignes: list[dict]) -> pd.DataFrame:
        # Comme dans le programme : le code du type (statusTypeId) est tiré du lien de
        # chaque ligne avant le tri par région.
        return taxref.filtrer_types_statuts(pd.json_normalize(lignes, sep="_"), TYPES_STATUTS)

    def test_l_ile_de_france_garde_ses_statuts_regionaux(self):
        # Noms de lieux tels que TAXREF les écrit (relevés le 12/12/2026).
        ile_de_france = ("INSEER11", "Ile-de-France", "Région")
        lignes = [
            fabriquer_ligne(1, "LRN", "LC"),  # France métropolitaine
            fabriquer_ligne(2, "LRR", "VU", lieu=ile_de_france),
            fabriquer_ligne(3, "PR", "PR", lieu=ile_de_france),
            fabriquer_ligne(4, "ZDET", "ZDET", lieu=("INSEED75", "Paris", "Département")),
            fabriquer_ligne(5, "LRR", "EN", lieu=("INSEER53", "Bretagne", "Région")),
        ]
        statuts = self.tableau(lignes)
        gardes = tableau_statuts.filtrer_par_region(statuts, region="Île-de-France")
        self.assertEqual(sorted(gardes["taxon_id"]), [1, 2, 3, 4])

    def test_la_france_et_la_metropole_sont_reperees_par_leur_identifiant(self):
        # En décembre 2026, la fiche du lieu TERFXFR dit déjà « Hexagone et Corse » ; ses
        # lignes de statut, encore « France métropolitaine ». Un nouveau nom ne doit pas
        # faire perdre les statuts.
        lignes = [
            fabriquer_ligne(1, "LRN", "VU", lieu=("TERFXFR", "Hexagone et Corse", "Territoire")),
            fabriquer_ligne(2, "PN", "NO3", lieu=("ETATFRA", "République française", "État")),
            fabriquer_ligne(3, "LRN", "EN", lieu=("TER971", "Guadeloupe", "Territoire")),
        ]
        statuts = self.tableau(lignes)
        gardes = tableau_statuts.filtrer_par_region(statuts, region="Rhône-Alpes")
        self.assertEqual(sorted(gardes["taxon_id"]), [1, 2])

    def test_l_europe_et_le_monde_sont_gardes_en_metropole_seulement(self):
        # Lieux des listes rouges européenne et mondiale, sans niveau administratif
        # (relevés le 12/12/2026).
        lignes = [
            fabriquer_ligne(1, "LRE", "VU", "A2b", lieu=("EUROPE", "Europe", None)),
            fabriquer_ligne(2, "LRM", "LC", lieu=("WORLD", "Monde", None)),
            fabriquer_ligne(3, "LRN", "NT"),  # France métropolitaine
        ]
        statuts = self.tableau(lignes)
        gardes = tableau_statuts.filtrer_par_region(statuts, region="Rhône-Alpes")
        self.assertEqual(sorted(gardes["taxon_id"]), [1, 2, 3])
        gardes = tableau_statuts.filtrer_par_region(statuts, region="Guadeloupe")
        self.assertEqual(sorted(gardes["taxon_id"]), [])

    def test_les_textes_propres_a_l_outre_mer_sont_ecartes_en_metropole_seulement(self):
        # Textes rattachés par TAXREF à la France entière (codes relevés le 12/12/2026).
        lignes = [
            fabriquer_ligne(1, "REGLSO", "PV97", lieu=ETAT),  # liste végétale des DOM
            fabriquer_ligne(2, "REGL", "ISPAW3", lieu=ETAT),  # protocole SPAW
            fabriquer_ligne(3, "REGL", "IAO3", lieu=ETAT),  # convention de Nairobi
            fabriquer_ligne(4, "REGLSO", "CNPN1", lieu=ETAT),  # liste CNPN : gardée
            fabriquer_ligne(5, "REGL", "CCA"),  # CITES, France métropolitaine : gardée
        ]
        statuts = self.tableau(lignes)
        with self.assertLogs("modele.tableau_statuts", level="INFO") as journal:
            gardes = tableau_statuts.filtrer_par_region(statuts, region="Rhône-Alpes")
        self.assertEqual(sorted(gardes["taxon_id"]), [4, 5])
        message = journal.records[0].getMessage()
        self.assertIn("écartés en métropole : 3 lignes", message)
        self.assertIn("Protocole SPAW (région Caraïbe), annexe 3", message)
        # Outre-mer, rien n'est écarté ni signalé.
        with self.assertNoLogs("modele.tableau_statuts", level="INFO"):
            gardes = tableau_statuts.filtrer_par_region(statuts, region="Guadeloupe")
        self.assertEqual(sorted(gardes["taxon_id"]), [1, 2, 3, 4])

    def test_les_conventions_marines_sont_gardees_si_la_region_borde_leur_mer(self):
        # TAXREF rattache Barcelone et OSPAR à toute la métropole (codes et lieu relevés
        # le 12/12/2026). Berne, convention non marine, est toujours gardée.
        lignes = [
            fabriquer_ligne(1, "BARC", "AIBA2"),
            fabriquer_ligne(2, "OSPAR", "IOS5"),
            fabriquer_ligne(3, "BERN", "IBE2"),
        ]
        statuts = self.tableau(lignes)
        attendus = {
            "Bretagne": ([2, 3], "1 ligne (Convention de Barcelone : Méditerranée)"),
            "Provence-Alpes-Côte d'Azur": (
                [1, 3],
                "1 ligne (Convention OSPAR : Atlantique du Nord-Est)",
            ),
            "Rhône-Alpes": (
                [3],
                (
                    "2 lignes (Convention OSPAR : Atlantique du Nord-Est ; "
                    "Convention de Barcelone : Méditerranée)"
                ),
            ),
        }
        for region, (gardes_attendus, fin_message) in attendus.items():
            with self.subTest(region=region):
                with self.assertLogs("modele.tableau_statuts", level="INFO") as journal:
                    gardes = tableau_statuts.filtrer_par_region(statuts, region=region)
                self.assertEqual(sorted(gardes["taxon_id"]), gardes_attendus)
                message = journal.records[0].getMessage()
                self.assertIn("la région ne bordant pas leur mer", message)
                self.assertTrue(message.endswith(fin_message + "."), message)

    def test_sans_convention_marine_ecartee_rien_n_est_signale(self):
        lignes = [fabriquer_ligne(1, "BARC", "AIBA3"), fabriquer_ligne(2, "BERN", "IBE3")]
        statuts = self.tableau(lignes)
        with self.assertNoLogs("modele.tableau_statuts", level="INFO"):
            gardes = tableau_statuts.filtrer_par_region(statuts, region="Corse")
        self.assertEqual(sorted(gardes["taxon_id"]), [1, 2])
        # Outre-mer, les lignes de la métropole ne sont pas gardées : rien à signaler.
        with self.assertNoLogs("modele.tableau_statuts", level="INFO"):
            gardes = tableau_statuts.filtrer_par_region(statuts, region="Guadeloupe")
        self.assertEqual(sorted(gardes["taxon_id"]), [])

    def test_sans_identifiant_de_lieu_le_filtre_est_refuse(self):
        statuts = self.tableau([fabriquer_ligne(1, "LRN", "LC")])
        with self.assertRaisesRegex(ValueError, "colonnes manquantes : locationId"):
            tableau_statuts.filtrer_par_region(statuts.drop(columns="locationId"), "Rhône-Alpes")
        with self.assertRaisesRegex(ValueError, "colonnes manquantes : statusTypeId"):
            tableau_statuts.filtrer_par_region(statuts.drop(columns="statusTypeId"), "Corse")
        for lieu in ("Corse", "Guadeloupe"):
            with (
                self.subTest(lieu=lieu),
                self.assertRaisesRegex(ValueError, "colonne manquante : sourceId"),
            ):
                tableau_statuts.filtrer_par_region(statuts.drop(columns="sourceId"), lieu)

    def test_un_plan_limite_a_un_lieu_n_est_garde_que_pour_lui(self):
        # Plans rattachés par TAXREF à la France entière (documents relevés le 14/12/2026).
        lignes = [
            fabriquer_ligne(1, "PNA", "true", lieu=ETAT, source=397958),  # tortues, Antilles
            fabriquer_ligne(2, "PNA", "true", lieu=ETAT, source=457163),  # busard, La Réunion
            fabriquer_ligne(3, "PNA", "true", lieu=ETAT, source=220027),  # chiroptères
            fabriquer_ligne(4, "PNA", "true", lieu=ETAT, source=457169),  # mouflon, Corse
            fabriquer_ligne(5, "PNA", "true", lieu=ETAT, source=457185),  # Riviera
            fabriquer_ligne(6, "PNA", "true", lieu=ETAT, source=457178),  # Seine normande
            fabriquer_ligne(7, "PNA", "true", lieu=ETAT, source=457182),  # Landes, Gironde
        ]
        statuts = self.tableau(lignes)
        attendus = {
            "Rhône-Alpes": [3],
            "Corse": [3, 4],
            "Provence-Alpes-Côte d'Azur": [3, 5],
            "Haute-Normandie": [3, 6],
            "Basse-Normandie": [3],
            "Aquitaine": [3, 7],
            "Guadeloupe": [1, 3],
            "Martinique": [1, 3],
            "Saint-Martin": [1, 3],
            "Saint-Barthélemy": [3],  # non concernée, d'après le plan lui-même
            "La Réunion": [2, 3],
        }
        for lieu, gardes_attendus in attendus.items():
            with (
                self.subTest(lieu=lieu),
                self.assertLogs("modele.tableau_statuts", level="INFO") as journal,
            ):
                gardes = tableau_statuts.filtrer_par_region(statuts, region=lieu)
                self.assertEqual(sorted(gardes["taxon_id"]), gardes_attendus)
                # Les plans écartés sont nommés (traçabilité).
                message = journal.records[0].getMessage()
                nombre = quantite(7 - len(gardes_attendus), "ligne")
                self.assertIn(f"limités à d'autres lieux, écartés : {nombre} (", message)
                self.assertEqual(
                    "tortues marines des Antilles" in message, 1 not in gardes_attendus
                )
        with self.assertNoLogs("modele.tableau_statuts", level="INFO"):
            tableau_statuts.filtrer_par_region(self.tableau(lignes[2:3]), region="Corse")

    def test_chaque_plan_cite_des_lieux_proposes_qui_affichent_les_plans(self):
        for source, plan in PLANS_LOCAUX.items():
            self.assertTrue(plan.lieux)
            for lieu in plan.lieux:
                with self.subTest(source=source, lieu=lieu):
                    if lieu in regions.NOUVELLES_REGIONS:
                        self.assertIn(PLAN_NATIONAL_ACTION, TYPES_STATUTS)
                    else:
                        self.assertIn(
                            PLAN_NATIONAL_ACTION, TERRITOIRES_OUTRE_MER[lieu].types_statuts
                        )

    def test_la_guadeloupe_garde_ses_lieux_et_ceux_de_l_etat(self):
        lignes = [
            fabriquer_ligne(1, "PNA", "PNA", lieu=ETAT),
            fabriquer_ligne(2, "LRN", "VU", lieu=("TER971", "Guadeloupe", "Territoire")),
            fabriquer_ligne(3, "ZDET", "ZDET", lieu=("INSEER01", "Guadeloupe", "Région")),
            fabriquer_ligne(4, "PN", "PN", lieu=("INSEED971", "Guadeloupe", "Département")),
            fabriquer_ligne(5, "LRN", "LC"),  # France métropolitaine
            fabriquer_ligne(6, "LRN", "EN", lieu=("TER972", "Martinique", "Territoire")),
            fabriquer_ligne(7, "LRR", "NT", lieu=("INSEER84", "Auvergne-Rhône-Alpes", "Région")),
        ]
        statuts = pd.json_normalize(lignes, sep="_")
        gardes = tableau_statuts.filtrer_par_region(statuts, region="Guadeloupe")
        self.assertEqual(sorted(gardes["taxon_id"]), [1, 2, 3, 4])

    def test_la_nouvelle_caledonie_garde_ses_provinces(self):
        province = ("INSEED9881", "Province Nord", "Subdivision administrative")
        lignes = [
            fabriquer_ligne(1, "POM", "NCPNEP", lieu=province),
            fabriquer_ligne(2, "LRN", "LC"),
        ]
        statuts = pd.json_normalize(lignes, sep="_")
        gardes = tableau_statuts.filtrer_par_region(statuts, region="Nouvelle-Calédonie")
        self.assertEqual(sorted(gardes["taxon_id"]), [1])

    def test_une_region_inconnue_est_refusee(self):
        statuts = pd.json_normalize([fabriquer_ligne(1, "LRN", "LC")], sep="_")
        with self.assertRaisesRegex(ValueError, "inconnu"):
            tableau_statuts.filtrer_par_region(statuts, region="Atlantide")


class MersDesConventionsMarinesTest(unittest.TestCase):
    """Les listes des conventions marines et des régions qui bordent leur mer concordent."""

    def test_chaque_region_citee_est_une_region_proposee(self):
        for mer, regions_de_la_mer in regions.REGIONS_PAR_MER.items():
            for region in regions_de_la_mer:
                with self.subTest(mer=mer, region=region):
                    self.assertIn(region, regions.NOUVELLES_REGIONS)

    def test_chaque_mer_a_sa_liste_de_regions_et_chaque_convention_est_recherchee(self):
        self.assertEqual(set(regions.MER_PAR_TYPE.values()), set(regions.REGIONS_PAR_MER))
        codes_recherches = {type_statut.code_type for type_statut in TYPES_STATUTS}
        self.assertLessEqual(set(regions.MER_PAR_TYPE), codes_recherches)


class ListesRougesEuropeMondeEnjeuTest(unittest.TestCase):
    """Une colonne que le barème ne cite pas ne change pas l'enjeu."""

    @staticmethod
    def ligne_oiseau(**statuts: str) -> pd.Series:
        # Une ligne du tableau des statuts, complétée comme par synonymes_et_classification.
        ligne = {type_statut.nom: None for type_statut in TYPES_STATUTS}
        ligne.update({f"{LISTE_ROUGE_NATIONALE.nom} - {mot}": None for mot in MOTS_CLES})
        ligne.update(regne="Animalia", ordre="Passeriformes", classe="Aves", groupe="Oiseaux")
        ligne.update(statuts)
        return pd.Series(ligne)

    def test_un_oiseau_garde_l_enjeu_de_sa_liste_rouge_nationale(self):
        nationale = {LISTE_ROUGE_NATIONALE.nom: "LC"}
        europe_monde = {LISTE_ROUGE_EUROPEENNE.nom: "VU", LISTE_ROUGE_MONDIALE.nom: "EN"}
        seule = enjeux.determiner_enjeu(self.ligne_oiseau(**nationale), BAREME_FICTIF)
        self.assertEqual(seule, "Bas")
        self.assertEqual(
            enjeux.determiner_enjeu(self.ligne_oiseau(**nationale, **europe_monde), BAREME_FICTIF),
            seule,
        )

    def test_une_liste_europeenne_seule_donne_un_enjeu_a_determiner(self):
        # Comme tout statut que le barème ne lit pas (ZNIEFF seule, par exemple).
        ligne = self.ligne_oiseau(**{LISTE_ROUGE_EUROPEENNE.nom: "VU"})
        self.assertEqual(enjeux.determiner_enjeu(ligne, BAREME_FICTIF), "À déterminer")


class TableauOutreMerTest(unittest.TestCase):
    """Tableau d'un territoire d'outre-mer : colonnes de sa liste fixe, sans saisons."""

    @staticmethod
    def statuts_du_territoire(lignes: list[dict], territoire: str) -> pd.DataFrame:
        # Mêmes traitements que le programme entre la collecte et le tableau.
        statuts = pd.json_normalize(lignes, sep="_")
        statuts["taxon_referenceId"] = statuts["taxon_referenceId"].astype(str)
        statuts = taxref.filtrer_types_statuts(statuts, [*TYPES_STATUTS, PROTECTION_COM])
        return tableau_statuts.filtrer_par_region(statuts, region=territoire)

    @staticmethod
    def tableau(statuts: pd.DataFrame, territoire: str) -> pd.DataFrame:
        def noms(identifiants):
            return {taxref.normaliser_identifiant_taxref(i): None for i in identifiants}

        types = list(TERRITOIRES_OUTRE_MER[territoire].types_statuts)
        with mock.patch.object(tableau_statuts, "charger_noms_vernaculaires", noms):
            return tableau_statuts.construire_tableau_statuts(
                statuts, types, MOTS_CLES, separer_saisons=False
            )

    @staticmethod
    def lignes_de_guadeloupe() -> list[dict]:
        territoire = ("TER971", "Guadeloupe", "Territoire")
        protection = fabriquer_ligne(
            1, "PN", "PN", lieu=("INSEED971", "Guadeloupe", "Département")
        )
        protection["statusName"] = "Protection : Article 3"
        return [
            protection,
            # Cas réel : deux catégories pour un même oiseau en Guadeloupe.
            fabriquer_ligne(1, "LRN", "RE", "Nicheur certain", lieu=territoire),
            fabriquer_ligne(1, "LRN", "LC", "Visiteur régulier", lieu=territoire),
            fabriquer_ligne(1, "ZDET", "true", lieu=("INSEER01", "Guadeloupe", "Région")),
            fabriquer_ligne(1, "DH", "CDH4"),  # France métropolitaine : écartée
            fabriquer_ligne(2, "POM", "XXX", lieu=territoire),  # type hors de la liste
            fabriquer_ligne(3, "PNA", "PNA", lieu=ETAT),
        ]

    def test_seules_les_colonnes_de_la_liste_du_territoire_apparaissent(self):
        statuts = self.statuts_du_territoire(self.lignes_de_guadeloupe(), "Guadeloupe")
        tableau = self.tableau(statuts, "Guadeloupe")
        self.assertEqual(
            list(tableau.columns),
            [
                "taxon_referenceId",
                "Nom scientifique",
                "Nom vernaculaire",
                "Protection Nationale",
                "Protection Régionale",
                "Liste rouge nationale",
                "ZNIEFF Déterminantes",
                "Plan National d'Action",
            ],
        )

    def test_les_cases_du_territoire(self):
        statuts = self.statuts_du_territoire(self.lignes_de_guadeloupe(), "Guadeloupe")
        tableau = self.tableau(statuts, "Guadeloupe").set_index("taxon_referenceId")
        # Le taxon 2 n'a qu'un statut hors de la liste : pas de ligne.
        self.assertEqual(list(tableau.index), ["1", "3"])
        oiseau = tableau.loc["1"]
        self.assertEqual(oiseau["Protection Nationale"], "Guadeloupe : Article 3")
        self.assertEqual(
            oiseau["Liste rouge nationale"], "LC : Visiteur régulier; RE : Nicheur certain"
        )
        self.assertEqual(oiseau["ZNIEFF Déterminantes"], "Guadeloupe")
        self.assertEqual(tableau.loc["3", "Plan National d'Action"], "France")

    def test_un_type_hors_de_la_liste_est_signale(self):
        statuts = self.statuts_du_territoire(self.lignes_de_guadeloupe(), "Guadeloupe")
        types = TERRITOIRES_OUTRE_MER["Guadeloupe"].types_statuts
        self.assertEqual(tableau_statuts.types_hors_liste(statuts, types), [PROTECTION_COM.nom])
        tous = [*types, PROTECTION_COM]
        self.assertEqual(tableau_statuts.types_hors_liste(statuts, tous), [])

    def test_un_territoire_sans_liste_rouge_a_son_tableau(self):
        # Clipperton : ni liste rouge nationale ni régionale dans sa liste.
        protection = fabriquer_ligne(
            1, "POM", "CLIEP1", lieu=("TER989", "Île de Clipperton", "Territoire")
        )
        protection["statusName"] = "Protection du biotope : 1"
        statuts = self.statuts_du_territoire([protection], "Clipperton")
        tableau = self.tableau(statuts, "Clipperton")
        self.assertEqual(tableau.loc[0, "Protection COM"], "Protection du biotope : 1")
        self.assertNotIn("Liste rouge nationale", tableau.columns)


class ArticlesDesProtectionsTest(unittest.TestCase):
    """Référence écrite dans une case de protection, d'après des intitulés réels de TAXREF.

    Intitulés, lieux et niveaux relevés dans l'API TAXREF le 12/12/2026.
    """

    @staticmethod
    def article(intitule, lieu="France métropolitaine", niveau="Territoire"):
        ligne = pd.Series(
            {"statusName": intitule, "locationName": lieu, "locationAdminLevel": niveau}
        )
        return tableau_statuts.extraire_article(ligne, avec_localisation=True)

    def test_les_formes_de_la_metropole_ne_changent_pas(self):
        oiseaux = "Liste des oiseaux protégés sur l'ensemble du territoire et les modalités"
        self.assertEqual(self.article(f"{oiseaux} de leur protection : Article 3"), "Article 3")
        hamster = "Protection de l'habitat du hamster commun (Cricetus cricetus) : Article 1er"
        self.assertEqual(self.article(hamster), "Article 1er")
        directive = "Directive 79/409/CEE (Directive européenne dite Directive Oiseaux)"
        self.assertEqual(self.article(f"{directive} : Annexe II/1"), "Annexe II/1")
        paca = "Liste des espèces végétales protégées en région Provence-Alpes-Côte-d'Azur"
        self.assertEqual(
            self.article(f"{paca} : Article 3", "Hautes-Alpes", "Département"),
            "Hautes-Alpes : Article 3",
        )

    def test_les_articles_d_outre_mer_sont_reconnus(self):
        province = "Espèces protégées en Province Nord de Nouvelle-Calédonie : Article 251-1"
        self.assertEqual(
            self.article(province, "Province Nord", "Subdivision administrative"),
            "Province Nord : Article 251-1",
        )
        polynesie = "Espèces protégées en Polynésie française"
        collectivite = ("Polynésie française", "Collectivité d'outre-mer")
        # Espace finale dans TAXREF.
        self.assertEqual(self.article(f"{polynesie} : Article 3 I ", *collectivite), "Article 3 I")
        self.assertEqual(
            self.article(f"{polynesie} : Article 3 II", *collectivite), "Article 3 II"
        )

    def test_un_intitule_sans_article_reconnu_est_garde_en_entier(self):
        mayotte = "Espèces animales terrestres (et tortues marines) protégées à Mayotte : 8"
        self.assertEqual(self.article(mayotte, "Mayotte", "Territoire"), mayotte)
        vegetales = (
            "liste des espèces végétales protégées et réglementation de l'utilisation "
            "d'espèces végétales menacées dans département de Mayotte. : 1"
        )
        self.assertEqual(
            self.article(vegetales, "Mayotte", "Département"), f"Mayotte : {vegetales}"
        )
        # Rien après le « : » final : seule protection nationale de l'Esturgeon.
        esturgeon = "Protection de l’espèce Acipenser sturio (esturgeon)"
        self.assertEqual(self.article(f"{esturgeon} : "), esturgeon)

    def test_sans_intitule_la_case_reste_vide(self):
        self.assertEqual(self.article(None), "")
        self.assertEqual(self.article("  "), "")


if __name__ == "__main__":
    unittest.main()
