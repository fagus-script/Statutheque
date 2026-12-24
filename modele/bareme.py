# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Barème des enjeux, lu dans un fichier à part (modèle).

Le programme ne contient aucun barème : il lit bareme_enjeux.json, placé à côté de
l'exécutable (ou de main.py). Sans ce fichier, les statuts sont recherchés normalement et
les enjeux ne sont pas calculés. Le barème peut ainsi être changé sans toucher au
programme, et rester propre à ceux qui ont le fichier.

Contenu du fichier (JSON, un format de texte) :
    niveaux : les niveaux d'enjeu, du plus bas au plus haut, communs à tous les lieux ;
    groupes : les groupes de taxons de métropole. Un taxon suit le premier groupe qui le
        reconnaît ;
    outre_mer : facultatif ; pour chaque territoire d'outre-mer, écrit comme dans la
        fenêtre des options, ses propres groupes ({"La Réunion": {"groupes": […]}}).
Il faut « groupes », « outre_mer » ou les deux. Un lieu sans règles n'a pas d'enjeux
(Bareme.pour_le_lieu).

Contenu d'un groupe :
    champ, valeurs : comment reconnaître ses taxons (champ « classe », valeurs
        ["Aves"]…). Champs possibles : voir CHAMPS ;
    listes_rouges : les colonnes de liste rouge à lire (colonnes) et le niveau de chaque
        catégorie (niveaux : {"VU": "…"}). Facultatif pour un territoire qui n'a pas de
        colonne de liste rouge ;
    annexes_ou_articles : facultatif ; un niveau si la colonne cite l'un des textes
        (colonne, textes, niveau) ;
    colonnes_renseignees : facultatif ; un niveau si l'une des colonnes est remplie
        (colonnes, niveau).
Une règle de ces deux rubriques peut aussi avoir un « niveau_maximal », plus haut que son
« niveau » : le statut couvre alors une fourchette, dont « niveau » est le minimum.
Les colonnes citées doivent exister dans le tableau du lieu : celles de la métropole
(COLONNES), ou la liste fixe du territoire (COLONNES_OUTRE_MER).
Une rubrique « commentaire » est permise partout ; le programme l'ignore. L'enjeu d'un
taxon est le plus haut des niveaux proposés, minimums des fourchettes compris ; le maximum
d'une fourchette est seulement écrit dans le détail de l'enjeu
(enjeux.determiner_enjeu_et_detail).
"""

import json
import sys
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from modele.territoires_outre_mer import TERRITOIRES_OUTRE_MER
from modele.types_statuts import LISTE_ROUGE_NATIONALE, TYPES_STATUTS

NOM_FICHIER = "bareme_enjeux.json"

# Enjeu d'un taxon dont aucun statut ne propose de niveau ; niveau 0, sous tous les autres.
A_DETERMINER = "À déterminer"

# Rubriques de la classification qui peuvent définir un groupe
# (enjeux.synonymes_et_classification).
CHAMPS = ("regne", "classe", "ordre", "groupe")

# Colonnes du tableau des statuts qu'un barème peut citer : une par type de statut, et la
# liste rouge nationale par saison (TraitementEnArrierePlan.mots_cles).
COLONNES = {type_statut.nom for type_statut in TYPES_STATUTS} | {
    f"{LISTE_ROUGE_NATIONALE.nom} - {saison}" for saison in ("Hivernant", "Nicheur", "Visiteur")
}
# Outre-mer : les colonnes de la liste fixe de chaque territoire, dans l'ordre du tableau
# (pas de colonnes de saison). « Liste rouge régionale » ou les directives européennes
# n'y existent pas : un barème qui les citerait ne donnerait aucun niveau, sans prévenir.
COLONNES_OUTRE_MER = {
    nom: tuple(type_statut.nom for type_statut in territoire.types_statuts)
    for nom, territoire in TERRITOIRES_OUTRE_MER.items()
}


@dataclass(frozen=True)
class GroupeTaxons:
    """Règles d'un groupe de taxons. Les niveaux sont des numéros (Bareme.niveaux).

    Attributs :
        champ, valeurs : la rubrique de la classification qui définit le groupe, et les
            valeurs reconnues.
        colonnes_listes_rouges : les colonnes de liste rouge à lire.
        niveaux_listes_rouges : le niveau de chaque catégorie (« VU »…).
        annexes_ou_articles : colonne, textes recherchés (« Annexe II »…), niveau,
            niveau maximal (None sans fourchette).
        colonnes_renseignees : colonnes dont une au moins doit être remplie, niveau,
            niveau maximal (None sans fourchette).
    """

    champ: str
    valeurs: list[str]
    colonnes_listes_rouges: list[str]
    niveaux_listes_rouges: dict[str, int]
    annexes_ou_articles: list[tuple[str, list[str], int, int | None]]
    colonnes_renseignees: list[tuple[list[str], int, int | None]]


@dataclass(frozen=True)
class Bareme:
    """Barème complet.

    Attributs :
        niveaux : le numéro de chaque niveau d'enjeu, de 0 (« À déterminer ») au plus haut.
        groupes : les groupes de taxons de métropole, dans l'ordre du fichier ; vide si le
            fichier n'a de règles que pour l'outre-mer.
        outre_mer : les groupes de chaque territoire d'outre-mer qui a ses règles ; vide
            si le fichier n'a pas de rubrique « outre_mer ».
    """

    niveaux: dict[str, int]
    groupes: list[GroupeTaxons]
    outre_mer: dict[str, list[GroupeTaxons]] = field(default_factory=dict)

    def pour_le_lieu(self, lieu: str) -> "Bareme | None":
        """Renvoie les règles qui s'appliquent au lieu de l'étude.

        Paramètres :
            lieu : la région de métropole ou le territoire d'outre-mer choisi.

        Renvoie :
            Un barème avec les mêmes niveaux et les seuls groupes du lieu : ceux de
            « groupes » pour une région de métropole, ceux de son territoire dans
            « outre_mer » sinon. None si le fichier n'a pas de règles pour ce lieu : les
            enjeux n'y sont pas calculés.
        """
        if lieu in TERRITOIRES_OUTRE_MER:
            groupes = self.outre_mer.get(lieu, [])
        else:
            groupes = self.groupes
        return Bareme(self.niveaux, groupes) if groupes else None


def chemin_bareme() -> Path:
    """Renvoie l'emplacement attendu du barème : à côté de l'exécutable ou de main.py."""
    # PyInstaller ajoute sys.frozen ; sys.executable est alors le fichier .exe lui-même.
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / NOM_FICHIER
    return Path(__file__).resolve().parent.parent / NOM_FICHIER


def lire_bareme(chemin: Path | None = None) -> Bareme | None:
    """Lit et contrôle le barème.

    Paramètres :
        chemin : le fichier à lire ; par défaut, chemin_bareme().

    Renvoie :
        Le barème ; None si le fichier n'existe pas (enjeux non calculés).

    Lève :
        ValueError : le fichier existe mais ne peut pas être utilisé. Le traitement ne doit
            pas continuer sans enjeux, ce qui passerait inaperçu.
    """
    chemin = chemin or chemin_bareme()
    try:
        # utf-8-sig : accepte aussi la marque invisible ajoutée par certains éditeurs.
        texte = chemin.read_text(encoding="utf-8-sig")
        return interpreter_bareme(json.loads(texte, object_pairs_hook=sans_doublon))
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as erreur:
        detail = (
            f"Erreur d'écriture à la ligne {erreur.lineno}, colonne {erreur.colno} "
            "(virgule, guillemet ou accolade en trop ou manquant ?)."
        )
    except UnicodeDecodeError:
        detail = "Le fichier doit être enregistré en UTF-8."
    except ValueError as erreur:
        detail = str(erreur)
    raise ValueError(
        f"Le barème des enjeux ne peut pas être utilisé.\n{detail}\n\nFichier : {chemin}\n"
        "Corrigez-le, ou retirez-le pour lancer le traitement sans enjeux."
    )


def sans_doublon(paires: list[tuple[str, object]]) -> dict[str, object]:
    """Réunit les rubriques d'un objet JSON, en refusant une rubrique écrite deux fois.

    Sans ce contrôle, Python garderait la dernière sans rien dire (deux niveaux pour
    « VU », par exemple).
    """
    objet = dict(paires)
    if len(objet) < len(paires):
        noms = [nom for nom, _ in paires]
        double = next(nom for nom in noms if noms.count(nom) > 1)
        raise ValueError(f"« {double} » est écrit deux fois au même endroit.")
    return objet


def interpreter_bareme(contenu: object) -> Bareme:
    """Transforme le contenu du fichier en barème, en contrôlant chaque rubrique.

    Lève :
        ValueError : une rubrique manque, est inconnue ou a une valeur inattendue.
    """
    verifier_rubriques(contenu, "le fichier", ("niveaux",), ("groupes", "outre_mer"))
    if "groupes" not in contenu and "outre_mer" not in contenu:
        raise ValueError(
            "le fichier : il manque « groupes » (règles de métropole) ou « outre_mer » "
            "(règles des territoires d'outre-mer)."
        )
    noms = verifier_textes(contenu["niveaux"], "« niveaux »")
    if len(set(noms)) < len(noms) or A_DETERMINER in noms:
        raise ValueError(
            f"« niveaux » : chaque niveau doit être différent, et « {A_DETERMINER} » est "
            "ajouté par le programme."
        )
    niveaux = {A_DETERMINER: 0} | {nom: numero for numero, nom in enumerate(noms, start=1)}
    groupes = []
    if "groupes" in contenu:
        groupes = [
            interpreter_groupe(groupe, f"groupe n° {numero}", niveaux, COLONNES)
            for numero, groupe in enumerate(
                verifier_liste(contenu["groupes"], "« groupes »"), start=1
            )
        ]
    outre_mer = {}
    if "outre_mer" in contenu:
        outre_mer = interpreter_outre_mer(contenu["outre_mer"], niveaux)
    return Bareme(niveaux, groupes, outre_mer)


def interpreter_outre_mer(
    contenu: object, niveaux: dict[str, int]
) -> dict[str, list[GroupeTaxons]]:
    """Transforme la rubrique « outre_mer » : les groupes propres à chaque territoire.

    Les colonnes citées sont contrôlées d'après la liste fixe du territoire
    (COLONNES_OUTRE_MER).

    Paramètres :
        contenu : le contenu de la rubrique.
        niveaux : le numéro de chaque niveau d'enjeu.

    Renvoie :
        Les groupes de chaque territoire, sous son nom.

    Lève :
        ValueError : territoire inconnu, ou voir interpreter_bareme.
    """
    if not isinstance(contenu, dict) or not set(contenu) - {"commentaire"}:
        raise ValueError(
            "« outre_mer » : les règles d'au moins un territoire sont attendues entre accolades."
        )
    regles = {}
    for territoire, contenu_territoire in contenu.items():
        if territoire == "commentaire":
            continue
        if territoire not in TERRITOIRES_OUTRE_MER:
            raise ValueError(
                f"« outre_mer » : territoire inconnu « {territoire} ». Territoires "
                "possibles, écrits comme dans la fenêtre des options : "
                f"{', '.join(TERRITOIRES_OUTRE_MER)}."
            )
        lieu = f"« outre_mer », {territoire}"
        verifier_rubriques(contenu_territoire, lieu, ("groupes",))
        groupes = verifier_liste(contenu_territoire["groupes"], f"{lieu}, « groupes »")
        regles[territoire] = [
            interpreter_groupe(
                groupe,
                f"{territoire}, groupe n° {numero}",
                niveaux,
                COLONNES_OUTRE_MER[territoire],
            )
            for numero, groupe in enumerate(groupes, start=1)
        ]
    return regles


def interpreter_groupe(
    groupe: object, lieu: str, niveaux: dict[str, int], colonnes_du_lieu: Collection[str]
) -> GroupeTaxons:
    """Transforme un groupe du fichier, en contrôlant chaque rubrique.

    Paramètres :
        groupe : le contenu du groupe.
        lieu : sa place dans le fichier, pour les messages (« groupe n° 2 »).
        niveaux : le numéro de chaque niveau d'enjeu.
        colonnes_du_lieu : les colonnes que le groupe peut citer (COLONNES en métropole,
            COLONNES_OUTRE_MER pour un territoire).

    Lève :
        ValueError : voir interpreter_bareme ; un groupe sans aucune règle est aussi refusé.
    """
    obligatoires = ("champ", "valeurs", "listes_rouges")
    facultatives = ("annexes_ou_articles", "colonnes_renseignees")
    if not any(colonne.startswith("Liste rouge") for colonne in colonnes_du_lieu):
        # Territoire sans colonne de liste rouge (Saint-Barthélemy, Clipperton…) : sans
        # cette exception, aucun groupe ne pourrait y être écrit.
        obligatoires, facultatives = obligatoires[:2], (*facultatives, "listes_rouges")
    verifier_rubriques(groupe, lieu, obligatoires, facultatives)
    if groupe["champ"] not in CHAMPS:
        raise ValueError(f"{lieu} : « champ » doit être l'un de {', '.join(CHAMPS)}.")
    valeurs = verifier_textes(groupe["valeurs"], f"{lieu}, « valeurs »")
    # Nom du groupe dans les messages : plus parlant que son numéro seul.
    lieu = f"{lieu} ({', '.join(valeurs)})"

    colonnes_listes_rouges, niveaux_listes_rouges = [], {}
    if "listes_rouges" in groupe:
        listes_rouges = groupe["listes_rouges"]
        verifier_rubriques(listes_rouges, f"{lieu}, « listes_rouges »", ("colonnes", "niveaux"))
        categories = listes_rouges["niveaux"]
        if not isinstance(categories, dict) or not categories:
            raise ValueError(f"{lieu} : « niveaux » doit donner le niveau de chaque catégorie.")
        colonnes_listes_rouges = verifier_colonnes(
            listes_rouges["colonnes"], lieu, colonnes_du_lieu
        )
        niveaux_listes_rouges = {
            categorie: numero_du_niveau(niveau, niveaux, lieu)
            for categorie, niveau in categories.items()
        }

    annexes_ou_articles = []
    for regle in verifier_liste(groupe.get("annexes_ou_articles", []), lieu, vide_permise=True):
        verifier_rubriques(
            regle,
            f"{lieu}, « annexes_ou_articles »",
            ("colonne", "textes", "niveau"),
            ("niveau_maximal",),
        )
        annexes_ou_articles.append(
            (
                verifier_colonnes([regle["colonne"]], lieu, colonnes_du_lieu)[0],
                verifier_textes(regle["textes"], f"{lieu}, « textes »"),
                *niveaux_de_la_regle(regle, niveaux, lieu),
            )
        )

    colonnes_renseignees = []
    for regle in verifier_liste(groupe.get("colonnes_renseignees", []), lieu, vide_permise=True):
        verifier_rubriques(
            regle, f"{lieu}, « colonnes_renseignees »", ("colonnes", "niveau"), ("niveau_maximal",)
        )
        colonnes_renseignees.append(
            (
                verifier_colonnes(regle["colonnes"], lieu, colonnes_du_lieu),
                *niveaux_de_la_regle(regle, niveaux, lieu),
            )
        )

    # Possible seulement là où « listes_rouges » est facultative : ce groupe donnerait
    # « À déterminer » à tous ses taxons, sans prévenir.
    if not (colonnes_listes_rouges or annexes_ou_articles or colonnes_renseignees):
        raise ValueError(
            f"{lieu} : aucune règle (« listes_rouges », « annexes_ou_articles » ou "
            "« colonnes_renseignees »)."
        )

    return GroupeTaxons(
        champ=groupe["champ"],
        valeurs=valeurs,
        colonnes_listes_rouges=colonnes_listes_rouges,
        niveaux_listes_rouges=niveaux_listes_rouges,
        annexes_ou_articles=annexes_ou_articles,
        colonnes_renseignees=colonnes_renseignees,
    )


def verifier_rubriques(
    objet: object, lieu: str, attendues: tuple[str, ...], facultatives: tuple[str, ...] = ()
) -> None:
    """Refuse un objet à qui il manque une rubrique, ou qui en a une inconnue.

    Une rubrique inconnue est le plus souvent une faute de frappe : l'ignorer fausserait
    les enjeux sans prévenir.
    """
    if not isinstance(objet, dict):
        raise ValueError(f"{lieu} : des rubriques entre accolades sont attendues.")
    manquantes = [nom for nom in attendues if nom not in objet]
    if manquantes:
        raise ValueError(f"{lieu} : il manque « {' », « '.join(manquantes)} ».")
    inconnues = [nom for nom in objet if nom not in (*attendues, *facultatives, "commentaire")]
    if inconnues:
        raise ValueError(f"{lieu} : rubrique inconnue « {' », « '.join(inconnues)} ».")


def verifier_liste(valeur: object, lieu: str, vide_permise: bool = False) -> list:
    """Renvoie la valeur si c'est une liste, remplie sauf si vide_permise est vrai."""
    if not isinstance(valeur, list) or not (valeur or vide_permise):
        raise ValueError(f"{lieu} : une liste entre crochets est attendue.")
    return valeur


def verifier_textes(valeur: object, lieu: str) -> list[str]:
    """Renvoie la valeur si c'est une liste de textes, tous remplis."""
    textes = verifier_liste(valeur, lieu)
    if not all(isinstance(texte, str) and texte.strip() for texte in textes):
        raise ValueError(f"{lieu} : chaque élément doit être un texte entre guillemets.")
    return textes


def verifier_colonnes(valeur: object, lieu: str, colonnes_du_lieu: Collection[str]) -> list[str]:
    """Renvoie la valeur si c'est une liste de colonnes du tableau des statuts du lieu.

    Le message d'erreur cite les colonnes possibles : outre-mer, un nom correct en
    métropole (« Liste rouge régionale ») peut être absent du tableau du territoire.
    """
    colonnes = verifier_textes(valeur, f"{lieu}, colonnes")
    for colonne in colonnes:
        if colonne not in colonnes_du_lieu:
            raise ValueError(
                f"{lieu} : colonne inconnue « {colonne} ». Colonnes possibles : "
                f"{', '.join(sorted(colonnes_du_lieu))}."
            )
    return colonnes


def numero_du_niveau(nom: object, niveaux: dict[str, int], lieu: str) -> int:
    """Renvoie le numéro d'un niveau d'après son nom."""
    if not isinstance(nom, str) or nom not in niveaux:
        raise ValueError(f"{lieu} : niveau inconnu « {nom} » (voir « niveaux »).")
    return niveaux[nom]


def niveaux_de_la_regle(regle: dict, niveaux: dict[str, int], lieu: str) -> tuple[int, int | None]:
    """Renvoie le numéro du niveau d'une règle et celui de son niveau maximal facultatif.

    Paramètres :
        regle : une règle de « annexes_ou_articles » ou de « colonnes_renseignees ».
        niveaux : le numéro de chaque niveau d'enjeu.
        lieu : la place de la règle dans le fichier, pour les messages.

    Renvoie :
        Le niveau, puis le niveau maximal ; None si la règle n'a pas de fourchette.

    Lève :
        ValueError : niveau inconnu, ou niveau maximal qui n'est pas plus haut que le
            niveau : la fourchette serait vide ou à l'envers.
    """
    niveau = numero_du_niveau(regle["niveau"], niveaux, lieu)
    if "niveau_maximal" not in regle:
        return niveau, None
    maximal = numero_du_niveau(regle["niveau_maximal"], niveaux, lieu)
    if maximal <= niveau:
        raise ValueError(
            f"{lieu} : « niveau_maximal » (« {regle['niveau_maximal']} ») doit être plus "
            f"haut que « niveau » (« {regle['niveau']} »)."
        )
    return niveau, maximal
