# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne des données des territoires d'outre-mer (territoires_outre_mer.py).

Cohérence des lieux, des champs de présence et des listes fixes de types de statut, et
type « Protection COM » réservé à l'outre-mer.

Les champs de présence sont ceux de la fiche TAXREF (/taxa), relevés le 12/12/2026.

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import sys
import unittest
from collections import Counter
from pathlib import Path

DOSSIER_TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER_TESTS.parent))

from modele.regions import NOUVELLES_REGIONS
from modele.territoires_outre_mer import (
    LIEU_ETAT,
    TERRITOIRES_OUTRE_MER,
    TYPES_TELECHARGES_OUTRE_MER,
)
from modele.types_statuts import (
    PROTECTION_COM,
    PROTECTION_DEPARTEMENTALE,
    TYPES_STATUTS,
    TypeStatut,
)

# Champs de présence par territoire de la fiche TAXREF ; « fr » est la métropole.
CHAMPS_PRESENCE_TAXREF = {"fr", "gf", "gua", "mar", "may", "reu", "spm", "sm", "sb", "nc"}
CHAMPS_PRESENCE_TAXREF |= {"pf", "wf", "epa", "sa", "ta", "cli"}
# Ordre des colonnes de la métropole, avec la protection COM après la départementale.
ORDRE_TYPES = list(TYPES_STATUTS)
ORDRE_TYPES.insert(ORDRE_TYPES.index(PROTECTION_DEPARTEMENTALE) + 1, PROTECTION_COM)


class TerritoiresOutreMerTest(unittest.TestCase):
    """Lieux, champs de présence et listes de types de chaque territoire d'outre-mer."""

    def test_les_quinze_territoires_sont_proposes(self):
        self.assertEqual(len(TERRITOIRES_OUTRE_MER), 15)

    def test_aucun_nom_n_est_deja_celui_d_une_region_de_metropole(self):
        # Régions et territoires seront proposés dans la même liste.
        self.assertFalse(set(TERRITOIRES_OUTRE_MER) & set(NOUVELLES_REGIONS))

    def test_chaque_territoire_a_des_lieux_au_format_taxref(self):
        for nom, territoire in TERRITOIRES_OUTRE_MER.items():
            with self.subTest(territoire=nom):
                self.assertTrue(territoire.lieux)
                self.assertNotIn(LIEU_ETAT, territoire.lieux)  # ajouté pour tous
                self.assertEqual(len(set(territoire.lieux)), len(territoire.lieux))
                for lieu in territoire.lieux:
                    self.assertRegex(lieu, r"^(TER|INSEE[RDT])[0-9]+[A-C]?$")

    def test_seule_la_collectivite_des_taaf_est_commune_a_plusieurs_territoires(self):
        # Garde-fou contre une erreur de recopie d'un territoire à l'autre.
        compte = Counter(
            lieu for territoire in TERRITOIRES_OUTRE_MER.values() for lieu in territoire.lieux
        )
        communs = {lieu for lieu, nombre in compte.items() if nombre > 1}
        self.assertEqual(communs, {"INSEET984"})

    def test_chaque_territoire_a_son_propre_champ_de_presence(self):
        codes = [territoire.code_presence for territoire in TERRITOIRES_OUTRE_MER.values()]
        self.assertEqual(len(set(codes)), len(codes))
        self.assertLessEqual(set(codes), CHAMPS_PRESENCE_TAXREF - {"fr"})
        for nom, territoire in TERRITOIRES_OUTRE_MER.items():
            with self.subTest(territoire=nom):
                self.assertRegex(territoire.nom_presence, r"^(en|à|dans les) \S")

    def test_les_types_sont_connus_sans_doublon_et_dans_l_ordre_des_colonnes(self):
        for nom, territoire in TERRITOIRES_OUTRE_MER.items():
            with self.subTest(territoire=nom):
                types = list(territoire.types_statuts)
                self.assertTrue(types)
                for type_statut in types:
                    self.assertIsInstance(type_statut, TypeStatut)
                    self.assertIn(type_statut, ORDRE_TYPES)
                self.assertEqual(len(set(types)), len(types))
                self.assertEqual(types, sorted(types, key=ORDRE_TYPES.index))

    def test_aucun_territoire_n_a_de_directive_ni_de_liste_rouge_regionale(self):
        # Relevé du 12/12/2026 : TAXREF ne rattache ces statuts qu'à la métropole.
        for nom, territoire in TERRITOIRES_OUTRE_MER.items():
            with self.subTest(territoire=nom):
                codes = {type_statut.code_type for type_statut in territoire.types_statuts}
                self.assertFalse(codes & {"DH", "DO", "LRR"})


class ProtectionComTest(unittest.TestCase):
    """Le type « Protection COM » est une protection, recherchée pour l'outre-mer seulement."""

    def test_protection_com_est_une_protection_reservee_a_l_outre_mer(self):
        self.assertEqual(PROTECTION_COM.code_type, "POM")
        self.assertTrue(PROTECTION_COM.est_protection())
        self.assertNotIn(PROTECTION_COM, TYPES_STATUTS)  # la métropole ne change pas

    def test_les_types_telecharges_outre_mer_ne_changent_pas(self):
        # Les types examinés par le relevé des listes fixes (12/12/2026). Les conventions,
        # ajoutées ensuite pour la métropole, n'y sont pas : la Convention de Bonn, qui
        # s'applique à la France entière, serait sinon signalée à chaque traitement.
        codes = [type_statut.code_type for type_statut in TYPES_TELECHARGES_OUTRE_MER]
        self.assertEqual(
            codes, ["DH", "DO", "PN", "PR", "PD", "LRN", "LRR", "ZDET", "PNA", "REGLLUTTE", "POM"]
        )

    def test_chaque_liste_fixe_est_telechargee(self):
        # Un type de la liste fixe qui ne serait pas téléchargé laisserait sa colonne vide.
        for nom, territoire in TERRITOIRES_OUTRE_MER.items():
            with self.subTest(territoire=nom):
                self.assertLessEqual(
                    set(territoire.types_statuts), set(TYPES_TELECHARGES_OUTRE_MER)
                )

    def test_les_codes_des_types_restent_uniques(self):
        codes = [type_statut.code_type for type_statut in ORDRE_TYPES]
        self.assertEqual(len(set(codes)), len(codes))


if __name__ == "__main__":
    unittest.main()
