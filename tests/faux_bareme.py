# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Barème des enjeux fictif, pour les tests.

Il n'a aucun sens écologique : les vrais barèmes sont dans un fichier à part, qui n'est pas
publié avec le programme (modele/bareme.py).
"""

import copy

from modele.bareme import interpreter_bareme

CONTENU_FICTIF = {
    "commentaire": "Barème fictif, pour les tests.",
    "niveaux": ["Bas", "Moyen", "Haut"],
    "groupes": [
        {
            "champ": "classe",
            "valeurs": ["Aves"],
            "listes_rouges": {
                "colonnes": [
                    "Liste rouge régionale",
                    "Liste rouge nationale",
                    "Liste rouge nationale - Nicheur",
                ],
                "niveaux": {"VU": "Haut", "NT": "Moyen", "LC": "Bas"},
            },
            "annexes_ou_articles": [
                {"colonne": "Directive Oiseaux", "textes": ["Annexe I"], "niveau": "Moyen"},
                {"colonne": "Protection Nationale", "textes": ["Article 3"], "niveau": "Bas"},
            ],
        },
        {
            "champ": "regne",
            "valeurs": ["Plantae", "Fungi"],
            "listes_rouges": {"colonnes": ["Liste rouge nationale"], "niveaux": {"VU": "Moyen"}},
            "colonnes_renseignees": [
                {"colonnes": ["Protection Nationale", "Protection Régionale"], "niveau": "Haut"}
            ],
        },
    ],
}


# Règles fictives de deux territoires d'outre-mer : La Réunion, qui a une liste rouge, et
# Saint-Barthélemy, qui n'a pas de colonne de liste rouge (d'où l'absence de
# « listes_rouges »).
OUTRE_MER_FICTIF = {
    "commentaire": "Règles fictives, pour les tests.",
    "La Réunion": {
        "groupes": [
            {
                "champ": "classe",
                "valeurs": ["Aves"],
                "listes_rouges": {
                    "colonnes": ["Liste rouge nationale"],
                    "niveaux": {"VU": "Haut", "LC": "Bas"},
                },
                "colonnes_renseignees": [
                    {"colonnes": ["Protection départementale"], "niveau": "Moyen"}
                ],
            }
        ]
    },
    "Saint-Barthélemy": {
        "groupes": [
            {
                "champ": "regne",
                "valeurs": ["Plantae"],
                "colonnes_renseignees": [
                    {"colonnes": ["Protection Nationale"], "niveau": "Moyen"}
                ],
            }
        ]
    },
}


def contenu_fictif() -> dict:
    """Renvoie une copie du contenu fictif, que chaque test peut modifier."""
    return copy.deepcopy(CONTENU_FICTIF)


def contenu_fictif_avec_outre_mer() -> dict:
    """Renvoie une copie du contenu fictif, complété par les règles d'outre-mer fictives."""
    return copy.deepcopy(CONTENU_FICTIF | {"outre_mer": OUTRE_MER_FICTIF})


BAREME_FICTIF = interpreter_bareme(contenu_fictif())
BAREME_FICTIF_OUTRE_MER = interpreter_bareme(contenu_fictif_avec_outre_mer())
