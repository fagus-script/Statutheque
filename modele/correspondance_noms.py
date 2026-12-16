# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Rattachement à TAXREF des noms scientifiques ou vernaculaires d'une colonne d'entrée (modèle).

La feuille « Correspondance des noms » garde la trace de chaque rattachement.

Constats faits sur l'API TAXREF v18 (décembre 2026), qui guident ce rattachement.

Noms scientifiques :
1. /taxa/fuzzyMatch?term=… renvoie le ou les taxons d'un nom scientifique, avec ou sans
   auteur (même abrégé : « Capra ibex L. »), et reconnaît les synonymes. Un nom inconnu
   donne une liste vide.
2. Il corrige aussi les fautes d'orthographe sans le signaler (« Lyrurus tetrx » donne
   Lyrurus tetrix) : le programme compare donc lui-même le nom d'entrée au nom retenu.
3. Un homonyme (« Prunella » : un genre de plantes et un genre d'oiseaux), ou un nom
   employé à tort par certains auteurs (« Bufo bufo auct. non (Linnaeus, 1758) » désigne
   Bufo spinosus), renvoie plusieurs taxons. Si le nom n'est le nom actuel que d'un seul
   d'entre eux (Bufo bufo), ce taxon est retenu mais signalé ; sinon (Prunella, deux noms
   actuels), le programme ne choisit pas.
4. Il ne cherche que parmi les genres et les rangs inférieurs : « Chiroptera » donne le
   genre de mouches Ceroptera, « Carabidae » rien du tout. Un nom d'un seul mot est donc
   aussi cherché avec /taxa?scientificNames=…, qui trouve familles, ordres et classes.

Noms vernaculaires :
5. /taxa?frenchVernacularNames=… renvoie les fiches dont un nom vernaculaire contient le
   texte cherché, sans tenir compte des majuscules ni des accents. Chaque fiche donne la
   liste des noms vernaculaires de son taxon (« Pic vert, Pivert »), parfois avec un
   article (« Citron (Le) ») ; le premier nom est en pratique le nom principal (constaté,
   mais pas trouvé dans la documentation). Le programme ne garde que les noms identiques.
6. Un trait d'union vaut une espace (« Pic-vert » trouve « Pic vert »), mais un mot soudé
   n'est pas trouvé : « Rouge-gorge familier » ne donne rien, TAXREF écrivant
   « Rougegorge familier ». Un article en tête (« Le Citron ») ne donne rien non plus.
7. Le pare-feu du serveur refuse (erreur 403) un texte comme « Verge-d'or (La) », pris pour
   une attaque : le texte est envoyé sans article ni apostrophe, ce qui donne les mêmes
   fiches.
8. Un même nom désigne souvent plusieurs taxons : une espèce et sa sous-espèce nominale
   (Grenouille rousse), une espèce et son genre (Myrtille), un taxon de métropole et un
   d'outre-mer (Merle noir), ou de vrais homonymes (Souci : un papillon et un genre de
   plantes). La fiche du nom de référence donne le CD_NOM du taxon parent (celle d'un
   synonyme ne le donne pas) et chaque fiche le statut biogéographique par territoire
   (champs « fr », « gua », « nc »…, parfois vides) : ils servent à départager les
   premiers cas, selon la région ou le territoire choisi dans les options.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, replace
from functools import partial
from urllib.parse import urlencode

import pandas as pd

from modele.avancement import Avancement
from modele.erreurs import ErreurTaxref
from modele.regions import NOUVELLES_REGIONS
from modele.taxref import (
    charger_fiches_taxons,
    charger_url_avec_nouveaux_essais,
    identite_taxon,
    normaliser_identifiant_taxref,
    ordre_identifiant,
)
from modele.territoires_outre_mer import TERRITOIRES_OUTRE_MER
from modele.textes import quantite

# Contenu de la colonne d'entrée, choisi dans la fenêtre « Contenu de la colonne ».
TYPE_IDENTIFIANTS = "identifiants"
TYPE_NOMS_SCIENTIFIQUES = "noms scientifiques"
TYPE_NOMS_VERNACULAIRES = "noms vernaculaires"

# Résultat du rattachement d'un nom, du plus problématique au moins problématique.
NON_TROUVE = "Non trouvé"
AMBIGU = "Ambigu, non rattaché"
CORRIGE = "Orthographe corrigée, à vérifier"
AUTRE_SENS = "Trouvé, autre sens possible, à vérifier"
SYNONYME = "Trouvé (synonyme)"
TROUVE = "Trouvé"
ORDRE_RESULTATS = [NON_TROUVE, AMBIGU, CORRIGE, AUTRE_SENS, SYNONYME, TROUVE]
A_SIGNALER = (NON_TROUVE, AMBIGU, CORRIGE, AUTRE_SENS)

URL_FUZZYMATCH = "https://taxref.mnhn.fr/api/taxa/fuzzyMatch?"
URL_RECHERCHE = "https://taxref.mnhn.fr/api/taxa?"
TAILLE_RECHERCHE = 1000
TAILLE_MAX_RECHERCHE = 5000  # maximum d'une page de l'API
NOMBRE_MAX_NOMS_AVERTISSEMENT = 10

# Champ de présence TAXREF qui départage des taxons de même nom vernaculaire, et nom du
# territoire dans les explications, pour une ancienne région de métropole. Pour un
# territoire d'outre-mer, voir territoires_outre_mer.py et presence_du_choix.
CODE_PRESENCE_METROPOLE = "fr"
NOM_PRESENCE_METROPOLE = "en France métropolitaine"
# Statuts biogéographiques TAXREF (liste /biogeographicStatus) qui indiquent une présence ;
# les autres : douteux (D), mentionné par erreur (Q), absent (A), disparu (W), éteint
# (X, Y, Z).
STATUTS_PRESENCE = frozenset("PNESCIJMKBG")
# Codes TAXREF des rangs : l'espèce, et les rangs inférieurs (sous-espèce, natio, variété,
# sous-variété, forme, sous-forme, race, cultivar, aberration).
RANG_ESPECE = "ES"
RANGS_INFRASPECIFIQUES = frozenset(
    {"SSES", "NAT", "VAR", "SVAR", "FO", "SSFO", "RACE", "CAR", "AB"}
)
# Article d'un nom vernaculaire, en fin (« Citron (Le) ») ou en tête (« Le Citron »).
ARTICLE_FINAL = re.compile(r"\s*\((?:la|le|les|l['’])\)$", re.IGNORECASE)
ARTICLE_INITIAL = re.compile(r"^(?:(?:la|le|les)\s+|l['’]\s*)", re.IGNORECASE)
# Titre d'une colonne de noms vernaculaires : « nom_vernaculaire », « NOM_VERN »,
# « Nom français », « nom commun »… (écrit sans accents ni « _ »).
TITRE_NOMS_VERNACULAIRES = re.compile(r"\b(?:vern|francais|nom commun)")


@dataclass
class Rattachement:
    """Résultat du rattachement d'un nom d'entrée à TAXREF.

    Attributs :
        nom_entree : le nom tel qu'il figure dans la colonne d'entrée, espaces simplifiés
            (nettoyer_nom).
        resultat : le résultat du rattachement, l'une des valeurs de ORDRE_RESULTATS.
        cd_ref : le CD_REF retenu ; None si le nom n'est pas rattaché.
        nom_reference : le nom scientifique du taxon de référence, lu sur sa fiche ;
            None sans rattachement.
        rang : le rang du taxon de référence (champ rankName de sa fiche) ; None sans
            rattachement.
        detail : l'explication donnée dans la colonne « Détail » de la feuille ; vide s'il
            n'y a rien à préciser.
        noms_vernaculaires : les noms vernaculaires du taxon de référence, tels que TAXREF
            les donne ; None s'il n'y en a pas ou sans rattachement.
    """

    nom_entree: str
    resultat: str
    cd_ref: str | None = None
    nom_reference: str | None = None
    rang: str | None = None
    detail: str = ""
    noms_vernaculaires: str | None = None


def sans_accents(texte: str) -> str:
    """Renvoie le texte sans accents ni ligatures : « Œillet » donne « Oeillet ».

    Paramètres :
        texte : le texte à simplifier.
    """
    texte = unicodedata.normalize("NFKD", texte)
    texte = "".join(caractere for caractere in texte if not unicodedata.combining(caractere))
    return texte.replace("œ", "oe").replace("Œ", "OE").replace("æ", "ae").replace("Æ", "AE")


def proposer_type_entree(valeurs: pd.Series) -> str:
    """Propose le contenu le plus probable d'une colonne.

    Des identifiants si toutes ses cellules remplies sont des nombres entiers ; des noms
    vernaculaires si son titre l'indique (TITRE_NOMS_VERNACULAIRES) ; des noms
    scientifiques sinon.

    Paramètres :
        valeurs : la colonne, avec son titre (name).

    Renvoie :
        TYPE_IDENTIFIANTS, TYPE_NOMS_VERNACULAIRES ou TYPE_NOMS_SCIENTIFIQUES.
    """
    textes = valeurs.dropna().astype(str).str.strip()
    textes = textes[textes != ""]
    if textes.str.fullmatch(r"[0-9]+(?:\.0+)?").all():
        return TYPE_IDENTIFIANTS
    titre = sans_accents(str(valeurs.name).casefold()).replace("_", " ")
    if TITRE_NOMS_VERNACULAIRES.search(titre):
        return TYPE_NOMS_VERNACULAIRES
    return TYPE_NOMS_SCIENTIFIQUES


def nettoyer_nom(valeur: object) -> str | None:
    """Renvoie le texte d'une cellule sans espaces superflus.

    Paramètres :
        valeur : le contenu de la cellule.

    Renvoie :
        Le texte, espaces multiples réduits à un seul ; None pour une cellule vide.
    """
    if pd.isna(valeur):
        return None
    texte = " ".join(str(valeur).split())
    return texte or None


def forme_comparable(nom: str) -> str:
    """Écrit un nom comme dans TAXREF, pour le comparer.

    Le signe hybride « × » est remplacé par « x » et les espaces sont simplifiés.

    Paramètres :
        nom : le nom scientifique.
    """
    return " ".join(nom.replace("×", " x ").split())


def premiere_lettre(texte: str) -> str:
    """Renvoie la première lettre d'un texte, avec sa casse.

    Paramètres :
        texte : le texte examiné.

    Renvoie :
        La lettre ; une chaîne vide si le texte n'en contient pas.
    """
    return next((caractere for caractere in texte if caractere.isalpha()), "")


def correspond_au_nom(nom_entree: str, taxon: dict) -> bool:
    """Vrai si le nom d'entrée est exactement le nom de ce taxon.

    Les majuscules ne comptent pas. Le nom peut être suivi d'un auteur, même abrégé, qui
    commence comme celui de TAXREF : « L. » pour « Linnaeus, 1758 », mais pas une
    épithète en minuscules (« Lyrurus tetrix lusitanicus » n'est pas Lyrurus tetrix
    (Linnaeus, 1758)). Un auteur TAXREF qui commence par une minuscule
    (« auct. non… ») doit avoir le même premier mot.

    Paramètres :
        nom_entree : le nom d'entrée.
        taxon : la fiche TAXREF (champs scientificName et authority).
    """
    entree = forme_comparable(nom_entree)
    nom = forme_comparable(taxon.get("scientificName") or "")
    if not nom or entree[: len(nom)].casefold() != nom.casefold():
        return False
    suite = entree[len(nom) :]
    if not suite:
        return True
    if not suite.startswith(" "):
        return False  # par exemple « Lyrurus tetrixa » : un autre nom
    suite = suite.strip()
    auteur = (taxon.get("authority") or "").strip()
    lettre = premiere_lettre(auteur)
    if lettre.isupper():
        return premiere_lettre(suite) == lettre
    # Auteur commençant par une minuscule (« auct. non (Linnaeus, 1758) ») : le premier
    # mot doit être le même.
    return (
        bool(auteur)
        and suite.split()[0].rstrip(".").casefold() == auteur.split()[0].rstrip(".").casefold()
    )


def retirer_sp(nom: str) -> str:
    """Retire « sp. » ou « spp. » à la fin d'un nom.

    « Carabidae sp. » est ainsi cherché comme « Carabidae ».

    Paramètres :
        nom : le nom scientifique.
    """
    return re.sub(r"\s+spp?\.?$", "", nom, flags=re.IGNORECASE)


def nom_d_un_seul_mot(nom: str) -> str | None:
    """Renvoie le mot d'un nom d'un seul mot (genre, famille, ordre…).

    Le mot peut être suivi d'un auteur : la suite commence alors par une majuscule ou
    par une parenthèse.

    Paramètres :
        nom : le nom scientifique.

    Renvoie :
        Le premier mot ; None pour un nom avec épithète (espèce…).
    """
    mot, _, suite = nom.partition(" ")
    debut = suite[:1]
    if not suite or debut == "(" or debut.isupper():
        return mot
    return None


def taxons_de_la_reponse(reponse: dict | list, nom: str) -> list[dict]:
    """Renvoie les taxons d'une réponse TAXREF, après vérification de sa forme.

    Chaque taxon doit avoir un CD_NOM (id) et un CD_REF (referenceId) valides.

    Paramètres :
        reponse : le contenu JSON de la réponse.
        nom : le nom cherché, cité dans les messages d'erreur.

    Lève :
        ValueError : la réponse n'a pas de liste de taxons, ou un taxon n'a pas de CD_NOM
            ou de CD_REF valide.
    """
    bloc = reponse.get("_embedded") if isinstance(reponse, dict) else None
    taxons = bloc.get("taxa") if isinstance(bloc, dict) else None
    if not isinstance(taxons, list) or not all(isinstance(taxon, dict) for taxon in taxons):
        raise ValueError(f"Réponse TAXREF invalide pour le nom « {nom} ».")
    for taxon in taxons:
        try:
            normaliser_identifiant_taxref(taxon.get("id"))
            normaliser_identifiant_taxref(taxon.get("referenceId"))
        except ValueError as erreur:
            raise ValueError(
                f"Réponse TAXREF invalide pour le nom « {nom} » : CD_NOM ou CD_REF absent."
            ) from erreur
    return taxons


def chercher_nom_approche(nom: str) -> list[dict]:
    """Renvoie les taxons que TAXREF associe à ce nom, d'orthographe exacte ou approchée.

    Recherche /taxa/fuzzyMatch, limitée aux genres et aux rangs inférieurs.

    Paramètres :
        nom : le nom scientifique cherché.

    Lève :
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        ValueError : la réponse est mal formée (taxons_de_la_reponse).
        TraitementAnnule : l'annulation a été demandée.
    """
    reponse = charger_url_avec_nouveaux_essais(URL_FUZZYMATCH + urlencode({"term": nom}))
    return taxons_de_la_reponse(reponse, nom)


def rechercher(parametres: dict, nom: str) -> tuple[list[dict], int]:
    """Renvoie les taxons de la première page d'une recherche /taxa et le total annoncé.

    Paramètres :
        parametres : les paramètres de la recherche (champ cherché, taille de page).
        nom : le nom cherché, cité dans les messages d'erreur.

    Renvoie :
        Les taxons de la première page et le nombre total de taxons trouvés.

    Lève :
        ValueError : réponse mal formée ou pagination incohérente.
        ErreurTaxref, TraitementAnnule : voir chercher_nom_approche.
    """
    reponse = charger_url_avec_nouveaux_essais(URL_RECHERCHE + urlencode(parametres))
    taxons = taxons_de_la_reponse(reponse, nom)
    page = reponse.get("page")
    total = page.get("totalElements") if isinstance(page, dict) else None
    if type(total) is not int or total < len(taxons):
        raise ValueError(
            f"Réponse TAXREF invalide pour le nom « {nom} » : pagination absente ou incohérente."
        )
    return taxons, total


def chercher_mot(mot: str) -> list[dict]:
    """Renvoie les taxons de tout rang dont le nom contient ce mot.

    Recherche plein texte de TAXREF (/taxa?scientificNames=…) : les résultats sont à
    filtrer.

    Paramètres :
        mot : le mot cherché.

    Lève :
        ValueError : la recherche trouve plus de taxons qu'une page n'en contient
            (TAILLE_RECHERCHE), ou la réponse est mal formée.
        ErreurTaxref, TraitementAnnule : voir chercher_nom_approche.
    """
    taxons, total = rechercher({"scientificNames": mot, "size": TAILLE_RECHERCHE}, mot)
    if total > len(taxons):
        # Ne pas conclure sur une partie seulement des résultats.
        raise ValueError(f"Recherche TAXREF trop large pour le nom « {mot} » ({total} taxons).")
    return taxons


def est_synonyme(taxon: dict) -> bool:
    """Vrai si le nom de cette fiche est un synonyme et non le nom actuel de son taxon.

    Un synonyme a un CD_NOM différent de son CD_REF.

    Paramètres :
        taxon : la fiche TAXREF.
    """
    return normaliser_identifiant_taxref(taxon["id"]) != normaliser_identifiant_taxref(
        taxon["referenceId"]
    )


def regrouper_par_cd_ref(taxons: list[dict]) -> dict[str, dict]:
    """Garde un taxon par CD_REF.

    Pour un même CD_REF, le nom de référence passe avant ses synonymes.

    Paramètres :
        taxons : les fiches TAXREF trouvées.

    Renvoie :
        Une fiche par CD_REF, avec pour clé le CD_REF normalisé.
    """
    par_cd_ref = {}
    for taxon in sorted(taxons, key=est_synonyme):
        par_cd_ref.setdefault(normaliser_identifiant_taxref(taxon["referenceId"]), taxon)
    return par_cd_ref


def decrire_candidat(cd_ref: str, taxon: dict) -> str:
    """Décrit un taxon possible, pour les messages d'ambiguïté.

    Par exemple « 196708 Prunella L., 1753 (Genre, Plantes) », ou pour un synonyme
    « 774678 Bufo spinosus (Daudin, 1803), sous le nom Bufo bufo auct. non
    (Linnaeus, 1758) (Espèce, Animaux) ».

    Paramètres :
        cd_ref : le CD_REF du taxon.
        taxon : la fiche TAXREF trouvée (nom de référence, nom complet, rang, règne).
    """
    regne = taxon.get("vernacularKingdomName") or taxon.get("kingdomName")
    texte = f"{cd_ref} {taxon.get('referenceName')}"
    if taxon.get("fullName") != taxon.get("referenceName"):
        texte += f", sous le nom {taxon.get('fullName')}"
    return f"{texte} ({taxon.get('rankName')}, {regne})"


def rattacher_nom_scientifique(nom_entree: str) -> Rattachement:
    """Rattache un nom à un seul CD_REF, ou explique pourquoi c'est impossible.

    Le nom, sans « sp. » final, est cherché avec une orthographe exacte ou approchée
    (chercher_nom_approche) ; sans nom identique, un nom d'un seul mot est aussi cherché
    parmi tous les rangs (chercher_mot). Résultats possibles :
    - NON_TROUVE : aucun taxon, même d'orthographe approchée ;
    - AMBIGU : plusieurs taxons possibles, sans moyen de choisir ;
    - AUTRE_SENS : plusieurs taxons, mais le nom n'est le nom actuel que de l'un d'eux ;
    - CORRIGE : un seul taxon, de nom approché ;
    - SYNONYME ou TROUVE : un seul taxon, de nom identique.

    Paramètres :
        nom_entree : le nom scientifique, tel qu'il figure dans la colonne.

    Renvoie :
        Le rattachement, avec son résultat et son explication.

    Lève :
        ErreurTaxref, ValueError, TraitementAnnule : voir chercher_nom_approche et
            chercher_mot.
    """
    terme = retirer_sp(nom_entree)
    approches = chercher_nom_approche(terme)
    identiques = [taxon for taxon in approches if correspond_au_nom(terme, taxon)]
    mot = nom_d_un_seul_mot(terme)
    if not identiques and mot:
        # fuzzyMatch ignore les rangs au-dessus du genre : famille, ordre, classe…
        identiques = [taxon for taxon in chercher_mot(mot) if correspond_au_nom(terme, taxon)]

    par_cd_ref = regrouper_par_cd_ref(identiques or approches)
    if not par_cd_ref:
        detail = "Aucun taxon TAXREF ne porte ce nom, même avec une orthographe approchée."
        if re.search(r"(?:^|\s)(?:cf|aff)(?:\.|\s|$)", nom_entree, flags=re.IGNORECASE):
            detail += (
                " Les mentions « cf. » et « aff. » (identification incertaine) ne "
                "sont pas interprétées."
            )
        return Rattachement(nom_entree, NON_TROUVE, detail=detail)

    if len(par_cd_ref) > 1:
        # Nom actuel d'un seul des taxons possibles : rattaché à celui-ci, mais signalé.
        actuels = [cd_ref for cd_ref, taxon in par_cd_ref.items() if not est_synonyme(taxon)]
        if identiques and len(actuels) == 1:
            retenu = actuels[0]
            autres = " ; ".join(
                decrire_candidat(cd_ref, taxon)
                for cd_ref, taxon in par_cd_ref.items()
                if cd_ref != retenu
            )
            return Rattachement(
                nom_entree,
                AUTRE_SENS,
                retenu,
                detail=(
                    f"Nom actuel de ce taxon, mais il désigne aussi : {autres}. Vérifier le "
                    "taxon visé ; pour l'autre sens, écrire son nom actuel dans le fichier "
                    "d'entrée."
                ),
            )

        candidats = " ; ".join(
            decrire_candidat(cd_ref, taxon) for cd_ref, taxon in par_cd_ref.items()
        )
        if identiques:
            detail = (
                f"{len(par_cd_ref)} taxons portent ce nom : {candidats}. Indiquer "
                "l'auteur du nom dans le fichier d'entrée peut lever l'ambiguïté."
            )
        else:
            detail = (
                f"Aucun taxon ne porte exactement ce nom ; {len(par_cd_ref)} noms "
                f"approchants : {candidats}. Corriger le nom dans le fichier d'entrée."
            )
        return Rattachement(nom_entree, AMBIGU, detail=detail)

    ((cd_ref, taxon),) = par_cd_ref.items()
    cd_nom = normaliser_identifiant_taxref(taxon["id"])
    if not identiques:
        precision = ", synonyme" if cd_nom != cd_ref else ""
        return Rattachement(
            nom_entree,
            CORRIGE,
            cd_ref,
            detail=(
                "Aucun taxon ne porte exactement ce nom : TAXREF a retenu le nom approchant "
                f"« {taxon.get('fullName')} » (CD_NOM {cd_nom}{precision})."
            ),
        )
    if cd_nom != cd_ref:
        return Rattachement(
            nom_entree,
            SYNONYME,
            cd_ref,
            detail=(f"Synonyme : « {taxon.get('fullName')} » (CD_NOM {cd_nom})."),
        )
    return Rattachement(nom_entree, TROUVE, cd_ref)


def sans_article(nom: str) -> str:
    """Retire l'article d'un nom vernaculaire.

    « Citron (Le) » et « Le Citron » donnent « Citron ». Les espaces sont simplifiés.

    Paramètres :
        nom : le nom vernaculaire.
    """
    return ARTICLE_INITIAL.sub("", ARTICLE_FINAL.sub("", " ".join(nom.split())))


def cle_nom_vernaculaire(nom: str) -> str:
    """Renvoie la forme de comparaison d'un nom vernaculaire.

    Le nom est écrit sans article, majuscules, accents, espaces, traits d'union ni
    apostrophes : « Rouge-gorge familier » et « Rougegorge familier » ont la même forme.

    Paramètres :
        nom : le nom vernaculaire.
    """
    return re.sub(r"[\s\-'’]+", "", sans_accents(sans_article(nom).casefold()))


def cle_cellule_vernaculaire(texte: str) -> str:
    """Renvoie la forme de comparaison d'une cellule de noms vernaculaires.

    La cellule contient un nom, ou une liste de noms séparés par des virgules ; deux
    cellules de même forme ne sont cherchées qu'une fois.

    Paramètres :
        texte : le texte de la cellule.

    Renvoie :
        Les formes de comparaison des noms (cle_nom_vernaculaire), séparées par des
        virgules.
    """
    return ",".join(cle_nom_vernaculaire(nom) for nom in texte.split(","))


def noms_vernaculaires(taxon: dict) -> list[str]:
    """Renvoie les noms vernaculaires d'une fiche TAXREF, dans l'ordre de TAXREF.

    Paramètres :
        taxon : la fiche TAXREF (champ frenchVernacularName, noms séparés par des
            virgules).

    Renvoie :
        Les noms ; une liste vide si la fiche n'en a pas.
    """
    texte = taxon.get("frenchVernacularName")
    if not isinstance(texte, str):
        return []
    return [nom.strip() for nom in texte.split(",") if nom.strip()]


def porte_le_nom(taxon: dict, cles_entree: list[str]) -> bool:
    """Vrai si la fiche porte ce nom vernaculaire.

    Pour une cellule qui recopie une liste TAXREF (« Citron (Le), Limon (Le), Piéride du
    Nerprun (La) »), il faut toute la liste, dans le même ordre.

    Paramètres :
        taxon : la fiche TAXREF.
        cles_entree : les formes de comparaison des noms de la cellule
            (cle_nom_vernaculaire).
    """
    cles = [cle_nom_vernaculaire(nom) for nom in noms_vernaculaires(taxon)]
    if len(cles_entree) == 1:
        return cles_entree[0] in cles
    return cles == cles_entree


def terme_de_recherche(nom: str) -> str:
    """Renvoie le texte envoyé à TAXREF, sans article ni apostrophe.

    Le pare-feu du serveur refuse « Verge-d'or (La) », alors que « Verge-d or » donne
    les mêmes fiches.

    Paramètres :
        nom : le nom vernaculaire.
    """
    return " ".join(sans_article(nom).replace("'", " ").replace("’", " ").split())


def variantes_soudees(terme: str) -> list[str]:
    """Renvoie les variantes du texte où deux mots voisins sont soudés.

    Une jonction (espace ou trait d'union) est retirée à la fois : TAXREF écrit
    « Rougegorge familier », introuvable en cherchant « Rouge-gorge familier ».

    Paramètres :
        terme : le texte de recherche.

    Renvoie :
        Une variante par jonction, dans l'ordre du texte.
    """
    return [
        terme[: jonction.start()] + terme[jonction.end() :]
        for jonction in re.finditer(r"[\s\-]+", terme)
    ]


def chercher_nom_vernaculaire(terme: str) -> list[dict] | None:
    """Renvoie les fiches dont un nom vernaculaire contient ce texte.

    Paramètres :
        terme : le texte de recherche (terme_de_recherche).

    Renvoie :
        Les fiches ; None si TAXREF en trouve plus qu'une page n'en contient
        (TAILLE_MAX_RECHERCHE) : le nom est trop général pour conclure.

    Lève :
        ErreurTaxref, ValueError, TraitementAnnule : voir rechercher.
    """
    taxons, total = rechercher(
        {"frenchVernacularNames": terme, "size": TAILLE_MAX_RECHERCHE}, terme
    )
    return taxons if total == len(taxons) else None


def identifiant_parent(taxon: dict) -> str | None:
    """Renvoie le CD_NOM du taxon parent d'une fiche.

    Paramètres :
        taxon : la fiche TAXREF (champ parentId).

    Renvoie :
        Le CD_NOM normalisé ; None s'il manque (fiche d'un synonyme) ou s'il est
        invalide.
    """
    try:
        return normaliser_identifiant_taxref(taxon.get("parentId"))
    except ValueError:
        return None


def departager(
    par_cd_ref: dict[str, dict],
    cle_entree: str,
    code_presence: str = CODE_PRESENCE_METROPOLE,
    nom_presence: str = NOM_PRESENCE_METROPOLE,
) -> tuple[dict[str, dict], dict[str, str], bool]:
    """Choisit entre plusieurs taxons qui portent le même nom vernaculaire.

    Règles, dans l'ordre :
    1. un taxon de rang inférieur à l'espèce est écarté si son parent porte aussi le nom
       (Grenouille rousse : l'espèce, pas sa sous-espèce nominale) ;
    2. une espèce est préférée à son genre (Myrtille : Vaccinium myrtillus) ;
    3. un seul taxon présent sur le territoire étudié, d'après son champ de présence
       code_presence (Merle noir : en métropole, le merle, pas un stourne de
       Nouvelle-Calédonie ; en Nouvelle-Calédonie, le stourne). Un taxon écarté est dit
       « non présent » si TAXREF lui donne un autre statut (absent, disparu…), et sa
       présence « non renseignée » si le champ est vide ;
    4. un seul taxon dont c'est le nom vernaculaire principal, le premier de sa liste
       TAXREF (Gobemouche gris : l'oiseau, pas l'araignée dont c'est le quatrième nom).

    Paramètres :
        par_cd_ref : les taxons qui portent le nom, avec pour clé leur CD_REF.
        cle_entree : la forme de comparaison du nom cherché (cle_nom_vernaculaire).
        code_presence : le champ de présence TAXREF du territoire étudié (« fr » pour la
            France métropolitaine, « gua » pour la Guadeloupe…).
        nom_presence : ce territoire, tel qu'écrit dans les raisons (« en France
            métropolitaine »).

    Renvoie :
        Les taxons restants ; la raison de chaque taxon écarté, avec pour clé son
        CD_REF ; et s'il faut signaler le choix : oui si les règles 2 à 4 ont servi, la
        règle 1 ne changeant pas le taxon désigné.
    """
    restants = dict(par_cd_ref)
    ecartes: dict[str, str] = {}
    a_signaler = False
    for cd_ref, taxon in par_cd_ref.items():
        parent = identifiant_parent(taxon)
        if parent not in par_cd_ref:
            continue
        if taxon.get("rankId") in RANGS_INFRASPECIFIQUES:
            restants.pop(cd_ref, None)
            ecartes[cd_ref] = f"rang inférieur, inclus dans le taxon {parent}"
        elif taxon.get("rankId") == RANG_ESPECE and parent in restants:
            del restants[parent]
            ecartes[parent] = f"rang supérieur, qui contient l'espèce {cd_ref}"
            a_signaler = True
    if len(restants) > 1:
        presents = {
            cd_ref: taxon
            for cd_ref, taxon in restants.items()
            if taxon.get(code_presence) in STATUTS_PRESENCE
        }
        if presents and len(presents) < len(restants):
            for cd_ref in restants.keys() - presents.keys():
                # Un champ vide n'est pas une absence : TAXREF ne dit rien de ce territoire.
                if restants[cd_ref].get(code_presence):
                    ecartes[cd_ref] = f"non présent {nom_presence} selon TAXREF"
                else:
                    ecartes[cd_ref] = f"présence {nom_presence} non renseignée dans TAXREF"
            restants, a_signaler = presents, True
    if len(restants) > 1:
        principaux = {
            cd_ref: taxon
            for cd_ref, taxon in restants.items()
            if [cle_nom_vernaculaire(nom) for nom in noms_vernaculaires(taxon)[:1]] == [cle_entree]
        }
        if len(principaux) == 1:
            for cd_ref in restants.keys() - principaux.keys():
                ecartes[cd_ref] = "ce n'est pas son nom vernaculaire principal"
            restants, a_signaler = principaux, True
    return restants, ecartes, a_signaler


def rattacher_nom_vernaculaire(
    nom_entree: str,
    code_presence: str = CODE_PRESENCE_METROPOLE,
    nom_presence: str = NOM_PRESENCE_METROPOLE,
) -> Rattachement:
    """Rattache un nom vernaculaire à un seul CD_REF, ou explique pourquoi c'est impossible.

    La cellule peut aussi contenir une liste de noms recopiée de TAXREF. Pas de
    correction d'orthographe. Le premier nom est cherché (chercher_nom_vernaculaire),
    puis, sans nom identique, ses variantes soudées (variantes_soudees). S'il reste
    plusieurs taxons de ce nom, departager choisit entre eux.

    Paramètres :
        nom_entree : le nom ou la liste de noms, tel qu'il figure dans la colonne.
        code_presence, nom_presence : le champ de présence TAXREF du territoire étudié et
            son nom dans les explications, transmis à departager.

    Renvoie :
        Le rattachement, avec son résultat (NON_TROUVE, AMBIGU, AUTRE_SENS ou TROUVE) et
        son explication.

    Lève :
        ValueError : le serveur TAXREF refuse la recherche (erreur 403), ou sa réponse
            est mal formée.
        ErreurTaxref : autre erreur de TAXREF, même après de nouveaux essais.
        TraitementAnnule : l'annulation a été demandée.
    """
    noms_entree = [nom.strip() for nom in nom_entree.split(",") if nom.strip()]
    cles_entree = [cle_nom_vernaculaire(nom) for nom in noms_entree]
    if not cles_entree or not all(cles_entree):
        return Rattachement(nom_entree, NON_TROUVE, detail="Nom vide une fois l'article retiré.")

    # Recherche sur le premier nom (pour une liste aussi) ; si aucun nom n'est identique,
    # nouvel essai avec deux mots voisins soudés.
    terme = terme_de_recherche(noms_entree[0])
    identiques, liste_differente, trop_general = [], False, None
    for variante in [terme] + variantes_soudees(terme):
        try:
            taxons = chercher_nom_vernaculaire(variante)
        except ErreurTaxref as erreur:
            if erreur.code_http != 403:
                raise
            raise ValueError(
                f"Le serveur TAXREF a refusé la recherche du nom « {nom_entree} » (erreur "
                "403, protection du site). Si l'erreur se répète avec d'autres noms, "
                "réessayez plus tard ; sinon, modifiez ce nom dans le fichier d'entrée."
            ) from erreur
        if taxons is None:
            trop_general = trop_general or variante
            continue
        identiques = [taxon for taxon in taxons if porte_le_nom(taxon, cles_entree)]
        if not identiques and len(cles_entree) > 1:
            # Liste d'une autre version de TAXREF : son premier nom suffit.
            identiques = [taxon for taxon in taxons if porte_le_nom(taxon, cles_entree[:1])]
            liste_differente = bool(identiques)
        if identiques:
            break

    par_cd_ref = regrouper_par_cd_ref(identiques)
    if not par_cd_ref:
        if trop_general:
            detail = (
                f"Nom trop général : plus de {TAILLE_MAX_RECHERCHE} fiches TAXREF "
                f"contiennent « {trop_general} », le nom n'a pas pu être vérifié. "
                "Préciser le nom dans le fichier d'entrée."
            )
        else:
            detail = (
                "Aucun taxon TAXREF ne porte ce nom vernaculaire (sans tenir compte "
                "des majuscules, des accents, des traits d'union ni de l'article)."
            )
        return Rattachement(nom_entree, NON_TROUVE, detail=detail)

    retenus, ecartes, a_signaler = departager(
        par_cd_ref, cles_entree[0], code_presence, nom_presence
    )
    if len(retenus) > 1:
        candidats = " ; ".join(
            decrire_candidat(cd_ref, taxon) for cd_ref, taxon in retenus.items()
        )
        return Rattachement(
            nom_entree,
            AMBIGU,
            detail=(
                f"{len(retenus)} taxons portent ce nom : {candidats}. Écrire le nom "
                "scientifique dans le fichier d'entrée."
            ),
        )

    ((cd_ref, _),) = retenus.items()
    # Chaque autre taxon de ce nom, avec la raison pour laquelle il est écarté.
    autres = " ; ".join(
        f"{decrire_candidat(autre, taxon)} : {ecartes[autre]}"
        for autre, taxon in par_cd_ref.items()
        if autre != cd_ref
    )
    details = []
    if liste_differente:
        details.append(
            "Liste de noms différente de celle de TAXREF : taxon retenu d'après son premier nom."
        )
    if a_signaler:
        details.append(
            f"Ce nom désigne aussi : {autres}. Vérifier le taxon visé ; pour un "
            "autre sens, écrire son nom scientifique dans le fichier d'entrée."
        )
        return Rattachement(nom_entree, AUTRE_SENS, cd_ref, detail=" ".join(details))
    if autres:
        details.append(f"Nom aussi porté par : {autres}.")
    return Rattachement(nom_entree, TROUVE, cd_ref, detail=" ".join(details))


def cle_de_tri(rattachement: Rattachement) -> tuple[int, str]:
    """Renvoie la clé de tri d'un rattachement : problèmes d'abord, puis ordre alphabétique.

    Les problèmes viennent dans l'ordre de ORDRE_RESULTATS (non trouvés, ambigus, puis à
    vérifier) ; l'ordre alphabétique est celui du nom d'entrée, sans tenir compte des
    majuscules.

    Paramètres :
        rattachement : le rattachement à classer.
    """
    return ORDRE_RESULTATS.index(rattachement.resultat), rattachement.nom_entree.casefold()


def construire_correspondance(
    rattachements: list[Rattachement], lignes_par_nom: pd.Series
) -> pd.DataFrame:
    """Construit la feuille « Correspondance des noms ».

    Une ligne par nom différent, les problèmes en tête (cle_de_tri), pour vérifier chaque
    rattachement.

    Paramètres :
        rattachements : un rattachement par nom différent de la colonne.
        lignes_par_nom : le nombre de lignes de chaque nom dans les données d'entrée.

    Renvoie :
        Le tableau de la feuille : nom d'entrée, nombre de lignes, CD_REF retenu, nom
        scientifique, nom vernaculaire, rang, résultat et détail.
    """
    return pd.DataFrame(
        [
            {
                "Nom d'entrée": rattachement.nom_entree,
                "Nombre de lignes": int(lignes_par_nom[rattachement.nom_entree]),
                "CD_REF retenu": rattachement.cd_ref,
                "Nom scientifique": rattachement.nom_reference,
                "Nom vernaculaire": rattachement.noms_vernaculaires,
                "Rang": rattachement.rang,
                "Résultat": rattachement.resultat,
                "Détail": rattachement.detail,
            }
            for rattachement in sorted(rattachements, key=cle_de_tri)
        ]
    )


def resumer_correspondance(rattachements: list[Rattachement]) -> str | None:
    """Écrit le message de fin de traitement sur les noms non rattachés ou à vérifier.

    Le message donne le bilan par résultat, puis cite les noms concernés (dix au plus,
    NOMBRE_MAX_NOMS_AVERTISSEMENT) ; la feuille « Correspondance des noms » les détaille
    tous.

    Paramètres :
        rattachements : un rattachement par nom différent de la colonne.

    Renvoie :
        Le message ; None si aucun nom n'est à signaler.
    """
    a_signaler = sorted(
        (rattachement for rattachement in rattachements if rattachement.resultat in A_SIGNALER),
        key=cle_de_tri,
    )
    if not a_signaler:
        return None
    compte = Counter(rattachement.resultat for rattachement in a_signaler)
    bilan = []
    if compte[NON_TROUVE] + compte[AMBIGU]:
        bilan.append(
            quantite(compte[NON_TROUVE] + compte[AMBIGU], "nom non rattaché", "noms non rattachés")
            + ", dont les lignes restent sans statut"
        )
    if compte[CORRIGE]:
        bilan.append(
            quantite(compte[CORRIGE], "nom rattaché", "noms rattachés")
            + " après correction de l'orthographe par TAXREF, à vérifier"
        )
    if compte[AUTRE_SENS]:
        bilan.append(
            quantite(compte[AUTRE_SENS], "nom rattaché", "noms rattachés")
            + " malgré un autre sens possible, à vérifier"
        )
    details = []
    for rattachement in a_signaler[:NOMBRE_MAX_NOMS_AVERTISSEMENT]:
        if rattachement.resultat == CORRIGE:
            fin = f"orthographe corrigée en {rattachement.nom_reference}, à vérifier"
        elif rattachement.resultat == AUTRE_SENS:
            fin = f"rattaché à {rattachement.nom_reference}, autre sens possible, à vérifier"
        else:
            fin = rattachement.resultat.lower()
        details.append(f"- « {rattachement.nom_entree} » : {fin}")
    if len(a_signaler) > NOMBRE_MAX_NOMS_AVERTISSEMENT:
        details.append(
            f"- et {quantite(len(a_signaler) - NOMBRE_MAX_NOMS_AVERTISSEMENT, 'autre')}"
            " : voir la feuille."
        )
    return (
        "Rattachement des noms à TAXREF, sur "
        f"{quantite(len(rattachements), 'nom différent', 'noms différents')} : "
        + " ; ".join(bilan)
        + ". La feuille « Correspondance des noms » détaille "
        "chaque nom.\n\n" + "\n".join(details)
    )


def presence_du_choix(region: str | None) -> tuple[str, str]:
    """Donne le champ de présence TAXREF et le nom du territoire de la région choisie.

    Paramètres :
        region : l'ancienne région de métropole (clé de regions.NOUVELLES_REGIONS) ou le
            territoire d'outre-mer (clé de territoires_outre_mer.TERRITOIRES_OUTRE_MER)
            choisi dans les options ; None pour la France métropolitaine.

    Renvoie :
        Le champ de présence (« fr », « gua »…) et le nom du territoire tel qu'écrit dans
        les explications (« en France métropolitaine », « en Guadeloupe »…).

    Lève :
        ValueError : région ou territoire inconnu.
    """
    if region is None or region in NOUVELLES_REGIONS:
        return CODE_PRESENCE_METROPOLE, NOM_PRESENCE_METROPOLE
    if region in TERRITOIRES_OUTRE_MER:
        territoire = TERRITOIRES_OUTRE_MER[region]
        return territoire.code_presence, territoire.nom_presence
    raise ValueError(f"La région ou le territoire {region!r} est inconnu.")


def rattacher_noms(
    tableau: pd.DataFrame,
    colonne: str,
    type_entree: str,
    progression: Avancement | None = None,
    region: str | None = None,
) -> tuple[pd.DataFrame, str, pd.DataFrame, str | None]:
    """Rattache chaque nom de la colonne à son CD_REF.

    Les noms sont des noms scientifiques ou des noms vernaculaires, selon type_entree.
    Les noms d'origine restent intacts.

    Paramètres :
        tableau : les données d'entrée.
        colonne : le nom de la colonne des noms.
        type_entree : TYPE_NOMS_SCIENTIFIQUES ou TYPE_NOMS_VERNACULAIRES.
        progression : reçoit l'avancement, en pourcentage ; None pour ne rien suivre.
        region : la région ou le territoire choisi dans les options, dont le champ de
            présence départage les taxons de même nom vernaculaire (presence_du_choix) ;
            None pour la France métropolitaine.

    Renvoie :
        Une copie des données avec une colonne technique de CD_REF (vide pour un nom non
        rattaché), le nom de cette colonne, la feuille « Correspondance des noms » et,
        s'il y a des noms non rattachés ou à vérifier, le message à afficher (sinon None).

    Lève :
        ValueError : type_entree inattendu, région inconnue (noms vernaculaires), colonne
            sans nom, aucun nom rattaché, recherche refusée par le serveur TAXREF (erreur
            403), ou réponse TAXREF mal formée ou contradictoire.
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée.
    """
    if type_entree == TYPE_NOMS_SCIENTIFIQUES:
        rattacher, cle, contenu = (
            rattacher_nom_scientifique,
            str.casefold,
            "des noms scientifiques",
        )
    elif type_entree == TYPE_NOMS_VERNACULAIRES:
        code_presence, nom_presence = presence_du_choix(region)
        rattacher, cle, contenu = (
            # Le territoire est fixé d'avance : rattacher(nom) suffit ensuite.
            partial(
                rattacher_nom_vernaculaire, code_presence=code_presence, nom_presence=nom_presence
            ),
            cle_cellule_vernaculaire,
            "des noms vernaculaires",
        )
    else:
        raise ValueError(f"Contenu de colonne inattendu : {type_entree!r}.")

    noms = tableau[colonne].map(nettoyer_nom)
    distincts = list(dict.fromkeys(noms.dropna()))
    if not distincts:
        raise ValueError("La colonne sélectionnée ne contient aucun nom.")

    # Une seule recherche par nom, sans tenir compte des majuscules (ni, pour les noms
    # vernaculaires, des accents, traits d'union et articles).
    par_cle: dict[str, Rattachement] = {}
    for numero, nom in enumerate(distincts, start=1):
        if cle(nom) not in par_cle:
            par_cle[cle(nom)] = rattacher(nom)
        if progression is not None:
            progression.emit(100 * numero / len(distincts))

    cd_refs = sorted(
        {
            rattachement.cd_ref
            for rattachement in par_cle.values()
            if rattachement.cd_ref is not None
        },
        key=ordre_identifiant,
    )
    if not cd_refs:
        exemples = ", ".join(f"« {nom} »" for nom in distincts[:5])
        raise ValueError(
            f"Aucun des {len(distincts)} noms de la colonne n'a pu être rattaché à TAXREF "
            f"(par exemple {exemples}). Vérifiez que la colonne choisie contient bien "
            f"{contenu}."
        )

    # Nom et rang du taxon de référence, lus sur sa fiche : ceux d'un synonyme peuvent
    # différer (une sous-espèce synonyme d'une espèce, par exemple).
    fiches = charger_fiches_taxons(pd.Series(cd_refs))
    for rattachement in par_cle.values():
        if rattachement.cd_ref is None:
            continue
        identite = identite_taxon(rattachement.cd_ref, fiches[rattachement.cd_ref])
        if identite["cd_ref"] != rattachement.cd_ref:
            raise ValueError(
                f"TAXREF se contredit : le CD_REF {rattachement.cd_ref} "
                f"renvoie vers le CD_REF {identite['cd_ref']}."
            )
        rattachement.nom_reference = identite["nom"]
        rattachement.noms_vernaculaires = identite["nom_vernaculaire"]
        rattachement.rang = fiches[rattachement.cd_ref].get("rankName")

    rattachements = [replace(par_cle[cle(nom)], nom_entree=nom) for nom in distincts]
    cd_ref_par_nom = {
        rattachement.nom_entree: rattachement.cd_ref for rattachement in rattachements
    }

    # Colonne technique, sans écraser une colonne existante, utilisée ensuite comme une
    # colonne de CD_REF ; les noms d'origine restent intacts.
    colonne_cd_ref = "_cd_ref_rattache"
    while colonne_cd_ref in tableau.columns:
        colonne_cd_ref += "_"
    donnees = tableau.copy()
    donnees[colonne_cd_ref] = noms.map(cd_ref_par_nom)

    correspondance = construire_correspondance(rattachements, noms.value_counts())
    return donnees, colonne_cd_ref, correspondance, resumer_correspondance(rattachements)
