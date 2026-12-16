# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Avancement du traitement et temps restant estimé, pour « Traitement en cours » (modèle).

Chaque étape reçoit une durée prévue : nombre d'éléments à traiter × durée moyenne par
élément, mesurée lors d'essais réels. La barre avance en proportion de ces durées : une
étape longue en occupe une grande part. Le temps restant est corrigé par la vitesse
réelle observée depuis le début du traitement : si TAXREF répond deux fois plus
lentement que lors des essais, l'estimation double. Toutes les questions sont posées
avant le traitement : l'horloge part au début du traitement et ne s'arrête plus.
"""

import time
from collections.abc import Callable

# Durée moyenne par élément, en secondes, d'après les essais réels sur le fichier de
# test : essai du 11/12/2026 (496 identifiants, 392 taxons avec statut en Rhône-Alpes,
# 1 846 lignes) ; noms : essais du 10/12/2026. Seules les proportions entre étapes
# comptent : la vitesse observée pendant le traitement corrige le reste.
DUREE_PAR_ELEMENT = {
    "noms": 0.2,  # par nom différent : une ou plusieurs recherches dans TAXREF
    "identifiants": 0.003,  # par identifiant : fiches lues par paquets de 100
    "statuts": 0.07,  # par identifiant : lecture et vérification des statuts
    "reperage": 0.003,  # par identifiant : fiches lues par paquets de 100
    "tri": 0.003,  # par identifiant : tri pour la région, noms français
    "enjeux": 0.16,  # par taxon ayant un statut : synonymes et classification
    # Une ligne par taxon : classification seule, fiches lues par paquets de 100. Valeur
    # reprise des autres lectures par paquets, non mesurée.
    "enjeux_par_taxon": 0.003,  # par taxon ayant un statut
    "sans_statut": 0.003,  # par identifiant : fiches des taxons sans statut
    "enregistrement": 0.0003,  # par ligne du fichier Excel
}

# Avant ce délai, trop peu de mesures pour une estimation fiable.
DELAI_AVANT_ESTIMATION = 5  # secondes

# En dessous, « moins d'une minute » ; au-dessus, « environ 1 min » jusqu'à 1 min 30 s.
SEUIL_MOINS_D_UNE_MINUTE = 45  # secondes

# Une hausse du temps restant ne s'affiche que si elle dépasse la valeur affichée d'au
# moins 30 s, ou de 10 % pour les longues durées : l'affichage n'hésite pas entre deux
# valeurs voisines. Une baisse, évolution normale, s'affiche aussitôt.
ECART_NET = 30  # secondes
ECART_NET_RELATIF = 0.10


def minutes_affichees(secondes: float) -> int:
    """Convertit une durée en minutes à afficher, arrondies à la minute la plus proche.

    Paramètres :
        secondes : la durée estimée, en secondes.

    Renvoie :
        Le nombre de minutes, au moins 1 ; 0 pour « moins d'une minute » (moins de
        SEUIL_MOINS_D_UNE_MINUTE secondes).
    """
    if secondes < SEUIL_MOINS_D_UNE_MINUTE:
        return 0
    return max(1, int(secondes / 60 + 0.5))


def borne_haute(minutes: int) -> float:
    """Renvoie la durée au-delà de laquelle ce nombre de minutes ne s'affiche plus.

    Paramètres :
        minutes : le nombre de minutes affiché ; 0 pour « moins d'une minute ».

    Renvoie :
        La durée en secondes : les minutes plus 30 s, limite de l'arrondi ;
        SEUIL_MOINS_D_UNE_MINUTE pour 0.
    """
    return SEUIL_MOINS_D_UNE_MINUTE if minutes == 0 else (minutes + 0.5) * 60


def texte_minutes(minutes: int) -> str:
    """Écrit un nombre de minutes comme dans la fenêtre « Traitement en cours ».

    Paramètres :
        minutes : le nombre de minutes ; 0 pour « moins d'une minute ».

    Renvoie :
        « moins d'une minute », « environ 3 min » ou « environ 1 h 05 min ».
    """
    if minutes == 0:
        return "moins d'une minute"
    if minutes < 60:
        return f"environ {minutes} min"
    return f"environ {minutes // 60} h {minutes % 60:02d} min"


def texte_duree(secondes: float) -> str:
    """Écrit une durée arrondie comme dans la fenêtre « Traitement en cours ».

    Utilisée seulement par les tests.

    Paramètres :
        secondes : la durée, en secondes.

    Renvoie :
        Le texte de la durée, par exemple « environ 3 min ».
    """
    return texte_minutes(minutes_affichees(secondes))


class Avancement:
    """Suit les étapes du traitement, son avancement et le temps restant estimé.

    À chaque changement, transmet le pourcentage de l'ensemble du traitement et le texte
    du temps restant : emettre(pourcentage, texte). Les attributs, propres au calcul, sont
    décrits dans __init__.
    """

    def __init__(
        self,
        emettre: Callable[[float, str], None],
        horloge: Callable[[], float] = time.monotonic,
        durees: dict[str, float] = DUREE_PAR_ELEMENT,
    ) -> None:
        """Prépare le suivi ; l'horloge part aussitôt, au début du traitement.

        Paramètres :
            emettre : reçoit le pourcentage et le texte du temps restant, par exemple la
                méthode emit d'un signal Qt.
            horloge : renvoie l'heure en secondes ; les tests la remplacent par une
                horloge simulée.
            durees : la durée moyenne par élément de chaque étape, en secondes
                (DUREE_PAR_ELEMENT par défaut).
        """
        self.emettre = emettre
        self.horloge = horloge
        self.durees = durees
        self.prevu = {}  # durée prévue (s) de chaque étape pas encore terminée
        self.fait = 0.0  # durée prévue des étapes terminées
        self.courante = None  # étape en cours
        self.part_courante = 0.0  # part faite de l'étape en cours, de 0 à 1
        self.debut = horloge()  # début du traitement
        self.pourcentage = 0.0  # jamais en baisse : la barre ne recule pas
        self.minutes = None  # temps restant affiché, en minutes (aucun au début)

    def prevoir(self, **nombres: int) -> None:
        """Prévoit la durée des étapes à venir d'après leur nombre d'éléments.

        Exemple : prevoir(statuts=496, enjeux=392). Un nombre nul retire la durée de
        l'étape (enjeux non choisis, par exemple). Le nouvel avancement est transmis.

        Paramètres :
            nombres : le nombre d'éléments de chaque étape, nommée comme dans
                DUREE_PAR_ELEMENT.
        """
        for etape, nombre in nombres.items():
            self.prevu[etape] = nombre * self.durees[etape]
        self.signaler()

    def commencer(self, etape: str) -> "Avancement":
        """Termine l'étape en cours et commence la suivante.

        Paramètres :
            etape : le nom de l'étape, comme dans DUREE_PAR_ELEMENT.

        Renvoie :
            Cet objet lui-même, qui reçoit l'avancement de l'étape par sa méthode emit,
            comme un signal Qt.
        """
        if self.courante is not None:
            self.fait += self.prevu.pop(self.courante, 0.0)
        self.courante = etape
        self.part_courante = 0.0
        self.prevu.setdefault(etape, 0.0)
        self.signaler()
        return self

    def emit(self, pourcentage_etape: float) -> None:
        """Reçoit l'avancement de l'étape en cours et transmet celui de l'ensemble.

        Même nom de méthode qu'un signal Qt : la recherche des noms et la lecture des
        statuts l'appellent sans changement.

        Paramètres :
            pourcentage_etape : la part faite de l'étape en cours, de 0 à 100 ; une valeur
                hors de ces limites y est ramenée.
        """
        self.part_courante = min(max(pourcentage_etape / 100, 0.0), 1.0)
        self.signaler()

    def terminer(self) -> None:
        """Transmet 100 % et « Temps restant : aucun » : le traitement est fini."""
        self.pourcentage = 100.0
        self.emettre(100.0, "Temps restant : aucun")

    def texte_temps_restant(self, estimation: float) -> str:
        """Écrit le temps restant estimé, sans hésiter entre deux valeurs voisines.

        Une baisse s'affiche aussitôt ; une hausse, seulement si elle est nette (ECART_NET,
        ECART_NET_RELATIF). La valeur affichée est gardée pour la fois suivante.

        Paramètres :
            estimation : le temps restant estimé, en secondes.

        Renvoie :
            Le texte du temps restant, par exemple « environ 3 min ».
        """
        minutes = minutes_affichees(estimation)
        if self.minutes is not None and minutes > self.minutes:
            ecart = estimation - borne_haute(self.minutes)
            if ecart < max(ECART_NET, ECART_NET_RELATIF * estimation):
                minutes = self.minutes  # hausse faible : l'affichage ne change pas
        self.minutes = minutes
        return texte_minutes(minutes)

    def temps_ecoule(self) -> float:
        """Renvoie les secondes réelles écoulées depuis le début du traitement."""
        return self.horloge() - self.debut

    def signaler(self) -> None:
        """Calcule l'avancement et le temps restant, puis les transmet par emettre.

        Avant DELAI_AVANT_ESTIMATION secondes, ou tant que rien n'est fait, le texte est
        « calcul en cours… ». Ensuite, l'estimation suit la vitesse réelle : les secondes
        écoulées par seconde prévue déjà faite.
        """
        en_cours = self.part_courante * self.prevu.get(self.courante, 0.0)
        fait = self.fait + en_cours
        reste = sum(self.prevu.values()) - en_cours
        if fait + reste > 0:
            self.pourcentage = max(self.pourcentage, 100 * fait / (fait + reste))
        ecoule = self.temps_ecoule()
        if ecoule < DELAI_AVANT_ESTIMATION or fait <= 0:
            texte = "calcul en cours…"
        else:
            # Vitesse réelle : secondes réellement écoulées par seconde prévue déjà faite.
            texte = self.texte_temps_restant(reste * ecoule / fait)
        self.emettre(self.pourcentage, f"Temps restant estimé : {texte}")
