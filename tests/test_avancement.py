# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tests hors ligne de l'avancement, avec une horloge simulée.

Barre unique et temps restant estimé de la fenêtre « Traitement en cours ».

Lancement, depuis le dossier du programme :
    python -B -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modele.avancement import Avancement, texte_duree

# Durées par élément propres aux tests : étape « a » 1 s, étape « b » 3 s, étape « c » 1 s.
DUREES = {"a": 1.0, "b": 3.0, "c": 1.0}


class FausseHorloge:
    """Heure simulée, avancée à la main par le test (en secondes)."""

    def __init__(self):
        """Fait partir l'horloge de 0 seconde."""
        self.secondes = 0.0

    def __call__(self):
        return self.secondes


def suivre():
    """Renvoie un avancement, son horloge et la liste de ce qu'il transmet à la fenêtre."""
    horloge = FausseHorloge()
    recus = []
    avancement = Avancement(
        lambda pourcentage, texte: recus.append((pourcentage, texte)), horloge, DUREES
    )
    return avancement, horloge, recus


class BarreTest(unittest.TestCase):
    """Barre unique : elle avance en proportion des durées prévues, sans jamais reculer."""

    def test_la_barre_avance_en_proportion_des_durees_prevues(self):
        avancement, _, recus = suivre()
        avancement.prevoir(a=10, b=10)  # a : 10 s prévues, b : 30 s
        avancement.commencer("a").emit(50)
        self.assertEqual(recus[-1][0], 12.5)  # 5 s sur 40
        avancement.commencer("b")
        self.assertEqual(recus[-1][0], 25)
        avancement.emit(50)
        self.assertEqual(recus[-1][0], 62.5)  # 10 + 15 s sur 40
        avancement.terminer()
        self.assertEqual(recus[-1], (100, "Temps restant : aucun"))

    def test_bond_en_avant_quand_une_etape_est_retiree_jamais_de_recul(self):
        avancement, _, recus = suivre()
        avancement.prevoir(a=10, b=10, c=10)  # 10 + 30 + 10 s
        avancement.commencer("a").emit(100)
        self.assertEqual(recus[-1][0], 20)
        avancement.prevoir(b=0)  # enjeux non choisis, par exemple
        self.assertEqual(recus[-1][0], 50)
        avancement.prevoir(b=100)  # plus long que prévu : la barre attend, sans reculer
        self.assertEqual(recus[-1][0], 50)

    def test_pourcentage_d_etape_hors_limites(self):
        avancement, _, recus = suivre()
        avancement.prevoir(a=10, b=10)
        avancement.commencer("a").emit(150)
        self.assertEqual(recus[-1][0], 25)
        avancement.emit(-5)
        self.assertEqual(recus[-1][0], 25)  # ne recule pas

    def test_etape_non_prevue(self):
        avancement, _, recus = suivre()
        avancement.prevoir(a=10)
        avancement.commencer("inconnue").emit(50)
        self.assertEqual(recus[-1][0], 0)
        avancement.commencer("a").emit(50)
        self.assertEqual(recus[-1][0], 50)


class TempsRestantTest(unittest.TestCase):
    """Temps restant estimé : corrigé par la vitesse réelle, et texte affiché."""

    def test_corrige_par_la_vitesse_reelle(self):
        avancement, horloge, recus = suivre()
        avancement.prevoir(a=10, b=10)  # 10 s puis 30 s prévues
        avancement.commencer("a")
        horloge.secondes = 20  # deux fois plus lent que prévu
        avancement.commencer("b")
        self.assertEqual(recus[-1][1], "Temps restant estimé : environ 1 min")  # 30 s × 2
        horloge.secondes = 50
        avancement.emit(50)
        self.assertEqual(recus[-1][1], "Temps restant estimé : moins d'une minute")  # 15 s × 2

    def test_plus_rapide_que_prevu(self):
        avancement, horloge, recus = suivre()
        avancement.prevoir(a=100, b=100)  # 100 s puis 300 s prévues
        avancement.commencer("a")
        horloge.secondes = 50  # deux fois plus rapide
        avancement.commencer("b")
        self.assertEqual(recus[-1][1], "Temps restant estimé : environ 3 min")  # 150 s

    def test_calcul_en_cours_au_debut(self):
        avancement, horloge, recus = suivre()
        avancement.prevoir(a=10, b=10)
        self.assertEqual(recus[-1][1], "Temps restant estimé : calcul en cours…")
        avancement.commencer("a")
        horloge.secondes = 4  # moins de 5 s de mesure
        avancement.emit(50)
        self.assertEqual(recus[-1][1], "Temps restant estimé : calcul en cours…")
        horloge.secondes = 10
        avancement.emit(0)  # rien de fait : aucune vitesse mesurable
        self.assertEqual(recus[-1][1], "Temps restant estimé : calcul en cours…")

    def test_temps_compte_depuis_le_debut_du_traitement(self):
        horloge = FausseHorloge()
        horloge.secondes = 100  # questions du début, avant le traitement
        avancement = Avancement(lambda pourcentage, texte: None, horloge, DUREES)
        horloge.secondes = 107
        self.assertEqual(avancement.temps_ecoule(), 7)

    def test_une_baisse_s_affiche_aussitot_une_hausse_seulement_si_nette(self):
        avancement, _, _ = suivre()
        attendus = [
            (100, "environ 2 min"),
            (85, "environ 1 min"),  # baisse : aussitôt
            (95, "environ 1 min"),  # 5 s au-delà de 1 min 30 s : ignorée
            (125, "environ 2 min"),  # 35 s au-delà : hausse nette
            (44, "moins d'une minute"),
            (60, "moins d'une minute"),  # 15 s au-delà de 45 s : ignorée
            (80, "environ 1 min"),  # 35 s au-delà : hausse nette
            (1800, "environ 30 min"),
            (1900, "environ 30 min"),  # 70 s au-delà, moins de 10 % : ignorée
            (2100, "environ 35 min"),
        ]  # 270 s au-delà, plus de 10 % : nette
        for estimation, texte in attendus:
            with self.subTest(estimation=estimation):
                self.assertEqual(avancement.texte_temps_restant(estimation), texte)

    def test_texte_de_la_duree(self):
        attendus = {
            0: "moins d'une minute",
            44: "moins d'une minute",
            45: "environ 1 min",
            60: "environ 1 min",
            89: "environ 1 min",
            90: "environ 2 min",
            3570: "environ 1 h 00 min",
            3900: "environ 1 h 05 min",
        }
        for secondes, texte in attendus.items():
            with self.subTest(secondes=secondes):
                self.assertEqual(texte_duree(secondes), texte)


if __name__ == "__main__":
    unittest.main()
