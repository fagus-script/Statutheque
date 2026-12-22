# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne de l'entrée par noms scientifiques ou vernaculaires.

Rattachement des noms à TAXREF, feuille « Correspondance des noms », fenêtre « Choix de la
colonne » (colonne et contenu) et enchaînement du traitement.

Les réponses TAXREF simulées sont des réponses réelles (TAXREF v18, lues le 10/12/2026),
réduites aux champs utilisés.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

# Fenêtres Qt sans affichage à l'écran, pour tester la fenêtre de choix.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

DOSSIER_TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER_TESTS.parent))

import pandas as pd
from openpyxl import load_workbook
from PyQt5.QtWidgets import QApplication, QDialog

from controleur import (
    deroulement,
    traitement,
)
from faux_bareme import BAREME_FICTIF, BAREME_FICTIF_OUTRE_MER
from modele import correspondance_noms as cn
from modele import enjeux
from modele import identifiants as module_identifiants
from modele import taxons_supra_specifiques as tss
from modele.annulation import annulation_demandee
from modele.bareme import Bareme
from modele.erreurs import TraitementAnnule
from modele.fichiers import enregistrer_excel
from modele.territoires_outre_mer import TERRITOIRES_OUTRE_MER, TYPES_TELECHARGES_OUTRE_MER
from modele.types_statuts import TYPES_STATUTS
from vue import questions
from vue.fenetres import FenetreChoixColonne, premieres_valeurs

APPLICATION = QApplication.instance() or QApplication([])


def taxon(cd_nom, cd_ref, nom, auteur, nom_reference, rang, regne):
    """Construit un taxon comme ceux que renvoie TAXREF (fuzzyMatch ou /taxa).

    Seuls les champs utilisés sont remplis.
    """
    return {
        "id": cd_nom,
        "referenceId": cd_ref,
        "scientificName": nom,
        "authority": auteur,
        "fullName": f"{nom} {auteur}",
        "referenceName": nom_reference,
        "rankName": rang,
        "vernacularKingdomName": regne,
    }


LYRURUS = taxon(
    2962,
    2962,
    "Lyrurus tetrix",
    "(Linnaeus, 1758)",
    "Lyrurus tetrix (Linnaeus, 1758)",
    "Espèce",
    "Animaux",
)
TETRAO = taxon(
    2960,
    2962,
    "Tetrao tetrix",
    "Linnaeus, 1758",
    "Lyrurus tetrix (Linnaeus, 1758)",
    "Espèce",
    "Animaux",
)
CAPRA = taxon(
    61098, 61098, "Capra ibex", "Linnaeus, 1758", "Capra ibex Linnaeus, 1758", "Espèce", "Animaux"
)
PRUNELLA_PLANTE = taxon(
    196708, 196708, "Prunella", "L., 1753", "Prunella L., 1753", "Genre", "Plantes"
)
PRUNELLA_OISEAU = taxon(
    196707, 196707, "Prunella", "Vieillot, 1816", "Prunella Vieillot, 1816", "Genre", "Animaux"
)
BUFO = taxon(
    259, 259, "Bufo bufo", "(Linnaeus, 1758)", "Bufo bufo (Linnaeus, 1758)", "Espèce", "Animaux"
)
# Nom employé à tort par certains auteurs pour Bufo spinosus.
BUFO_AUCT = taxon(
    923149,
    774678,
    "Bufo bufo",
    "auct. non (Linnaeus, 1758)",
    "Bufo spinosus (Daudin, 1803)",
    "Espèce",
    "Animaux",
)
MYOTIS = taxon(195005, 195005, "Myotis", "Kaup, 1829", "Myotis Kaup, 1829", "Genre", "Animaux")
CEROPTERA = taxon(
    190545, 190545, "Ceroptera", "Macquart, 1835", "Ceroptera Macquart, 1835", "Genre", "Animaux"
)
CHIROPTERA = taxon(
    186233,
    186233,
    "Chiroptera",
    "Blumenbach, 1779",
    "Chiroptera Blumenbach, 1779",
    "Ordre",
    "Animaux",
)
CARABIDAE = taxon(
    184615,
    184615,
    "Carabidae",
    "Latreille, 1802",
    "Carabidae Latreille, 1802",
    "Famille",
    "Animaux",
)
MENTHA = taxon(
    108295,
    108295,
    "Mentha x piperita",
    "L., 1753",
    "Mentha x piperita L., 1753",
    "Espèce",
    "Plantes",
)
DACTYLORHIZA = taxon(
    133690,
    94257,
    "Dactylorhiza maculata subsp. fuchsii",
    "(Druce) Hyl., 1966",
    "Dactylorhiza fuchsii (Druce) Soó, 1962",
    "Sous-Espèce",
    "Plantes",
)
# Autres résultats de la recherche plein texte de « Chiroptera » : des acariens.
CHIROPTERALIS = [
    taxon(
        885119,
        885119,
        "Neomyobia chiropteralis",
        "(Michael, 1884)",
        "Neomyobia chiropteralis (Michael, 1884)",
        "Espèce",
        "Animaux",
    ),
    taxon(
        885120,
        885119,
        "Myobia chiropteralis",
        "Michael, 1884",
        "Neomyobia chiropteralis (Michael, 1884)",
        "Espèce",
        "Animaux",
    ),
    taxon(
        885238,
        885238,
        "Notoedres chiropteralis",
        "(Trouessart, 1896)",
        "Notoedres chiropteralis (Trouessart, 1896)",
        "Espèce",
        "Animaux",
    ),
    taxon(
        885239,
        885238,
        "Prosopodectes chiropteralis",
        "(Trouessart, 1896)",
        "Notoedres chiropteralis (Trouessart, 1896)",
        "Espèce",
        "Animaux",
    ),
    taxon(
        1014926,
        885238,
        "Sarcoptes chiropteralis",
        "Trouessart, 1896",
        "Notoedres chiropteralis (Trouessart, 1896)",
        "Espèce",
        "Animaux",
    ),
]

# Réponses de /taxa/fuzzyMatch?term=…
APPROCHES = {
    "Lyrurus tetrix": [LYRURUS],
    "lyrurus TETRIX": [LYRURUS],
    "Lyrurus tetrix (Linnaeus, 1758)": [LYRURUS],
    "Lyrurus tetrx": [LYRURUS],
    "Capra ibex L.": [CAPRA],
    "Tetrao tetrix": [TETRAO],
    "Prunella": [PRUNELLA_PLANTE, PRUNELLA_OISEAU],
    "Prunella L.": [PRUNELLA_PLANTE],
    "Bufo bufo": [BUFO, BUFO_AUCT],
    "Bufo bufo (Linnaeus, 1758)": [BUFO],
    "Myotis": [MYOTIS],
    "Carabidae": [],
    "Chiroptera": [CEROPTERA],
    "Chiropterra": [CEROPTERA],
    "Mentha × piperita": [MENTHA],
    "Dactylorhiza maculata subsp. fuchsii": [DACTYLORHIZA],
    "Carex cf. flacca": [],
    "Nom inexistant zzz": [],
}
# Réponses de /taxa?scientificNames=… (recherche plein texte, tous rangs).
MOTS = {"Carabidae": [CARABIDAE], "Chiroptera": CHIROPTERALIS + [CHIROPTERA], "Chiropterra": []}


def taxon_fr(cd_nom, cd_ref, parent, nom, rang_id, rang, regne, noms, statut_fr):
    """Construit une fiche comme celles de la recherche par nom vernaculaire.

    Recherche /taxa?frenchVernacularNames=… ; seuls les champs utilisés sont remplis, et le
    parent n'est donné que pour un nom de référence.
    """
    return {
        "id": cd_nom,
        "referenceId": cd_ref,
        "parentId": parent,
        "fullName": nom,
        "referenceName": nom,
        "rankId": rang_id,
        "rankName": rang,
        "vernacularKingdomName": regne,
        "frenchVernacularName": noms,
        "fr": statut_fr,
    }


# Réponses de /taxa?frenchVernacularNames=…, par texte cherché écrit sans accents ni
# majuscules (comme les compare TAXREF) ; une partie seulement des fiches non identiques.
TURDUS = taxon_fr(
    4117,
    4117,
    198744,
    "Turdus merula Linnaeus, 1758",
    "ES",
    "Espèce",
    "Animaux",
    "Merle noir",
    "P",
)
APLONIS = taxon_fr(
    520920,
    520920,
    441647,
    "Aplonis striata striata (Gmelin, 1788)",
    "SSES",
    "Sous-Espèce",
    "Animaux",
    "Stourne calédonien, Merle noir",
    "A",
)
RANA_SSP = taxon_fr(
    357,
    357,
    351,
    "Rana temporaria temporaria Linnaeus, 1758",
    "SSES",
    "Sous-Espèce",
    "Animaux",
    "Grenouille rousse (La)",
    "P",
)
RANA = taxon_fr(
    351,
    351,
    197040,
    "Rana temporaria Linnaeus, 1758",
    "ES",
    "Espèce",
    "Animaux",
    "Grenouille rousse (La)",
    "P",
)
RANA_SYNONYME = dict(
    taxon_fr(
        324,
        351,
        None,
        "Rana alpina Risso, 1827",
        "ES",
        "Espèce",
        "Animaux",
        "Grenouille rousse (La)",
        "P",
    ),
    referenceName="Rana temporaria Linnaeus, 1758",
)
RANA_CANIGOU = taxon_fr(
    355,
    355,
    351,
    "Rana temporaria canigonensis Boubée, 1833",
    "SSES",
    "Sous-Espèce",
    "Animaux",
    "Grenouille rousse du Canigou (La)",
    "P",
)
VACCINIUM = taxon_fr(
    198842,
    198842,
    907390,
    "Vaccinium L., 1753",
    "GN",
    "Genre",
    "Plantes",
    "Airelle, Myrtille",
    "P",
)
MYRTILLE = taxon_fr(
    128345,
    128345,
    198842,
    "Vaccinium myrtillus L., 1753",
    "ES",
    "Espèce",
    "Plantes",
    "Airelle myrtille, Myrtille, Maurette, Brimbelle",
    "P",
)
GAULTHERIA = taxon_fr(
    630987,
    630987,
    192723,
    "Gaultheria domingensis Urb., 1902",
    "ES",
    "Espèce",
    "Plantes",
    "Myrtille des hauts, Myrtille",
    "A",
)
NOCTUELLE = taxon_fr(
    249501,
    249501,
    784545,
    "Anarta myrtilli (Linnaeus, 1761)",
    "ES",
    "Espèce",
    "Animaux",
    "Noctuelle de la Myrtille (La)",
    "P",
)
MENEMERUS = taxon_fr(
    2080,
    2080,
    194612,
    "Menemerus bivittatus (Dufour, 1831)",
    "ES",
    "Espèce",
    "Animaux",
    "Atte muscivore, Araignéechat, araignée sauteuse à deux bandes, gobemouche gris",
    "I",
)
MUSCICAPA = taxon_fr(
    4319,
    4319,
    194939,
    "Muscicapa striata (Pallas, 1764)",
    "ES",
    "Espèce",
    "Animaux",
    "Gobemouche gris",
    "P",
)
COLIAS = taxon_fr(
    641941,
    641941,
    191029,
    "Colias crocea (Geoffroy in Fourcroy, 1785)",
    "ES",
    "Espèce",
    "Animaux",
    "Souci (Le)",
    "P",
)
CALENDULA = taxon_fr(
    190178, 190178, 919473, "Calendula L., 1753", "GN", "Genre", "Plantes", "Souci, Calendule", "P"
)
GONEPTERYX = taxon_fr(
    54417,
    54417,
    192888,
    "Gonepteryx rhamni (Linnaeus, 1758)",
    "ES",
    "Espèce",
    "Animaux",
    "Citron (Le), Limon (Le), Piéride du Nerprun (La)",
    "P",
)
CITRONNIER = taxon_fr(
    91809,
    91809,
    190866,
    "Citrus x limon (L.) Burm.f., 1768",
    "ES",
    "Espèce",
    "Plantes",
    "Citronnier, Citron",
    "M",
)
CITRONNIER_VAR = taxon_fr(
    971038,
    971038,
    91809,
    "Citrus x limon var. limon (L.) Burm.f., 1768",
    "VAR",
    "Variété",
    "Plantes",
    "Citronnier, Citron",
    "M",
)
ERITHACUS = taxon_fr(
    4001,
    4001,
    192311,
    "Erithacus rubecula (Linnaeus, 1758)",
    "ES",
    "Espèce",
    "Animaux",
    "Rougegorge familier",
    "P",
)
BUDDLEJA = taxon_fr(
    86869,
    86869,
    190093,
    "Buddleja davidii Franch., 1887",
    "ES",
    "Espèce",
    "Plantes",
    "Buddleia de David, Buddleia du père David, Arbre-à-papillon, Arbre-aux-papillons",
    "J",
)
LYCAENA = taxon_fr(
    219750,
    219750,
    194324,
    "Lycaena virgaureae (Linnaeus, 1758)",
    "ES",
    "Espèce",
    "Animaux",
    "Cuivré de la Verge-d'or (Le), Cuivré satiné (Le), "
    "Argus satiné (Le), Verge-d'or (La), Lycène de la Verge-d'or (Le), "
    "Polyomate de la Verge-d'or (Le)",
    "P",
)
NOMS_VERNACULAIRES = {
    "merle noir": [TURDUS, APLONIS],
    "grenouille rousse": [RANA_SSP, RANA, RANA_SYNONYME, RANA_CANIGOU],
    "myrtille": [VACCINIUM, MYRTILLE, GAULTHERIA, NOCTUELLE],
    "gobemouche gris": [MENEMERUS, MUSCICAPA],
    "souci": [COLIAS, CALENDULA],
    "citron": [GONEPTERYX, CITRONNIER, CITRONNIER_VAR],
    "rouge-gorge familier": [],
    "rougegorge familier": [ERITHACUS],
    "papillon": [BUDDLEJA],
    "cuivre de la verge-d or": [LYCAENA],
}


# Codes TAXREF des rangs des fiches ci-dessous.
CODES_RANGS = {
    "Sous-Espèce": "SSES",
    "Espèce": "ES",
    "Genre": "GN",
    "Famille": "FM",
    "Ordre": "OR",
}


def fiche(cd_ref, nom_html, rang, noms_vernaculaires=None):
    """Construit la fiche TAXREF d'un CD_REF (/taxa?taxrefIds=…), champs utilisés seulement."""
    return {
        "id": cd_ref,
        "referenceId": cd_ref,
        "referenceNameHtml": nom_html,
        "rankId": CODES_RANGS[rang],
        "rankName": rang,
        "frenchVernacularName": noms_vernaculaires,
    }


FICHES = {
    str(f["id"]): f
    for f in [
        fiche(2962, "<i>Lyrurus tetrix</i> (Linnaeus, 1758)", "Espèce"),
        fiche(61098, "<i>Capra ibex</i> Linnaeus, 1758", "Espèce"),
        fiche(196708, "<i>Prunella</i> L., 1753", "Genre"),
        fiche(259, "<i>Bufo bufo</i> (Linnaeus, 1758)", "Espèce"),
        fiche(195005, "<i>Myotis</i> Kaup, 1829", "Genre"),
        fiche(190545, "<i>Ceroptera</i> Macquart, 1835", "Genre"),
        fiche(186233, "Chiroptera Blumenbach, 1779", "Ordre"),
        fiche(184615, "Carabidae Latreille, 1802", "Famille"),
        fiche(108295, "<i>Mentha </i>x<i> piperita</i> L., 1753", "Espèce"),
        fiche(94257, "<i>Dactylorhiza fuchsii</i> (Druce) Soó, 1962", "Espèce"),
        fiche(4117, "<i>Turdus merula</i> Linnaeus, 1758", "Espèce", "Merle noir"),
        fiche(
            520920,
            "<i>Aplonis striata striata</i> (Gmelin, 1788)",
            "Sous-Espèce",
            "Stourne calédonien, Merle noir",
        ),
        fiche(351, "<i>Rana temporaria</i> Linnaeus, 1758", "Espèce", "Grenouille rousse (La)"),
        fiche(
            128345,
            "<i>Vaccinium myrtillus</i> L., 1753",
            "Espèce",
            "Airelle myrtille, Myrtille, Maurette, Brimbelle",
        ),
        fiche(4319, "<i>Muscicapa striata</i> (Pallas, 1764)", "Espèce", "Gobemouche gris"),
        fiche(
            54417,
            "<i>Gonepteryx rhamni</i> (Linnaeus, 1758)",
            "Espèce",
            "Citron (Le), Limon (Le), Piéride du Nerprun (La)",
        ),
        fiche(4001, "<i>Erithacus rubecula</i> (Linnaeus, 1758)", "Espèce", "Rougegorge familier"),
        fiche(
            219750,
            "<i>Lycaena virgaureae</i> (Linnaeus, 1758)",
            "Espèce",
            "Cuivré de la Verge-d'or (Le), Cuivré satiné (Le), Argus satiné (Le), "
            "Verge-d'or (La), Lycène de la Verge-d'or (Le), Polyomate de la Verge-d'or (Le)",
        ),
    ]
}


class FauxTaxref:
    """Simule les trois recherches de noms et la lecture des fiches, en notant les appels."""

    def __init__(self, approches=None, mots=None, noms_vernaculaires=None):
        """Garde les réponses simulées : par défaut APPROCHES, MOTS et NOMS_VERNACULAIRES.

        approches : les réponses de fuzzyMatch, par terme ; mots : celles de la recherche
        /taxa?scientificNames=…, par mot ; noms_vernaculaires : celles de la recherche par
        nom vernaculaire, par texte sans majuscules ni accents.
        """
        self.approches = APPROCHES if approches is None else approches
        self.mots = MOTS if mots is None else mots
        self.noms_vernaculaires = (
            NOMS_VERNACULAIRES if noms_vernaculaires is None else noms_vernaculaires
        )
        self.termes_cherches = []
        self.mots_cherches = []
        self.noms_vernaculaires_cherches = []
        self.fiches_demandees = []

    def charger_url(self, url):
        adresse = urlsplit(url)
        parametres = parse_qs(adresse.query)
        if adresse.path == "/api/taxa/fuzzyMatch":
            terme = parametres["term"][0]
            self.termes_cherches.append(terme)
            return {"_embedded": {"taxa": self.approches[terme]}, "_links": {}}
        if adresse.path == "/api/taxa" and "scientificNames" in parametres:
            mot = parametres["scientificNames"][0]
            self.mots_cherches.append(mot)
            taxons = self.mots[mot]
            return {
                "_embedded": {"taxa": taxons},
                "_links": {},
                "page": {
                    "size": 1000,
                    "totalElements": len(taxons),
                    "totalPages": 1 if taxons else 0,
                    "number": 1,
                },
            }
        if adresse.path == "/api/taxa" and "frenchVernacularNames" in parametres:
            terme = parametres["frenchVernacularNames"][0]
            self.noms_vernaculaires_cherches.append(terme)
            # TAXREF ne tient compte ni des majuscules ni des accents ; texte inconnu :
            # aucune fiche.
            taxons = self.noms_vernaculaires.get(cn.sans_accents(terme.casefold()), [])
            return {
                "_embedded": {"taxa": taxons},
                "_links": {},
                "page": {
                    "size": 5000,
                    "totalElements": len(taxons),
                    "totalPages": 1 if taxons else 0,
                    "number": 1,
                },
            }
        raise AssertionError(f"Adresse TAXREF inattendue : {url}")

    def charger_fiches(self, identifiants, absents_permis=False):
        demandes = list(identifiants)
        self.fiches_demandees.append(demandes)
        # Comme TAXREF : un identifiant sans fiche n'est omis que si l'appel l'accepte.
        return {
            identifiant: FICHES[identifiant]
            for identifiant in demandes
            if not absents_permis or identifiant in FICHES
        }

    def remplacer_api(self):
        """Remplace les appels réseau du module par la simulation."""
        return mock.patch.multiple(
            cn,
            charger_url_avec_nouveaux_essais=self.charger_url,
            charger_fiches_taxons=self.charger_fiches,
        )


class SignalEnregistre:
    """Remplace un signal de progression : garde les valeurs émises."""

    def __init__(self):
        """Commence avec une liste vide."""
        self.valeurs = []

    def emit(self, valeur):
        self.valeurs.append(valeur)


class ComparaisonDesNomsTest(unittest.TestCase):
    """Comparaison d'un nom d'entrée au nom TAXREF, et contenu proposé pour une colonne."""

    def test_nom_identique_sans_tenir_compte_des_majuscules(self):
        self.assertTrue(cn.correspond_au_nom("lyrurus TETRIX", LYRURUS))

    def test_auteur_complet_ou_abrege(self):
        self.assertTrue(cn.correspond_au_nom("Lyrurus tetrix (Linnaeus, 1758)", LYRURUS))
        self.assertTrue(cn.correspond_au_nom("Lyrurus tetrix L.", LYRURUS))
        self.assertTrue(cn.correspond_au_nom("Capra ibex L.", CAPRA))
        self.assertFalse(cn.correspond_au_nom("Prunella Vieillot", PRUNELLA_PLANTE))

    def test_epithete_ou_faute_ne_passent_pas_pour_le_nom(self):
        self.assertFalse(cn.correspond_au_nom("Lyrurus tetrix lusitanicus", LYRURUS))
        self.assertFalse(cn.correspond_au_nom("Lyrurus tetrixa", LYRURUS))
        self.assertFalse(cn.correspond_au_nom("Lyrurus tetrx", LYRURUS))

    def test_signe_hybride_ecrit_x_dans_taxref(self):
        self.assertTrue(cn.correspond_au_nom("Mentha × piperita", MENTHA))
        self.assertTrue(cn.correspond_au_nom("Mentha ×piperita", MENTHA))

    def test_nom_employe_a_tort_distingue_par_l_auteur(self):
        self.assertTrue(cn.correspond_au_nom("Bufo bufo auct. non (Linnaeus, 1758)", BUFO_AUCT))
        self.assertFalse(cn.correspond_au_nom("Bufo bufo auct.", BUFO))
        self.assertTrue(cn.correspond_au_nom("Bufo bufo (Linnaeus, 1758)", BUFO))
        self.assertFalse(cn.correspond_au_nom("Bufo bufo (Linnaeus, 1758)", BUFO_AUCT))
        # Une épithète commençant par « a » n'est pas l'auteur « auct. ».
        self.assertFalse(cn.correspond_au_nom("Bufo bufo aspera", BUFO_AUCT))

    def test_contenu_propose_d_apres_les_valeurs(self):
        self.assertEqual(
            cn.proposer_type_entree(pd.Series([2962, None, 61098.0])), cn.TYPE_IDENTIFIANTS
        )
        self.assertEqual(
            cn.proposer_type_entree(pd.Series(["2962", " 61098 ", ""])), cn.TYPE_IDENTIFIANTS
        )
        self.assertEqual(
            cn.proposer_type_entree(pd.Series(["Lyrurus tetrix", "2962"])),
            cn.TYPE_NOMS_SCIENTIFIQUES,
        )

    def test_noms_vernaculaires_proposes_d_apres_le_titre(self):
        for titre in ["nom_vernaculaire", "NOM_VERN", "Nom français", "Nom commun"]:
            self.assertEqual(
                cn.proposer_type_entree(pd.Series(["Merle noir"], name=titre)),
                cn.TYPE_NOMS_VERNACULAIRES,
                titre,
            )
        for titre in ["nom_valide", "Taxon", "Gouvernance", None]:
            self.assertEqual(
                cn.proposer_type_entree(pd.Series(["Turdus merula"], name=titre)),
                cn.TYPE_NOMS_SCIENTIFIQUES,
                titre,
            )
        # Des nombres restent des identifiants, quel que soit le titre.
        self.assertEqual(
            cn.proposer_type_entree(pd.Series([4117], name="nom_vernaculaire")),
            cn.TYPE_IDENTIFIANTS,
        )


class ComparaisonDesNomsVernaculairesTest(unittest.TestCase):
    """Forme de comparaison des noms vernaculaires et texte envoyé à TAXREF."""

    def test_majuscules_accents_separateurs_et_article_ignores(self):
        cle = cn.cle_nom_vernaculaire
        self.assertEqual(cle("Rouge-gorge familier"), cle("ROUGEGORGE familier"))
        self.assertEqual(cle("Citron (Le)"), cle("Le Citron"))
        self.assertEqual(cle("Citron (Le)"), cle("citron"))
        self.assertEqual(cle("Hérisson d’Europe"), cle("Herisson d'Europe"))
        self.assertEqual(cle("Œdicnème criard"), cle("Oedicneme  criard"))
        self.assertEqual(cle("Aurore (L')"), cle("L’Aurore"))
        self.assertNotEqual(cle("Pic vert"), cle("Pivert"))
        self.assertNotEqual(cle("Laîche"), cle("îche"))  # « La » n'est pas un article ici

    def test_liste_de_noms_comparee_en_entier(self):
        self.assertTrue(cn.porte_le_nom(GONEPTERYX, ["citron"]))
        self.assertTrue(cn.porte_le_nom(GONEPTERYX, ["limon"]))
        liste = [cn.cle_nom_vernaculaire(nom) for nom in ["Citron", "Limon", "Piéride du Nerprun"]]
        self.assertTrue(cn.porte_le_nom(GONEPTERYX, liste))
        self.assertFalse(cn.porte_le_nom(GONEPTERYX, liste[:2]))

    def test_texte_envoye_a_taxref(self):
        # Sans article ni apostrophe : le pare-feu du serveur refuse « d'or (La) ».
        self.assertEqual(cn.terme_de_recherche("Verge-d'or (La)"), "Verge-d or")
        self.assertEqual(cn.terme_de_recherche("  Le  Citron "), "Citron")
        self.assertEqual(
            cn.variantes_soudees("Rouge-gorge familier"),
            ["Rougegorge familier", "Rouge-gorgefamilier"],
        )
        self.assertEqual(cn.variantes_soudees("Papillon"), [])


class RattachementTest(unittest.TestCase):
    """Rattachement d'un nom scientifique (rattacher_nom_scientifique), sur un faux TAXREF."""

    def rattacher(self, nom, faux=None):
        faux = faux or FauxTaxref()
        with faux.remplacer_api():
            return cn.rattacher_nom_scientifique(nom)

    def test_nom_de_reference(self):
        resultat = self.rattacher("Lyrurus tetrix")
        self.assertEqual(
            (resultat.resultat, resultat.cd_ref, resultat.detail), (cn.TROUVE, "2962", "")
        )

    def test_nom_avec_auteur_abrege(self):
        resultat = self.rattacher("Capra ibex L.")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.TROUVE, "61098"))

    def test_synonyme(self):
        resultat = self.rattacher("Tetrao tetrix")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.SYNONYME, "2962"))
        self.assertIn("« Tetrao tetrix Linnaeus, 1758 » (CD_NOM 2960)", resultat.detail)

    def test_orthographe_corrigee_rattachee_mais_signalee(self):
        resultat = self.rattacher("Lyrurus tetrx")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.CORRIGE, "2962"))
        self.assertIn("« Lyrurus tetrix (Linnaeus, 1758) » (CD_NOM 2962)", resultat.detail)

    def test_homonymes_non_rattaches_avec_les_candidats(self):
        resultat = self.rattacher("Prunella")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AMBIGU, None))
        self.assertIn("196708 Prunella L., 1753 (Genre, Plantes)", resultat.detail)
        self.assertIn("196707 Prunella Vieillot, 1816 (Genre, Animaux)", resultat.detail)
        self.assertIn("auteur", resultat.detail)

    def test_auteur_qui_leve_l_ambiguite(self):
        resultat = self.rattacher("Prunella L.")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.TROUVE, "196708"))

    def test_nom_actuel_d_un_seul_taxon_retenu_et_autre_sens_signale(self):
        # « Bufo bufo » est le nom actuel du Crapaud commun (259) ; employé à tort par
        # certains auteurs, il a aussi désigné Bufo spinosus (774678).
        resultat = self.rattacher("Bufo bufo")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AUTRE_SENS, "259"))
        self.assertIn(
            "774678 Bufo spinosus (Daudin, 1803), sous le nom Bufo bufo auct. non "
            "(Linnaeus, 1758) (Espèce, Animaux)",
            resultat.detail,
        )
        self.assertNotIn("259 Bufo bufo", resultat.detail)
        resultat = self.rattacher("Bufo bufo (Linnaeus, 1758)")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.TROUVE, "259"))

    def test_aucun_nom_actuel_parmi_les_sens_reste_ambigu(self):
        # Cas construit : le même nom, synonyme de deux taxons différents.
        synonyme_259 = dict(BUFO_AUCT, id=999999, referenceId=259)
        faux = FauxTaxref(approches={"Bufo bufo": [BUFO_AUCT, synonyme_259]})
        resultat = self.rattacher("Bufo bufo", faux)
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AMBIGU, None))

    def test_nom_approche_a_plusieurs_sens_reste_ambigu(self):
        # La règle du nom actuel ne vaut que pour un nom écrit exactement.
        faux = FauxTaxref(approches={"Bufo bufu": [BUFO, BUFO_AUCT]})
        resultat = self.rattacher("Bufo bufu", faux)
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AMBIGU, None))
        self.assertIn("noms approchants", resultat.detail)

    def test_sp_cherche_sur_le_genre(self):
        faux = FauxTaxref()
        resultat = self.rattacher("Myotis sp.", faux)
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.TROUVE, "195005"))
        self.assertEqual(faux.termes_cherches, ["Myotis"])

    def test_rang_superieur_au_genre_trouve_par_la_recherche_exacte(self):
        # fuzzyMatch propose le genre de mouches Ceroptera : il ne doit pas être retenu.
        faux = FauxTaxref()
        resultat = self.rattacher("Chiroptera", faux)
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.TROUVE, "186233"))
        self.assertEqual(faux.mots_cherches, ["Chiroptera"])

        resultat = self.rattacher("Carabidae sp.")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.TROUVE, "184615"))

    def test_faute_dans_un_nom_de_rang_superieur_signalee(self):
        resultat = self.rattacher("Chiropterra")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.CORRIGE, "190545"))

    def test_synonyme_de_rang_different(self):
        resultat = self.rattacher("Dactylorhiza maculata subsp. fuchsii")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.SYNONYME, "94257"))

    def test_nom_inconnu(self):
        faux = FauxTaxref()
        resultat = self.rattacher("Nom inexistant zzz", faux)
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.NON_TROUVE, None))
        # Un nom de plusieurs mots n'est pas cherché dans les rangs supérieurs.
        self.assertEqual(faux.mots_cherches, [])

    def test_cf_signale_mais_non_interprete(self):
        resultat = self.rattacher("Carex cf. flacca")
        self.assertEqual(resultat.resultat, cn.NON_TROUVE)
        self.assertIn("« cf. »", resultat.detail)

    def test_reponse_invalide_interrompt(self):
        sans_liste = FauxTaxref()
        sans_liste.charger_url = lambda url: {"_links": {}}
        with self.assertRaisesRegex(ValueError, "Réponse TAXREF invalide"):
            self.rattacher("Lyrurus tetrix", sans_liste)

        sans_cd_ref = FauxTaxref(approches={"Lyrurus tetrix": [dict(LYRURUS, referenceId=None)]})
        with self.assertRaisesRegex(ValueError, "CD_REF absent"):
            self.rattacher("Lyrurus tetrix", sans_cd_ref)

    def test_recherche_exacte_incomplete_interrompt(self):
        faux = FauxTaxref()
        reponse_complete = faux.charger_url

        def page_partielle(url):
            reponse = reponse_complete(url)
            if "page" in reponse:
                reponse["page"]["totalElements"] += 1
            return reponse

        faux.charger_url = page_partielle
        with self.assertRaisesRegex(ValueError, "trop large"):
            self.rattacher("Chiroptera", faux)


class RattachementNomVernaculaireTest(unittest.TestCase):
    """Rattachement d'un nom vernaculaire (rattacher_nom_vernaculaire), sur un faux TAXREF."""

    def rattacher(self, nom, faux=None, **presence):
        faux = faux or FauxTaxref()
        with faux.remplacer_api():
            return cn.rattacher_nom_vernaculaire(nom, **presence)

    def test_nom_identique_et_mot_soude(self):
        faux = FauxTaxref()
        resultat = self.rattacher("Rouge-gorge familier", faux)
        self.assertEqual(
            (resultat.resultat, resultat.cd_ref, resultat.detail), (cn.TROUVE, "4001", "")
        )
        # TAXREF écrit « Rougegorge » : second essai avec les deux mots soudés.
        self.assertEqual(
            faux.noms_vernaculaires_cherches, ["Rouge-gorge familier", "Rougegorge familier"]
        )

    def test_espece_preferee_a_sa_sous_espece_sans_signalement(self):
        resultat = self.rattacher("grenouille ROUSSE")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.TROUVE, "351"))
        self.assertIn(
            "357 Rana temporaria temporaria Linnaeus, 1758 (Sous-Espèce, Animaux) : "
            "rang inférieur, inclus dans le taxon 351",
            resultat.detail,
        )
        # « Grenouille rousse du Canigou » contient le nom sans lui être identique.
        self.assertNotIn("canigonensis", resultat.detail)

    def test_espece_preferee_a_son_genre_et_signalee(self):
        faux = FauxTaxref(noms_vernaculaires={"myrtille": [VACCINIUM, MYRTILLE]})
        resultat = self.rattacher("Myrtille", faux)
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AUTRE_SENS, "128345"))
        self.assertIn(
            "198842 Vaccinium L., 1753 (Genre, Plantes) : rang supérieur, qui "
            "contient l'espèce 128345",
            resultat.detail,
        )

    def test_seul_taxon_present_en_metropole_retenu_et_signale(self):
        resultat = self.rattacher("Merle noir")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AUTRE_SENS, "4117"))
        self.assertIn(
            "520920 Aplonis striata striata (Gmelin, 1788) (Sous-Espèce, Animaux) : "
            "non présent en France métropolitaine selon TAXREF",
            resultat.detail,
        )
        # Myrtille : le genre écarté, puis l'espèce d'outre-mer absente de métropole ; chaque
        # taxon écarté porte sa propre raison (le genre, lui, est présent en métropole).
        resultat = self.rattacher("Myrtille")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AUTRE_SENS, "128345"))
        self.assertIn(
            "198842 Vaccinium L., 1753 (Genre, Plantes) : rang supérieur, qui "
            "contient l'espèce 128345",
            resultat.detail,
        )
        self.assertIn(
            "630987 Gaultheria domingensis Urb., 1902 (Espèce, Plantes) : non "
            "présent en France métropolitaine selon TAXREF",
            resultat.detail,
        )
        # « Noctuelle de la Myrtille » contient le nom sans lui être identique.
        self.assertNotIn("Anarta myrtilli", resultat.detail)

    def test_seul_taxon_present_sur_le_territoire_choisi(self):
        # Statuts réels (TAXREF, 12/12/2026) : en Nouvelle-Calédonie, le Stourne calédonien
        # est endémique (« E ») et la présence du merle n'est pas renseignée.
        faux = FauxTaxref(
            noms_vernaculaires={"merle noir": [dict(TURDUS, nc=None), dict(APLONIS, nc="E")]}
        )
        resultat = self.rattacher(
            "Merle noir", faux, code_presence="nc", nom_presence="en Nouvelle-Calédonie"
        )
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AUTRE_SENS, "520920"))
        self.assertIn(
            "4117 Turdus merula Linnaeus, 1758 (Espèce, Animaux) : présence en "
            "Nouvelle-Calédonie non renseignée dans TAXREF",
            resultat.detail,
        )
        # En Guadeloupe : le genre écarté, puis la myrtille de métropole, dont la présence
        # n'y est pas renseignée ; la Myrtille des hauts y est présente (« P »).
        faux = FauxTaxref(
            noms_vernaculaires={
                "myrtille": [
                    dict(VACCINIUM, gua="P"),
                    dict(MYRTILLE, gua=None),
                    dict(GAULTHERIA, gua="P"),
                    NOCTUELLE,
                ]
            }
        )
        resultat = self.rattacher(
            "Myrtille", faux, code_presence="gua", nom_presence="en Guadeloupe"
        )
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AUTRE_SENS, "630987"))
        self.assertIn(
            "198842 Vaccinium L., 1753 (Genre, Plantes) : rang supérieur, qui "
            "contient l'espèce 128345",
            resultat.detail,
        )
        self.assertIn(
            "128345 Vaccinium myrtillus L., 1753 (Espèce, Plantes) : présence en "
            "Guadeloupe non renseignée dans TAXREF",
            resultat.detail,
        )

    def test_nom_principal_d_un_seul_taxon_retenu_et_signale(self):
        resultat = self.rattacher("Gobemouche gris")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AUTRE_SENS, "4319"))
        self.assertIn(
            "2080 Menemerus bivittatus (Dufour, 1831) (Espèce, Animaux) : ce n'est "
            "pas son nom vernaculaire principal",
            resultat.detail,
        )
        # Citron : la variété du citronnier écartée, puis le nom principal du papillon.
        resultat = self.rattacher("Citron")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AUTRE_SENS, "54417"))
        self.assertIn(
            "971038 Citrus x limon var. limon (L.) Burm.f., 1768 (Variété, Plantes) : "
            "rang inférieur, inclus dans le taxon 91809",
            resultat.detail,
        )
        self.assertIn(
            "91809 Citrus x limon (L.) Burm.f., 1768 (Espèce, Plantes) : ce n'est "
            "pas son nom vernaculaire principal",
            resultat.detail,
        )

    def test_homonymes_non_rattaches_avec_les_candidats(self):
        resultat = self.rattacher("Souci")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AMBIGU, None))
        self.assertIn(
            "641941 Colias crocea (Geoffroy in Fourcroy, 1785) (Espèce, Animaux)", resultat.detail
        )
        self.assertIn("190178 Calendula L., 1753 (Genre, Plantes)", resultat.detail)
        self.assertIn("nom scientifique", resultat.detail)

    def test_liste_de_noms_recopiee_de_taxref(self):
        faux = FauxTaxref()
        resultat = self.rattacher("Citron (Le), Limon (Le), Piéride du Nerprun (La)", faux)
        self.assertEqual(
            (resultat.resultat, resultat.cd_ref, resultat.detail), (cn.TROUVE, "54417", "")
        )
        self.assertEqual(faux.noms_vernaculaires_cherches, ["Citron"])

        # Liste d'une autre version de TAXREF : rattachée par son premier nom.
        resultat = self.rattacher("Citron (Le), Limon (Le)")
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.AUTRE_SENS, "54417"))
        self.assertIn("Liste de noms différente", resultat.detail)

    def test_texte_cherche_sans_apostrophe_ni_article(self):
        faux = FauxTaxref()
        resultat = self.rattacher(
            "Cuivré de la Verge-d'or (Le), Cuivré satiné (Le), Argus satiné (Le), "
            "Verge-d'or (La), Lycène de la Verge-d'or (Le), Polyomate de la Verge-d'or",
            faux,
        )
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.TROUVE, "219750"))
        self.assertEqual(faux.noms_vernaculaires_cherches, ["Cuivré de la Verge-d or"])

    def test_nom_inconnu(self):
        faux = FauxTaxref()
        resultat = self.rattacher("Papillon", faux)
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.NON_TROUVE, None))
        self.assertIn("Aucun taxon TAXREF ne porte ce nom vernaculaire", resultat.detail)
        self.assertEqual(faux.noms_vernaculaires_cherches, ["Papillon"])
        resultat = self.rattacher(" (La) ")
        self.assertEqual(resultat.resultat, cn.NON_TROUVE)

    def test_nom_trop_general_non_rattache_sans_arreter(self):
        faux = FauxTaxref()
        reponse_complete = faux.charger_url

        def page_partielle(url):
            reponse = reponse_complete(url)
            reponse["page"]["totalElements"] = 6000
            return reponse

        faux.charger_url = page_partielle
        resultat = self.rattacher("Papillon", faux)
        self.assertEqual((resultat.resultat, resultat.cd_ref), (cn.NON_TROUVE, None))
        self.assertIn("Nom trop général", resultat.detail)

    def test_refus_du_serveur_explique(self):
        faux = FauxTaxref()

        def refus(url):
            raise cn.ErreurTaxref(403, "<!DOCTYPE html>")

        faux.charger_url = refus
        with self.assertRaisesRegex(ValueError, "refusé la recherche du nom « Merle noir »"):
            self.rattacher("Merle noir", faux)

        def panne(url):
            raise cn.ErreurTaxref(500, "Erreur interne")

        faux.charger_url = panne
        with self.assertRaises(cn.ErreurTaxref):
            self.rattacher("Merle noir", faux)


class ColonneDeNomsTest(unittest.TestCase):
    """Colonne de noms scientifiques (rattacher_noms) : CD_REF, feuille et message."""

    def rattacher(self, entree, faux=None, progression=None):
        faux = faux or FauxTaxref()
        with faux.remplacer_api():
            return cn.rattacher_noms(entree, "nom", cn.TYPE_NOMS_SCIENTIFIQUES, progression)

    def test_colonne_complete(self):
        entree = pd.DataFrame(
            {
                "nom": [
                    "Lyrurus tetrix",
                    " lyrurus  TETRIX",
                    "Tetrao tetrix",
                    "Prunella",
                    None,
                    "  ",
                    "Lyrurus tetrx",
                    "Dactylorhiza maculata subsp. fuchsii",
                    "Nom inexistant zzz",
                    "Lyrurus tetrix",
                ],
                "commune": list("ABCDEFGHIJ"),
            }
        )
        avant = entree.copy()
        faux = FauxTaxref()
        progression = SignalEnregistre()
        donnees, colonne, correspondance, message = self.rattacher(entree, faux, progression)

        # Une seule recherche par nom, quelles que soient les majuscules et les espaces.
        self.assertEqual(faux.termes_cherches.count("Lyrurus tetrix"), 1)
        self.assertNotIn("lyrurus TETRIX", faux.termes_cherches)
        # Les fiches des CD_REF retenus sont lues en une fois.
        self.assertEqual(faux.fiches_demandees, [["2962", "94257"]])

        # Données d'origine intactes ; une colonne technique de CD_REF en plus.
        pd.testing.assert_frame_equal(entree, avant)
        self.assertEqual(colonne, "_cd_ref_rattache")
        pd.testing.assert_frame_equal(donnees.drop(columns=[colonne]), avant)
        self.assertEqual(
            donnees[colonne].where(donnees[colonne].notna(), None).tolist(),
            ["2962", "2962", "2962", None, None, None, "2962", "94257", None, "2962"],
        )
        self.assertEqual(progression.valeurs[-1], 100)

        # Problèmes en tête, puis ordre alphabétique.
        self.assertEqual(
            correspondance.columns.tolist(),
            [
                "Nom d'entrée",
                "Nombre de lignes",
                "CD_REF retenu",
                "Nom scientifique",
                "Nom vernaculaire",
                "Rang",
                "Résultat",
                "Détail",
            ],
        )
        self.assertEqual(
            correspondance["Nom d'entrée"].tolist(),
            [
                "Nom inexistant zzz",
                "Prunella",
                "Lyrurus tetrx",
                "Dactylorhiza maculata subsp. fuchsii",
                "Tetrao tetrix",
                "Lyrurus tetrix",
                "lyrurus TETRIX",
            ],
        )
        self.assertEqual(
            correspondance["Résultat"].tolist(),
            [cn.NON_TROUVE, cn.AMBIGU, cn.CORRIGE, cn.SYNONYME, cn.SYNONYME, cn.TROUVE, cn.TROUVE],
        )
        lignes = correspondance.set_index("Nom d'entrée")
        self.assertEqual(lignes.loc["Lyrurus tetrix", "Nombre de lignes"], 2)
        # Nom et rang du taxon de référence, pas ceux du synonyme (une sous-espèce).
        self.assertEqual(
            lignes.loc[
                "Dactylorhiza maculata subsp. fuchsii", ["Nom scientifique", "Rang"]
            ].tolist(),
            ["Dactylorhiza fuchsii (Druce) Soó, 1962", "Espèce"],
        )

        self.assertIn("sur 7 noms différents : 2 noms non rattachés", message)
        self.assertIn("1 nom rattaché après correction", message)
        self.assertIn(
            "- « Lyrurus tetrx » : orthographe corrigée en Lyrurus tetrix "
            "(Linnaeus, 1758), à vérifier",
            message,
        )
        self.assertIn("- « Prunella » : ambigu, non rattaché", message)

    def test_autre_sens_en_tete_de_feuille_et_dans_le_message(self):
        entree = pd.DataFrame({"nom": ["Lyrurus tetrix", "Bufo bufo", "Bufo bufo"]})
        donnees, colonne, correspondance, message = self.rattacher(entree)
        self.assertEqual(donnees[colonne].tolist(), ["2962", "259", "259"])
        premiere = correspondance.iloc[0]
        self.assertEqual(
            premiere[
                [
                    "Nom d'entrée",
                    "Nombre de lignes",
                    "CD_REF retenu",
                    "Nom scientifique",
                    "Résultat",
                ]
            ].tolist(),
            ["Bufo bufo", 2, "259", "Bufo bufo (Linnaeus, 1758)", cn.AUTRE_SENS],
        )
        self.assertIn("1 nom rattaché malgré un autre sens possible", message)
        self.assertIn(
            "- « Bufo bufo » : rattaché à Bufo bufo (Linnaeus, 1758), autre sens "
            "possible, à vérifier",
            message,
        )

    def test_sans_probleme_pas_de_message(self):
        entree = pd.DataFrame({"nom": ["Lyrurus tetrix", "Tetrao tetrix"]})
        _, _, correspondance, message = self.rattacher(entree)
        self.assertIsNone(message)
        # La feuille existe toujours, pour la traçabilité.
        self.assertEqual(len(correspondance), 2)

    def test_aucun_nom_rattache_interrompt(self):
        entree = pd.DataFrame({"nom": ["Nom inexistant zzz", "Prunella"]})
        with self.assertRaisesRegex(ValueError, "Aucun des 2 noms"):
            self.rattacher(entree)
        with self.assertRaisesRegex(ValueError, "aucun nom"):
            self.rattacher(pd.DataFrame({"nom": [None, "  "]}))

    def test_colonne_technique_sans_ecraser_une_colonne(self):
        entree = pd.DataFrame({"nom": ["Lyrurus tetrix"], "_cd_ref_rattache": ["à garder"]})
        donnees, colonne, _, _ = self.rattacher(entree)
        self.assertEqual(colonne, "_cd_ref_rattache_")
        self.assertEqual(donnees["_cd_ref_rattache"].tolist(), ["à garder"])

    def test_message_limite_a_dix_noms(self):
        noms = [f"Nom inexistant {numero}" for numero in range(12)] + ["Lyrurus tetrix"]
        approches = dict(APPROCHES, **{nom: [] for nom in noms[:-1]})
        _, _, _, message = self.rattacher(
            pd.DataFrame({"nom": noms}), FauxTaxref(approches=approches)
        )
        self.assertEqual(message.count("\n- « "), 10)
        self.assertIn("- et 2 autres : voir la feuille.", message)

    def test_contenu_inattendu_refuse(self):
        with self.assertRaisesRegex(ValueError, "Contenu de colonne inattendu"):
            cn.rattacher_noms(pd.DataFrame({"nom": ["Lyrurus tetrix"]}), "nom", "autre")


class ColonneDeNomsVernaculairesTest(unittest.TestCase):
    """Colonne de noms vernaculaires (rattacher_noms) : CD_REF et feuille."""

    def rattacher(self, entree, faux=None):
        faux = faux or FauxTaxref()
        with faux.remplacer_api():
            return cn.rattacher_noms(entree, "nom", cn.TYPE_NOMS_VERNACULAIRES)

    def test_colonne_complete(self):
        entree = pd.DataFrame(
            {
                "nom": [
                    "Merle noir",
                    "merle  NOIR",
                    "Grenouille rousse",
                    "Souci",
                    "Papillon",
                    "Rouge-gorge familier",
                    None,
                    "Citron (Le), Limon (Le), Piéride du Nerprun (La)",
                    "Mèrle noir",
                ]
            }
        )
        avant = entree.copy()
        faux = FauxTaxref()
        donnees, colonne, correspondance, message = self.rattacher(entree, faux)

        # Une seule recherche pour les trois écritures du merle.
        self.assertEqual(faux.noms_vernaculaires_cherches.count("Merle noir"), 1)
        self.assertEqual(faux.fiches_demandees, [["351", "4001", "4117", "54417"]])
        pd.testing.assert_frame_equal(donnees.drop(columns=[colonne]), avant)
        self.assertEqual(
            donnees[colonne].where(donnees[colonne].notna(), None).tolist(),
            ["4117", "4117", "351", None, None, "4001", None, "54417", "4117"],
        )

        self.assertEqual(
            correspondance["Nom d'entrée"].tolist(),
            [
                "Papillon",
                "Souci",
                "Merle noir",
                "merle NOIR",
                "Mèrle noir",
                "Citron (Le), Limon (Le), Piéride du Nerprun (La)",
                "Grenouille rousse",
                "Rouge-gorge familier",
            ],
        )
        self.assertEqual(
            correspondance["Résultat"].tolist(),
            [
                cn.NON_TROUVE,
                cn.AMBIGU,
                cn.AUTRE_SENS,
                cn.AUTRE_SENS,
                cn.AUTRE_SENS,
                cn.TROUVE,
                cn.TROUVE,
                cn.TROUVE,
            ],
        )
        lignes = correspondance.set_index("Nom d'entrée")
        self.assertEqual(
            lignes.loc[
                "Rouge-gorge familier", ["CD_REF retenu", "Nom scientifique", "Nom vernaculaire"]
            ].tolist(),
            ["4001", "Erithacus rubecula (Linnaeus, 1758)", "Rougegorge familier"],
        )

        self.assertIn("sur 8 noms différents : 2 noms non rattachés", message)
        self.assertIn("3 noms rattachés malgré un autre sens possible", message)
        self.assertIn(
            "- « Merle noir » : rattaché à Turdus merula Linnaeus, 1758, autre sens "
            "possible, à vérifier",
            message,
        )

    def test_aucun_nom_rattache_interrompt(self):
        with self.assertRaisesRegex(ValueError, "Aucun des 2 noms.*noms vernaculaires"):
            self.rattacher(pd.DataFrame({"nom": ["Papillon", "Souci"]}))

    def test_presence_sur_le_territoire_choisi(self):
        faux = FauxTaxref(
            noms_vernaculaires={"merle noir": [dict(TURDUS, nc=None), dict(APLONIS, nc="E")]}
        )
        entree = pd.DataFrame({"nom": ["Merle noir"]})
        with faux.remplacer_api():
            donnees, colonne, correspondance, _ = cn.rattacher_noms(
                entree, "nom", cn.TYPE_NOMS_VERNACULAIRES, region="Nouvelle-Calédonie"
            )
        self.assertEqual(donnees[colonne].tolist(), ["520920"])
        self.assertIn(
            "présence en Nouvelle-Calédonie non renseignée dans TAXREF",
            correspondance["Détail"].iloc[0],
        )
        with self.assertRaisesRegex(ValueError, "'Atlantide' est inconnu"):
            cn.rattacher_noms(entree, "nom", cn.TYPE_NOMS_VERNACULAIRES, region="Atlantide")


class PresenceDuChoixTest(unittest.TestCase):
    """Champ TAXREF de présence qui départage les noms vernaculaires, selon le choix."""

    def test_metropole_ou_territoire(self):
        metropole = ("fr", "en France métropolitaine")
        self.assertEqual(cn.presence_du_choix("Rhône-Alpes"), metropole)
        self.assertEqual(cn.presence_du_choix(None), metropole)
        self.assertEqual(cn.presence_du_choix("Guadeloupe"), ("gua", "en Guadeloupe"))
        self.assertEqual(cn.presence_du_choix("TAAF – Terre-Adélie"), ("ta", "en Terre-Adélie"))

    def test_nom_inconnu_refuse(self):
        with self.assertRaisesRegex(ValueError, "'Atlantide' est inconnu"):
            cn.presence_du_choix("Atlantide")


class ExportTest(unittest.TestCase):
    """Ordre des feuilles du fichier Excel, avec ou sans « Correspondance des noms »."""

    def test_feuilles_dans_l_ordre(self):
        statuts = pd.DataFrame({"taxon_referenceId": ["2962"]})
        correspondance = pd.DataFrame(
            {
                "Nom d'entrée": ["Tetrao tetrix"],
                "Détail": ["Synonyme : « Tetrao tetrix Linnaeus, 1758 »"],
            }
        )
        controle = pd.DataFrame({"CD_REF": ["2962"], "Problème": ["Exemple"]})
        cas = [
            (None, None, ["Statuts"]),
            (correspondance, None, ["Statuts", "Correspondance des noms"]),
            (correspondance, controle, ["Statuts", "Correspondance des noms", "Contrôle TAXREF"]),
        ]
        with tempfile.TemporaryDirectory() as dossier:
            for numero, (feuille_noms, feuille_controle, attendu) in enumerate(cas):
                chemin = os.path.join(dossier, f"sortie{numero}.xlsx")
                enregistrer_excel(statuts, chemin, 18, feuille_controle, feuille_noms)
                classeur = load_workbook(chemin)
                self.assertEqual(classeur.sheetnames, attendu)
                if feuille_noms is not None:
                    feuille = classeur["Correspondance des noms"]
                    self.assertEqual(feuille["A2"].value, "Tetrao tetrix")
                    self.assertTrue(feuille["B2"].alignment.wrap_text)


class FenetreColonneEtContenuTest(unittest.TestCase):
    """Fenêtre « Choix de la colonne » : colonne des taxons, contenu, colonnes à recopier.

    Le contenu est proposé d'après les valeurs de la colonne, de nouveau à chaque
    changement de colonne.
    """

    @staticmethod
    def bouton(fenetre, type_entree):
        return next(bouton for bouton, valeur in fenetre.boutons.items() if valeur == type_entree)

    @staticmethod
    def coches(fenetre):
        return [
            type_entree for bouton, type_entree in fenetre.boutons.items() if bouton.isChecked()
        ]

    def test_contenu_propose_coche_et_choix_exclusif(self):
        fenetre = FenetreChoixColonne(pd.DataFrame({"cd_ref": [2962, 61098]}))
        self.assertEqual(len(fenetre.boutons), 3)
        self.assertEqual(self.coches(fenetre), [cn.TYPE_IDENTIFIANTS])

        self.bouton(fenetre, cn.TYPE_NOMS_SCIENTIFIQUES).click()
        self.assertEqual(self.coches(fenetre), [cn.TYPE_NOMS_SCIENTIFIQUES])
        fenetre.valider()
        self.assertEqual(
            (fenetre.colonne_choisie, fenetre.type_entree), ("cd_ref", cn.TYPE_NOMS_SCIENTIFIQUES)
        )
        self.assertEqual(fenetre.result(), QDialog.Accepted)

    def test_premieres_valeurs_et_proposition_suivent_la_colonne(self):
        entree = pd.DataFrame(
            {
                "cd_ref": [2962, 61098, 2962, 259, 4117, 351, 70000, 61098, 1],
                "taxon": [
                    None,
                    " Lyrurus tetrix ",
                    "Lyrurus tetrix",
                    "",
                    "Capra ibex",
                    "Tetrao tetrix",
                    "Prunella",
                    "Bufo bufo",
                    "Myotis",
                ],
                "nom_vernaculaire": ["Merle noir", "Souci (Le)"] + [None] * 7,
            }
        )
        fenetre = FenetreChoixColonne(entree)
        self.assertEqual(
            fenetre.apercu.text(),
            "Premières valeurs : « 2962 » ; « 61098 » ; « 259 » ; « 4117 » ; « 351 »",
        )
        self.assertEqual(self.coches(fenetre), [cn.TYPE_IDENTIFIANTS])

        # Cinq premières valeurs différentes, sans espaces autour ni cellules vides.
        fenetre.liste_colonnes.setCurrentText("taxon")
        self.assertEqual(
            fenetre.apercu.text(),
            "Premières valeurs : « Lyrurus tetrix » ; "
            "« Capra ibex » ; « Tetrao tetrix » ; "
            "« Prunella » ; « Bufo bufo »",
        )
        self.assertEqual(self.coches(fenetre), [cn.TYPE_NOMS_SCIENTIFIQUES])

        # Le titre de la colonne fait proposer les noms vernaculaires.
        fenetre.liste_colonnes.setCurrentText("nom_vernaculaire")
        self.assertEqual(
            fenetre.apercu.text(), "Premières valeurs : « Merle noir » ; « Souci (Le) »"
        )
        self.assertEqual(self.coches(fenetre), [cn.TYPE_NOMS_VERNACULAIRES])
        fenetre.valider()
        self.assertEqual(
            (fenetre.colonne_choisie, fenetre.type_entree),
            ("nom_vernaculaire", cn.TYPE_NOMS_VERNACULAIRES),
        )

    def test_colonne_vide_et_valeur_longue(self):
        fenetre = FenetreChoixColonne(pd.DataFrame({"vide": [None, None], "nom": ["a", "b"]}))
        self.assertEqual(fenetre.apercu.text(), "Cette colonne est vide.")
        self.assertEqual(premieres_valeurs(pd.Series(["x" * 80])), ["x" * 50])

    def test_colonnes_a_recopier(self):
        fenetre = FenetreChoixColonne(pd.DataFrame({"cd_ref": [2962], "commune": ["A"]}))
        case = next(case for case, nom in fenetre.cases.items() if nom == "commune")
        case.click()
        fenetre.valider()
        self.assertEqual(fenetre.colonnes_a_recopier, {"commune"})

    def test_la_fenetre_renvoie_colonne_colonnes_a_recopier_et_contenu(self):
        class FausseFenetre:
            def __init__(self, donnees):
                self.colonne_choisie, self.colonnes_a_recopier = "taxon", {"commune"}
                self.type_entree = cn.TYPE_NOMS_SCIENTIFIQUES

            def exec_(self):
                return QDialog.Accepted

        with mock.patch.object(questions, "FenetreChoixColonne", FausseFenetre):
            reponse = questions.demander_colonne(pd.DataFrame())
        self.assertEqual(reponse, ("taxon", ["commune"], cn.TYPE_NOMS_SCIENTIFIQUES))


class EnchainementTest(unittest.TestCase):
    """executer_traitement, avec des noms puis avec des identifiants, sans réseau."""

    def lancer(
        self,
        entree,
        colonne,
        type_entree,
        avec_lignes_origine=True,
        tableau=None,
        annuler_pendant=None,
        region="Rhône-Alpes",
        hors_liste=(),
        faux=None,
        bareme=BAREME_FICTIF,
        listes=(None, None),
    ):
        """Lance executer_traitement sur ces données, avec des étapes simulées.

        annuler_pendant : « statuts » ou « enregistrement », moment où « Annuler » est
        cliqué (fil_traitement.annuler). region : la région ou le territoire choisi.
        hors_liste : les types que le filet de sécurité trouve hors de la liste fixe d'un
        territoire. faux : le faux TAXREF des noms et des fiches (FauxTaxref par défaut).
        bareme : le barème des enjeux, None comme s'il n'y avait pas de fichier.
        listes : la feuille « Listes régionales » et la réserve que renvoie le faux
        garder_listes_recentes (les statuts passent sans changement, comme dans le faux
        ajouter_classe_des_taxons).
        Le traitement et la fausse sauvegarde restent dans self.fil_traitement et
        self.sauvegarde, même si le traitement s'arrête par une exception.
        """
        # Toutes les questions sont posées avant le traitement (demander_parametres), qui
        # affiche aussi le rappel des choix vérifié par test_le_terminal_resume_le_traitement :
        # fichier, colonne et contenu, options (région, lignes d'origine et enjeux), fichier
        # de sortie.
        with mock.patch.multiple(
            deroulement,
            obtenir_donnees_entree=lambda: (entree, colonne, type_entree),
            lire_bareme=lambda: bareme,
            demander_options=lambda bareme: (region, avec_lignes_origine),
            demander_fichier_sortie=lambda: "sortie.xlsx",
        ):
            parametres = deroulement.demander_parametres()
        fil_traitement = traitement.TraitementEnArrierePlan(
            parametres, fenetre_attente=mock.Mock()
        )
        self.fil_traitement = fil_traitement
        # L'annulation est un drapeau commun (annulation.py) : rien ne doit en rester après
        # le test.
        self.addCleanup(annulation_demandee.clear)

        if tableau is None:
            # Colonnes du vrai tableau (construire_tableau_statuts) ; seul le Tétras lyre a un
            # statut.
            tableau = pd.DataFrame(
                {
                    "taxon_referenceId": ["2962"],
                    "Nom scientifique": ["Lyrurus tetrix (Linnaeus, 1758)"],
                    "Nom vernaculaire": [None],
                    "PN": ["Article 3"],
                }
            )
        appels = {}

        def faux_charger_statuts(donnees, colonne_ids, types_statuts, progression):
            appels["charger_statuts"] = (donnees.copy(), colonne_ids)
            appels["types_telecharges"] = types_statuts
            if annuler_pendant == "statuts":
                fil_traitement.annuler()
            return tableau, None, "Réserves sur les statuts."

        def faux_ajouter_classe_des_taxons(statuts):
            # Une copie : le test vérifie que c'est elle que reçoit garder_listes_recentes.
            appels["ajouter_classe_des_taxons"] = statuts.copy()
            return appels["ajouter_classe_des_taxons"]

        def faux_garder_listes_recentes(statuts):
            appels["garder_listes_recentes"] = statuts
            return (statuts, *listes)

        def faux_construire_tableau(statuts, types_statuts, mots, separer_saisons=True):
            appels["construire_tableau_statuts"] = (types_statuts, separer_saisons)
            return statuts

        def faux_calcul_enjeux(statuts, donnees, colonne_ids, progression, bareme=None):
            appels["calcul_enjeux"] = colonne_ids
            appels["bareme"] = bareme
            if bareme is None:
                return donnees.assign(taxon_referenceId=donnees[colonne_ids])
            # Enjeu calculé pour le seul taxon qui a des statuts (2962), vide sinon.
            enjeux = donnees[colonne_ids].map(lambda v: "Faible" if str(v) == "2962" else None)
            return donnees.assign(taxon_referenceId=donnees[colonne_ids], Enjeux=enjeux)

        def faux_enjeux_par_taxon(statuts, bareme):
            # Une ligne par taxon : enjeu « Faible » pour chaque taxon ayant un statut.
            appels["enjeux_par_taxon"] = (len(statuts), bareme)
            return statuts.assign(Enjeux="Faible")

        faux = faux or FauxTaxref()
        sauvegarde = mock.Mock()
        if annuler_pendant == "enregistrement":
            sauvegarde.side_effect = lambda *args, **kwargs: fil_traitement.annuler()
        self.sauvegarde = sauvegarde
        with (
            faux.remplacer_api(),
            mock.patch.object(module_identifiants, "charger_fiches_taxons", faux.charger_fiches),
            mock.patch.object(tss, "charger_fiches_taxons", faux.charger_fiches),
            mock.patch.object(enjeux, "charger_fiches_taxons", faux.charger_fiches),
            mock.patch.multiple(
                traitement,
                charger_statuts=faux_charger_statuts,
                filtrer_par_region=lambda entree, region: entree,
                ajouter_classe_des_taxons=faux_ajouter_classe_des_taxons,
                garder_listes_recentes=faux_garder_listes_recentes,
                types_hors_liste=lambda statuts, types_statuts: list(hors_liste),
                construire_tableau_statuts=faux_construire_tableau,
                calcul_enjeux=faux_calcul_enjeux,
                enjeux_par_taxon=faux_enjeux_par_taxon,
                version_taxref_actuelle=lambda: 18,
                enregistrer_excel=sauvegarde,
            ),
        ):
            fil_traitement.executer_traitement()
        return fil_traitement, appels, sauvegarde

    def test_les_etapes_et_l_avancement_s_affichent_dans_la_fenetre(self):
        debut = [
            "Recherche des noms dans TAXREF",
            "Lecture des statuts dans TAXREF",
            "Repérage des genres, familles…",
            "Tri des statuts pour la région Rhône-Alpes",
        ]
        fin = ["Enregistrement du fichier Excel", "Traitement terminé"]
        # Avec un barème, les enjeux sont calculés avec ou sans les lignes d'origine.
        suites = {
            True: ["Calcul des enjeux"],
            False: ["Calcul des enjeux", "Ajout des taxons sans statut"],
        }
        for avec_lignes_origine, milieu in suites.items():
            with self.subTest(avec_lignes_origine=avec_lignes_origine):
                fil_traitement, _, _ = self.lancer(
                    pd.DataFrame({"nom": ["Lyrurus tetrix"]}),
                    "nom",
                    cn.TYPE_NOMS_SCIENTIFIQUES,
                    avec_lignes_origine=avec_lignes_origine,
                )
                fenetre = fil_traitement.fenetre_attente
                etapes = [appel.args[0] for appel in fenetre.afficher_etape.call_args_list]
                self.assertEqual(etapes, debut + milieu + fin)
                # Une seule barre : elle ne recule jamais et finit pleine.
                pourcentages = [
                    appel.args[0] for appel in fenetre.afficher_avancement.call_args_list
                ]
                self.assertEqual(pourcentages, sorted(pourcentages))
                self.assertLess(pourcentages[-2], 100)
                self.assertEqual(
                    fenetre.afficher_avancement.call_args.args, (100, "Temps restant : aucun")
                )

    def test_une_ligne_par_taxon_avec_ou_sans_enjeux_sans_remarque(self):
        # Case décochée : une ligne par taxon. Les enjeux dépendent seulement du barème.
        for bareme in (BAREME_FICTIF, None):
            with self.subTest(bareme=bareme is not None):
                fil_traitement, appels, sauvegarde = self.lancer(
                    pd.DataFrame({"cd_ref": [2962, 61098, 2962]}),
                    "cd_ref",
                    cn.TYPE_IDENTIFIANTS,
                    avec_lignes_origine=False,
                    bareme=bareme,
                )
                self.assertNotIn("calcul_enjeux", appels)  # pas de lecture des synonymes
                exporte = sauvegarde.call_args.args[0]
                self.assertEqual(len(exporte), 2)  # une ligne par taxon
                self.assertIsNone(fil_traitement.remarque_traitement)
                if bareme is None:
                    self.assertNotIn("enjeux_par_taxon", appels)
                    self.assertNotIn("Enjeux", exporte.columns)
                else:
                    # Calculés pour le seul taxon ayant un statut, avec les règles du lieu.
                    self.assertEqual(appels["enjeux_par_taxon"], (1, BAREME_FICTIF))
                    # Le Bouquetin, sans statut, ajouté ensuite, a une case vide.
                    self.assertEqual(exporte["taxon_referenceId"].tolist(), ["2962", "61098"])
                    self.assertEqual(exporte["Enjeux"].iloc[0], "Faible")
                    self.assertTrue(pd.isna(exporte["Enjeux"].iloc[1]))

    def test_synonyme_et_identifiant_absent_n_arretent_pas_le_traitement(self):
        # 2960 est un synonyme de 2962 ; 65002 n'existe pas dans TAXREF (aucune fiche).
        synonyme = {"2960": FICHES["2962"] | {"id": 2960}}
        entree = pd.DataFrame({"cd_nom": [2960, 65002, 61098], "lieu": ["a", "b", "c"]})
        for avec_lignes_origine in (True, False):
            with (
                self.subTest(avec_lignes_origine=avec_lignes_origine),
                mock.patch.dict(FICHES, synonyme),
            ):
                fil_traitement, appels, sauvegarde = self.lancer(
                    entree, "cd_nom", cn.TYPE_IDENTIFIANTS, avec_lignes_origine=avec_lignes_origine
                )
                # Les statuts sont demandés pour les CD_REF, sans l'identifiant absent.
                donnees, colonne = appels["charger_statuts"]
                self.assertEqual(donnees[colonne].dropna().tolist(), ["2962", "61098"])
                feuille = sauvegarde.call_args.kwargs["identifiants"]
                self.assertEqual(feuille["Identifiant du fichier"].tolist(), ["65002", "2960"])
                self.assertIn(
                    "1 identifiant est absent de TAXREF : 65002.",
                    fil_traitement.avertissement_traitement,
                )
                exporte = sauvegarde.call_args.args[0]
                self.assertNotIn("_cd_ref_rattache", exporte.columns)
                if avec_lignes_origine:
                    # Les trois lignes d'origine sont gardées, avec leurs identifiants.
                    self.assertEqual(exporte["cd_nom"].tolist(), [2960, 65002, 61098])
                else:
                    self.assertEqual(exporte["taxon_referenceId"].tolist(), ["2962", "61098"])

    def test_le_lieu_et_la_date_sont_transmis_au_fichier(self):
        entree = pd.DataFrame({"cd_ref": [2962]})
        lieux = {"Rhône-Alpes": "Région", "Guadeloupe": "Territoire"}
        for lieu, type_lieu in lieux.items():
            for avec_lignes_origine in (True, False):
                with self.subTest(lieu=lieu, avec_lignes_origine=avec_lignes_origine):
                    avant = date.today()
                    _, _, sauvegarde = self.lancer(
                        entree,
                        "cd_ref",
                        cn.TYPE_IDENTIFIANTS,
                        avec_lignes_origine=avec_lignes_origine,
                        region=lieu,
                    )
                    informations = sauvegarde.call_args.kwargs["informations"]
                    valeurs = dict(informations.values.tolist())
                    self.assertEqual(valeurs[type_lieu], lieu)
                    # Deux dates possibles si minuit passe pendant le test.
                    self.assertIn(
                        valeurs["Date de la recherche"],
                        {f"{jour:%d/%m/%Y}" for jour in (avant, date.today())},
                    )

    def test_l_enregistrement_commence_est_note(self):
        for avec_lignes_origine in (True, False):
            with self.subTest(avec_lignes_origine=avec_lignes_origine):
                fil_traitement, _, sauvegarde = self.lancer(
                    pd.DataFrame({"cd_ref": [2962]}),
                    "cd_ref",
                    cn.TYPE_IDENTIFIANTS,
                    avec_lignes_origine=avec_lignes_origine,
                )
                sauvegarde.assert_called_once()
                self.assertTrue(fil_traitement.enregistrement_commence)
                self.assertFalse(fil_traitement.annule)

    def test_annuler_arrete_le_traitement_avant_l_etape_suivante_sans_fichier(self):
        for avec_lignes_origine in (True, False):
            with self.subTest(avec_lignes_origine=avec_lignes_origine):
                with self.assertRaisesRegex(TraitementAnnule, "annulé pendant le traitement"):
                    self.lancer(
                        pd.DataFrame({"cd_ref": [2962]}),
                        "cd_ref",
                        cn.TYPE_IDENTIFIANTS,
                        avec_lignes_origine=avec_lignes_origine,
                        annuler_pendant="statuts",
                    )
                self.sauvegarde.assert_not_called()
                self.assertTrue(self.fil_traitement.annule)
                self.assertFalse(self.fil_traitement.enregistrement_commence)
                # Aucune étape ne commence après « Annuler ».
                etapes = [
                    appel.args[0]
                    for appel in self.fil_traitement.fenetre_attente.afficher_etape.call_args_list
                ]
                self.assertEqual(
                    etapes,
                    [
                        "Vérification des identifiants dans TAXREF",
                        "Lecture des statuts dans TAXREF",
                    ],
                )

    def test_annuler_pendant_l_enregistrement_laisse_un_fichier_complet(self):
        # L'enregistrement n'est pas interrompu : le traitement va jusqu'au bout, sans erreur.
        fil_traitement, _, sauvegarde = self.lancer(
            pd.DataFrame({"cd_ref": [2962]}),
            "cd_ref",
            cn.TYPE_IDENTIFIANTS,
            annuler_pendant="enregistrement",
        )
        sauvegarde.assert_called_once()
        self.assertTrue(fil_traitement.annule)
        self.assertTrue(fil_traitement.enregistrement_commence)
        self.assertEqual(
            fil_traitement.fenetre_attente.afficher_etape.call_args.args, ("Traitement terminé",)
        )

    def test_plus_de_500_taxons_avec_statut_puis_ceux_sans_statut(self):
        # 501 taxons ont un statut (le Tétras lyre et 500 identifiants fictifs) ; le
        # Bouquetin (61098), dans le fichier, n'en a pas.
        identifiants = ["2962"] + [str(i) for i in range(1, 501)]
        tableau = pd.DataFrame(
            {
                "taxon_referenceId": identifiants,
                "Nom scientifique": "Nom",
                "Nom vernaculaire": None,
                "PN": "Article 3",
            }
        )
        for avec_lignes_origine in (True, False):
            with self.subTest(avec_lignes_origine=avec_lignes_origine):
                fil_traitement, appels, sauvegarde = self.lancer(
                    pd.DataFrame({"cd_ref": [2962, 61098]}),
                    "cd_ref",
                    cn.TYPE_IDENTIFIANTS,
                    avec_lignes_origine=avec_lignes_origine,
                    tableau=tableau,
                )
                # Le seuil porte sur les seuls taxons ayant un statut ; aucune fenêtre pendant
                # le traitement. Pas de lecture des synonymes, mais les enjeux des 501 taxons
                # sont calculés sur une ligne par taxon, sans limite.
                self.assertNotIn("calcul_enjeux", appels)
                self.assertEqual(appels["enjeux_par_taxon"], (501, BAREME_FICTIF))
                self.assertTrue(fil_traitement.enregistrement_commence)
                exporte = sauvegarde.call_args.args[0]
                self.assertEqual(len(exporte), 502)
                self.assertEqual(
                    exporte.iloc[-1].tolist()[:2], ["61098", "Capra ibex Linnaeus, 1758"]
                )
                # Ni nom vernaculaire, ni statut, ni enjeu pour le Bouquetin.
                self.assertTrue(exporte.iloc[-1, 2:].isna().all())
                if avec_lignes_origine:
                    # Lignes d'origine demandées mais non gardées : dit dans la fenêtre de fin.
                    self.assertEqual(
                        fil_traitement.remarque_traitement,
                        "501 taxons ont au moins un statut dans la région choisie. Au-delà de "
                        "500, les lignes d'origine ne sont pas gardées : le fichier contient une "
                        "ligne par taxon, qu'il ait ou non un statut, sans les autres colonnes de "
                        "votre fichier. Les enjeux sont tout de même calculés.",
                    )
                else:
                    self.assertIsNone(fil_traitement.remarque_traitement)

        # Sans fichier de barème, la remarque ne parle pas d'enjeux.
        fil_traitement, appels, _ = self.lancer(
            pd.DataFrame({"cd_ref": [2962, 61098]}),
            "cd_ref",
            cn.TYPE_IDENTIFIANTS,
            tableau=tableau,
            bareme=None,
        )
        self.assertNotIn("enjeux_par_taxon", appels)
        self.assertIn("dans la région choisie", fil_traitement.remarque_traitement)
        self.assertNotIn("enjeux", fil_traitement.remarque_traitement)

    def test_noms_rattaches_puis_traites_comme_des_cd_ref(self):
        entree = pd.DataFrame({"nom": ["Lyrurus tetrix", "Prunella"], "commune": ["A", "B"]})
        fil_traitement, appels, sauvegarde = self.lancer(entree, "nom", cn.TYPE_NOMS_SCIENTIFIQUES)

        donnees, colonne_ids = appels["charger_statuts"]
        self.assertEqual(colonne_ids, "_cd_ref_rattache")
        self.assertEqual(donnees[colonne_ids].iloc[0], "2962")
        self.assertTrue(pd.isna(donnees[colonne_ids].iloc[1]))  # Prunella, ambigu
        self.assertEqual(appels["calcul_enjeux"], "_cd_ref_rattache")

        exporte, _, _version, _controle, correspondance = sauvegarde.call_args.args
        self.assertEqual(
            exporte.columns.tolist(), ["nom", "commune", "taxon_referenceId", "Enjeux"]
        )
        self.assertEqual(correspondance["Nom d'entrée"].tolist(), ["Prunella", "Lyrurus tetrix"])
        self.assertTrue(
            fil_traitement.avertissement_traitement.startswith("Rattachement des noms")
        )
        self.assertTrue(
            fil_traitement.avertissement_traitement.endswith("\n\nRéserves sur les statuts.")
        )

    def test_noms_vernaculaires_rattaches_puis_traites_comme_des_cd_ref(self):
        entree = pd.DataFrame({"nom_vernaculaire": ["Merle noir", "Souci"], "commune": ["A", "B"]})
        fil_traitement, appels, sauvegarde = self.lancer(
            entree, "nom_vernaculaire", cn.TYPE_NOMS_VERNACULAIRES
        )

        donnees, colonne_ids = appels["charger_statuts"]
        self.assertEqual(colonne_ids, "_cd_ref_rattache")
        self.assertEqual(donnees[colonne_ids].iloc[0], "4117")
        self.assertTrue(pd.isna(donnees[colonne_ids].iloc[1]))  # Souci, ambigu
        exporte, _, _, _, correspondance = sauvegarde.call_args.args
        self.assertEqual(
            exporte.columns.tolist(),
            ["nom_vernaculaire", "commune", "taxon_referenceId", "Enjeux"],
        )
        self.assertEqual(correspondance["Nom d'entrée"].tolist(), ["Souci", "Merle noir"])
        self.assertTrue(
            fil_traitement.avertissement_traitement.startswith("Rattachement des noms")
        )

    def test_noms_vernaculaires_departages_selon_le_territoire(self):
        # Statuts réels : le Stourne calédonien est endémique de Nouvelle-Calédonie.
        faux = FauxTaxref(
            noms_vernaculaires={"merle noir": [dict(TURDUS, nc=None), dict(APLONIS, nc="E")]}
        )
        _, appels, _ = self.lancer(
            pd.DataFrame({"nom": ["Merle noir"]}),
            "nom",
            cn.TYPE_NOMS_VERNACULAIRES,
            region="Nouvelle-Calédonie",
            faux=faux,
        )
        donnees, colonne_ids = appels["charger_statuts"]
        self.assertEqual(donnees[colonne_ids].tolist(), ["520920"])

    def test_metropole_tous_les_types_saisons_separees_et_enjeux(self):
        _, appels, _ = self.lancer(
            pd.DataFrame({"cd_ref": [2962]}), "cd_ref", cn.TYPE_IDENTIFIANTS
        )
        self.assertEqual(appels["types_telecharges"], TYPES_STATUTS)
        self.assertEqual(appels["construire_tableau_statuts"], (TYPES_STATUTS, True))
        # Les règles de la métropole (Bareme.pour_le_lieu), soit tout ce barème fictif.
        self.assertEqual(appels["bareme"], BAREME_FICTIF)

    def test_metropole_sans_bareme_lignes_d_origine_sans_enjeux(self):
        entree = pd.DataFrame({"cd_ref": [2962, 61098], "commune": ["A", "B"]})
        with self.assertLogs(level="INFO") as journal:
            fil_traitement, appels, sauvegarde = self.lancer(
                entree, "cd_ref", cn.TYPE_IDENTIFIANTS, bareme=None
            )
        # Mêmes statuts et mêmes colonnes qu'avec un barème, sans la colonne « Enjeux ».
        self.assertEqual(appels["construire_tableau_statuts"], (TYPES_STATUTS, True))
        self.assertIsNone(appels["bareme"])
        exporte = sauvegarde.call_args.args[0]
        self.assertEqual(exporte.columns.tolist(), ["cd_ref", "commune", "taxon_referenceId"])
        etapes = [
            appel.args[0] for appel in fil_traitement.fenetre_attente.afficher_etape.call_args_list
        ]
        self.assertIn("Rattachement aux lignes d'origine", etapes)
        self.assertNotIn("Calcul des enjeux", etapes)
        messages = [message.getMessage() for message in journal.records]
        self.assertIn("Lignes d'origine : oui", messages)
        self.assertIn("Enjeux : non (pas de fichier bareme_enjeux.json)", messages)

    def test_territoire_d_outre_mer_lignes_d_origine_sans_enjeux(self):
        entree = pd.DataFrame({"cd_ref": [2962, 61098], "commune": ["A", "B"]})
        with self.assertLogs(level="INFO") as journal:
            fil_traitement, appels, sauvegarde = self.lancer(
                entree, "cd_ref", cn.TYPE_IDENTIFIANTS, region="Guadeloupe"
            )
        # Les types de l'outre-mer téléchargés, Protection COM comprise ; seule la liste fixe
        # du territoire est affichée, sans séparer les saisons.
        self.assertEqual(appels["types_telecharges"], list(TYPES_TELECHARGES_OUTRE_MER))
        self.assertEqual(
            appels["construire_tableau_statuts"],
            (list(TERRITOIRES_OUTRE_MER["Guadeloupe"].types_statuts), False),
        )
        # Lignes d'origine gardées, sans colonne « Enjeux ».
        self.assertIsNone(appels["bareme"])
        exporte = sauvegarde.call_args.args[0]
        self.assertEqual(exporte.columns.tolist(), ["cd_ref", "commune", "taxon_referenceId"])
        etapes = [
            appel.args[0] for appel in fil_traitement.fenetre_attente.afficher_etape.call_args_list
        ]
        self.assertIn("Tri des statuts pour le territoire Guadeloupe", etapes)
        self.assertIn("Rattachement aux lignes d'origine", etapes)
        self.assertNotIn("Calcul des enjeux", etapes)
        lignes = [message.getMessage() for message in journal.records]
        self.assertIn("Territoire : Guadeloupe", lignes)
        self.assertIn("Lignes d'origine : oui", lignes)
        self.assertIn(
            "Enjeux : non (pas de règles pour ce territoire dans bareme_enjeux.json)", lignes
        )
        # Aucun type hors de la liste fixe : pas de réserve en plus.
        self.assertEqual(fil_traitement.avertissement_traitement, "Réserves sur les statuts.")

    def test_territoire_avec_ses_regles_enjeux_calcules(self):
        entree = pd.DataFrame({"cd_ref": [2962, 61098], "commune": ["A", "B"]})
        fil_traitement, appels, sauvegarde = self.lancer(
            entree,
            "cd_ref",
            cn.TYPE_IDENTIFIANTS,
            region="La Réunion",
            bareme=BAREME_FICTIF_OUTRE_MER,
        )
        # Seules les règles de La Réunion sont appliquées, au tableau du territoire.
        self.assertEqual(appels["bareme"], BAREME_FICTIF_OUTRE_MER.pour_le_lieu("La Réunion"))
        self.assertEqual(appels["bareme"].groupes, BAREME_FICTIF_OUTRE_MER.outre_mer["La Réunion"])
        self.assertEqual(
            appels["construire_tableau_statuts"],
            (list(TERRITOIRES_OUTRE_MER["La Réunion"].types_statuts), False),
        )
        etapes = [
            appel.args[0] for appel in fil_traitement.fenetre_attente.afficher_etape.call_args_list
        ]
        self.assertIn("Calcul des enjeux", etapes)
        self.assertIn("Enjeux", sauvegarde.call_args.args[0].columns)

    def test_lieu_sans_regles_dans_le_bareme_pas_d_enjeux(self):
        sans_metropole = Bareme(BAREME_FICTIF.niveaux, [], BAREME_FICTIF_OUTRE_MER.outre_mer)
        cas = {
            "Guadeloupe": BAREME_FICTIF_OUTRE_MER,  # territoire absent de « outre_mer »
            "Rhône-Alpes": sans_metropole,  # barème sans règles de métropole
        }
        for region, bareme in cas.items():
            with self.subTest(region):
                fil_traitement, appels, sauvegarde = self.lancer(
                    pd.DataFrame({"cd_ref": [2962, 61098], "commune": ["A", "B"]}),
                    "cd_ref",
                    cn.TYPE_IDENTIFIANTS,
                    region=region,
                    bareme=bareme,
                )
                # Lignes d'origine gardées, sans colonne « Enjeux ».
                self.assertIsNone(appels["bareme"])
                self.assertNotIn("Enjeux", sauvegarde.call_args.args[0].columns)
                etapes = [
                    appel.args[0]
                    for appel in fil_traitement.fenetre_attente.afficher_etape.call_args_list
                ]
                self.assertIn("Rattachement aux lignes d'origine", etapes)
                self.assertNotIn("Calcul des enjeux", etapes)

    def test_types_hors_liste_signales_dans_les_reserves(self):
        with self.assertLogs(level="INFO") as journal:
            fil_traitement, _, _ = self.lancer(
                pd.DataFrame({"cd_ref": [2962]}),
                "cd_ref",
                cn.TYPE_IDENTIFIANTS,
                region="Guadeloupe",
                hors_liste=["Protection COM"],
            )
        self.assertEqual(
            fil_traitement.avertissement_traitement.split("\n\n"),
            [
                "Réserves sur les statuts.",
                (
                    "Des statuts ont été trouvés pour le territoire Guadeloupe mais ne sont pas "
                    "dans le tableau, car leur type n'est pas dans la liste fixe de ce "
                    "territoire : Protection COM. Cette liste est sans doute à mettre à jour "
                    "dans le programme (modele/territoires_outre_mer.py)."
                ),
            ],
        )
        self.assertIn(
            "  Types hors de la liste fixe du territoire, non affichés : Protection COM.",
            [message.getMessage() for message in journal.records],
        )

    def test_liste_regionale_la_plus_recente_en_metropole_seulement(self):
        feuille = pd.DataFrame({"CD_REF": ["2962"], "Constat": ["Écartée"]})
        reserve = "Réserve sur les listes régionales."
        entree = pd.DataFrame({"cd_ref": [2962]})
        # Métropole : le choix porte sur les statuts de la région ; sa feuille va dans le
        # fichier, sa réserve suit celle des statuts.
        fil_traitement, appels, sauvegarde = self.lancer(
            entree, "cd_ref", cn.TYPE_IDENTIFIANTS, listes=(feuille, reserve)
        )
        self.assertEqual(appels["garder_listes_recentes"]["taxon_referenceId"].tolist(), ["2962"])
        # La classe des taxons (saisons des oiseaux) est lue avant le choix.
        self.assertIs(appels["garder_listes_recentes"], appels["ajouter_classe_des_taxons"])
        self.assertIs(sauvegarde.call_args.kwargs["listes_regionales"], feuille)
        self.assertEqual(
            fil_traitement.avertissement_traitement.split("\n\n"),
            ["Réserves sur les statuts.", reserve],
        )
        # Outre-mer : ni choix, ni feuille, ni réserve.
        fil_traitement, appels, sauvegarde = self.lancer(
            entree, "cd_ref", cn.TYPE_IDENTIFIANTS, region="Guadeloupe", listes=(feuille, reserve)
        )
        self.assertNotIn("garder_listes_recentes", appels)
        self.assertNotIn("ajouter_classe_des_taxons", appels)
        self.assertIsNone(sauvegarde.call_args.kwargs["listes_regionales"])
        self.assertEqual(fil_traitement.avertissement_traitement, "Réserves sur les statuts.")

    def test_plus_de_500_taxons_outre_mer_sans_parler_d_enjeux(self):
        identifiants = ["2962"] + [str(i) for i in range(1, 501)]
        tableau = pd.DataFrame(
            {
                "taxon_referenceId": identifiants,
                "Nom scientifique": "Nom",
                "Nom vernaculaire": None,
                "PN": "Article 3",
            }
        )
        fil_traitement, appels, sauvegarde = self.lancer(
            pd.DataFrame({"cd_ref": [2962, 61098]}),
            "cd_ref",
            cn.TYPE_IDENTIFIANTS,
            tableau=tableau,
            region="Guadeloupe",
        )
        self.assertNotIn("calcul_enjeux", appels)
        self.assertEqual(len(sauvegarde.call_args.args[0]), 502)
        self.assertEqual(
            fil_traitement.remarque_traitement,
            "501 taxons ont au moins un statut dans le territoire choisi. Au-delà de 500, les "
            "lignes d'origine ne sont pas gardées : le fichier contient une ligne par taxon, "
            "qu'il ait ou non un statut, sans les autres colonnes de votre fichier.",
        )

    def test_plus_de_500_taxons_outre_mer_avec_regles_enjeux_calcules(self):
        identifiants = ["2962"] + [str(i) for i in range(1, 501)]
        tableau = pd.DataFrame(
            {
                "taxon_referenceId": identifiants,
                "Nom scientifique": "Nom",
                "Nom vernaculaire": None,
                "PN": "Article 3",
            }
        )
        fil_traitement, appels, _ = self.lancer(
            pd.DataFrame({"cd_ref": [2962, 61098]}),
            "cd_ref",
            cn.TYPE_IDENTIFIANTS,
            tableau=tableau,
            region="La Réunion",
            bareme=BAREME_FICTIF_OUTRE_MER,
        )
        # Lignes d'origine non gardées, mais enjeux calculés avec les règles du territoire.
        self.assertNotIn("calcul_enjeux", appels)
        self.assertEqual(
            appels["enjeux_par_taxon"], (501, BAREME_FICTIF_OUTRE_MER.pour_le_lieu("La Réunion"))
        )
        self.assertTrue(
            fil_traitement.remarque_traitement.endswith(
                "sans les autres colonnes de votre fichier. Les enjeux sont tout de même calculés."
            )
        )

    def test_identifiants_inchanges(self):
        entree = pd.DataFrame({"cd_ref": [2962, 61098]})
        fil_traitement, appels, sauvegarde = self.lancer(entree, "cd_ref", cn.TYPE_IDENTIFIANTS)

        donnees, colonne_ids = appels["charger_statuts"]
        self.assertEqual(colonne_ids, "cd_ref")
        pd.testing.assert_frame_equal(donnees, entree)
        self.assertIsNone(sauvegarde.call_args.args[4])
        self.assertTrue(sauvegarde.call_args.kwargs["supra_specifiques"].empty)
        self.assertEqual(fil_traitement.avertissement_traitement, "Réserves sur les statuts.")

    def test_taxon_supra_specifique_signale(self):
        entree = pd.DataFrame({"cd_ref": [2962, 195005, 195005, 61098]})
        # Le message de fin ne parle pas des taxons supra-spécifiques : seulement des
        # réserves qui peuvent fausser les statuts.
        message = "Réserves sur les statuts."

        fil_traitement, _, sauvegarde = self.lancer(entree, "cd_ref", cn.TYPE_IDENTIFIANTS)
        exporte = sauvegarde.call_args.args[0]
        # Enjeu calculé gardé ; genre Myotis sans enjeu : « À déterminer » ; espèce sans
        # statut : vide, comme avant.
        self.assertEqual(
            exporte["Enjeux"].tolist()[:3], ["Faible", "À déterminer", "À déterminer"]
        )
        self.assertTrue(pd.isna(exporte["Enjeux"].iloc[3]))
        feuille = sauvegarde.call_args.kwargs["supra_specifiques"]
        self.assertEqual(
            feuille[["CD_REF", "Rang", "Nombre de lignes"]].values.tolist(),
            [["195005", "Genre", 2]],
        )
        self.assertEqual(fil_traitement.avertissement_traitement, message)

        # Sans lignes d'origine ni barème : même feuille et même message ; une ligne par
        # taxon, qu'il ait ou non un statut : le genre Myotis et le Bouquetin, sans statut,
        # suivent le Tétras lyre.
        fil_traitement, _, sauvegarde = self.lancer(
            entree, "cd_ref", cn.TYPE_IDENTIFIANTS, avec_lignes_origine=False, bareme=None
        )
        exporte = sauvegarde.call_args.args[0]
        self.assertEqual(
            exporte.columns.tolist(),
            ["taxon_referenceId", "Nom scientifique", "Nom vernaculaire", "PN"],
        )
        self.assertEqual(exporte["taxon_referenceId"].tolist(), ["2962", "195005", "61098"])
        self.assertEqual(
            exporte["Nom scientifique"].tolist()[1:],
            ["Myotis Kaup, 1829", "Capra ibex Linnaeus, 1758"],
        )
        self.assertEqual(exporte["PN"].iloc[0], "Article 3")
        self.assertTrue(exporte["PN"].iloc[1:].isna().all())
        self.assertEqual(
            sauvegarde.call_args.kwargs["supra_specifiques"]["CD_REF"].tolist(), ["195005"]
        )
        self.assertEqual(fil_traitement.avertissement_traitement, message)

        # Une ligne par taxon avec un barème : mêmes règles qu'avec les lignes d'origine.
        # Enjeu calculé gardé ; genre Myotis sans enjeu : « À déterminer » ; espèce sans
        # statut : vide.
        fil_traitement, _, sauvegarde = self.lancer(
            entree, "cd_ref", cn.TYPE_IDENTIFIANTS, avec_lignes_origine=False
        )
        exporte = sauvegarde.call_args.args[0]
        self.assertEqual(exporte["taxon_referenceId"].tolist(), ["2962", "195005", "61098"])
        self.assertEqual(exporte["Enjeux"].tolist()[:2], ["Faible", "À déterminer"])
        self.assertTrue(pd.isna(exporte["Enjeux"].iloc[2]))
        self.assertEqual(fil_traitement.avertissement_traitement, message)

    def test_le_terminal_resume_le_traitement(self):
        def affichage(entree, colonne, type_entree):
            # Messages notés avec logging, qui s'afficheraient dans le terminal.
            with self.assertLogs(level="INFO") as journal:
                fil_traitement, _, _ = self.lancer(entree, colonne, type_entree)
            return fil_traitement, [message.getMessage() for message in journal.records]

        # Identifiants, avec un genre et les enjeux ; la collecte (simulée ici) a ses
        # propres tests.
        fil_traitement, lignes = affichage(
            pd.DataFrame({"cd_ref": [2962, 195005, 195005, 61098]}), "cd_ref", cn.TYPE_IDENTIFIANTS
        )
        self.assertEqual(
            lignes,
            [
                "Colonne choisie : « cd_ref », contenu : identifiants TAXREF",
                "Région : Rhône-Alpes",
                "Lignes d'origine : oui",
                "Enjeux : oui (d'après bareme_enjeux.json)",
                "Fichier de sortie : sortie.xlsx",
                "",
                "Vérification des identifiants dans TAXREF : 3 identifiants.",
                "Repérage des taxons de rang supérieur à l'espèce (genres, familles…) : 1.",
                (
                    "Tri des statuts pour la région Rhône-Alpes : au moins un statut "
                    "retenu pour 1 taxon."
                ),
                "Calcul des enjeux…",
                "Enregistrement du fichier Excel…",
                "Terminé. Fichier enregistré : sortie.xlsx",
                "\nRéserves (également affichées dans la fenêtre de fin) :\n"
                + fil_traitement.avertissement_traitement,
            ],
        )

        # Noms : bilan du rattachement, dans les termes de la feuille.
        _, lignes = affichage(
            pd.DataFrame({"nom": ["Lyrurus tetrix", "Prunella"]}),
            "nom",
            cn.TYPE_NOMS_SCIENTIFIQUES,
        )
        self.assertEqual(lignes[0], "Colonne choisie : « nom », contenu : noms scientifiques")
        self.assertEqual(
            lignes[6:8],
            [
                "Recherche des noms dans TAXREF (cela peut prendre plusieurs minutes)…",
                (
                    "  2 noms différents : 1 « Ambigu, non rattaché », 1 « Trouvé ». Détail dans "
                    "la feuille « Correspondance des noms »."
                ),
            ],
        )


if __name__ == "__main__":
    unittest.main()
