# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Lecture des statuts et des fiches (taxons, sources) dans l'API TAXREF (modèle).

charger_statuts lit, par lots d'identifiants, les lignes de statut des types demandés
(https://taxref.mnhn.fr/api/status/search/lines) et vérifie, type par type, qu'aucune ne
manque ; les vérifications restées sans solution forment la feuille « Contrôle TAXREF ».
charger_fiches_taxons et charger_noms_vernaculaires lisent les fiches des taxons
(https://taxref.mnhn.fr/api/taxa), et charger_fiches_sources celles des documents cités
par les statuts (https://taxref.mnhn.fr/api/sources). Chaque requête passe par
charger_url, qui vérifie l'annulation ; seuls les incidents temporaires donnent lieu à
un nouvel essai.
"""

import json
import logging
import math
import re
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, urlencode, urlsplit

import pandas as pd
import requests

from modele.annulation import attendre, verifier_annulation
from modele.avancement import Avancement
from modele.erreurs import ErreurTaxref
from modele.textes import quantite
from modele.types_statuts import TypeStatut

# Messages du terminal : leur affichage est réglé au lancement (main.configurer_terminal).
journal = logging.getLogger(__name__)


class ErreurComptageStatuts(ValueError):
    """Le nombre de statuts annoncé ne correspond pas aux lignes reçues."""


def normaliser_identifiant_taxref(valeur: object) -> str:
    """Convertit un identifiant TAXREF valide en chaîne d'entiers.

    Sont acceptés les chiffres seuls ou suivis d'une partie décimale nulle
    (« 61057.0 ») ; les zéros initiaux sont retirés.

    Paramètres :
        valeur : l'identifiant lu (nombre ou texte), espaces autour compris.

    Renvoie :
        L'identifiant écrit en chiffres, par exemple « 61057 ».

    Lève :
        ValueError : la valeur n'est pas un entier positif.
    """
    texte = str(valeur).strip()

    # Accepte les chiffres seuls ou suivis d'une partie décimale nulle.
    if not re.fullmatch(r"[0-9]+(?:\.0+)?", texte):
        raise ValueError(f"Identifiant TAXREF invalide : {valeur!r}")

    partie_entiere = texte.split(".")[0]
    identifiant = int(partie_entiere)

    if identifiant <= 0:
        raise ValueError(f"Identifiant TAXREF invalide : {valeur!r}")

    return str(identifiant)


def decouper_en_urls(
    identifiants: pd.Series,
    avant_identifiants: str,
    apres_identifiants: str,
    fin_adresse: str,
    longueur_max: int = 2048,
) -> list[str]:
    """Répartit les identifiants en adresses de recherche TAXREF de longueur limitée.

    Chaque identifiant devient un paramètre « taxrefId=… » ; les doublons sont retirés.
    Chaque adresse réunit autant d'identifiants que possible sans dépasser longueur_max
    caractères. fin_adresse est comptée dans la longueur mais n'est pas ajoutée aux
    adresses : charger_statuts n'en garde que les identifiants.

    Paramètres :
        identifiants : les identifiants TAXREF normalisés.
        avant_identifiants : le début de l'adresse, placé avant les identifiants.
        apres_identifiants : le texte placé après les identifiants.
        fin_adresse : la fin d'adresse prévue (taille de page, filtre de type), comptée
            dans la longueur seulement.
        longueur_max : la longueur maximale d'une adresse, en caractères.

    Renvoie :
        Les adresses, une par lot d'identifiants.

    Lève :
        ValueError : un identifiant seul dépasse déjà la longueur maximale.
    """
    # Convertir les valeurs en une liste de paramètres
    parametres = [f"taxrefId={identifiant}" for identifiant in identifiants.drop_duplicates()]

    # Longueur constante des parties fixes de l'URL
    longueur_fixe = 3 + len(avant_identifiants + apres_identifiants + fin_adresse)

    # Liste des URL générées
    urls = []
    groupe_courant = []
    longueur_courante = longueur_fixe

    for parametre in parametres:
        if longueur_fixe + len(parametre) > longueur_max:
            raise ValueError("Un identifiant TAXREF produit une adresse de recherche trop longue.")
        # Longueur potentielle si on ajoute le paramètre actuel
        longueur_parametre = len(parametre) + (
            1 if groupe_courant else 0
        )  # +1 pour le '&' si ce n'est pas le premier paramètre

        if longueur_courante + longueur_parametre > longueur_max:
            # Ajouter l'URL actuelle à la liste
            chaine_parametres = "&".join(groupe_courant)
            urls.append(f"{avant_identifiants}{chaine_parametres}{apres_identifiants}")

            # Réinitialiser pour un nouveau groupe
            groupe_courant = [parametre]
            longueur_courante = longueur_fixe + len(parametre)
        else:
            # Ajouter le paramètre au groupe actuel
            groupe_courant.append(parametre)
            longueur_courante += longueur_parametre

    # Ajouter la dernière URL si elle n'a pas encore été ajoutée
    if groupe_courant:
        chaine_parametres = "&".join(groupe_courant)
        urls.append(f"{avant_identifiants}{chaine_parametres}{apres_identifiants}")

    return urls


def filtrer_types_statuts(statuts: pd.DataFrame, types_statuts: list[TypeStatut]) -> pd.DataFrame:
    """Garde les types de statuts souhaités à partir de leur code TAXREF.

    Le code du type (« PN »…) est lu à la fin du lien vers le type de statut. Les lignes
    gardées reçoivent le nom du type utilisé par le programme (colonne statusTypeName) ;
    le libellé reçu de TAXREF est conservé dans la colonne statusTypeName_api. Les
    lignes en double sont retirées.

    Paramètres :
        statuts : les lignes de statut reçues de TAXREF, avec la colonne
            _links_statusType_href.
        types_statuts : les types de statuts à garder.

    Renvoie :
        Une copie des lignes des types demandés, avec la colonne statusTypeId (le code
        du type).

    Lève :
        ValueError : le lien vers le type de statut est absent ou illisible.
    """
    colonne_lien = "_links_statusType_href"

    if colonne_lien not in statuts.columns:
        raise ValueError("La réponse TAXREF ne contient pas les liens vers les types de statuts.")

    statuts = statuts.copy()

    # Extrait par exemple « PN » depuis une adresse se terminant par /status/types/PN.
    statuts["statusTypeId"] = statuts[colonne_lien].str.extract(
        r"/status/types/([^/?#]+)/*(?:[?#].*)?$",
        expand=False,
    )

    if statuts["statusTypeId"].isna().any():
        raise ValueError("Le type de statut TAXREF est absent ou illisible pour certaines lignes.")

    # Associe chaque code TAXREF au nom utilisé dans le programme.
    noms_par_code = {type_statut.code_type: type_statut.nom for type_statut in types_statuts}

    statuts = statuts[statuts["statusTypeId"].isin(noms_par_code)].copy()

    # Conserve le libellé reçu de TAXREF avant de le remplacer par le nom du projet.
    statuts["statusTypeName_api"] = statuts["statusTypeName"]
    statuts["statusTypeName"] = statuts["statusTypeId"].map(noms_par_code)

    return statuts.drop_duplicates()


def charger_url(url: str) -> dict | list:
    """Récupère une réponse JSON depuis l'API TAXREF.

    L'annulation est vérifiée avant la requête. Le délai d'attente est de 30 secondes.
    Aucun nouvel essai n'est fait ici (voir charger_url_avec_nouveaux_essais).

    Paramètres :
        url : l'adresse complète de la requête.

    Renvoie :
        Le contenu JSON de la réponse.

    Lève :
        ErreurTaxref : TAXREF est injoignable, ne répond pas à temps, répond avec un code
            HTTP autre que 200 ou envoie un contenu qui n'est pas du JSON.
        TraitementAnnule : l'annulation a été demandée.
    """
    # Point de contrôle de l'annulation : toutes les étapes passent par ici.
    verifier_annulation()

    try:
        reponse = requests.get(
            url,
            headers={"Accept": "application/hal+json;version=1"},
            timeout=30,
        )
    except requests.exceptions.Timeout as erreur:
        raise ErreurTaxref(
            texte_reponse="Le délai d'attente de l'API TAXREF a été dépassé."
        ) from erreur
    except requests.exceptions.RequestException as erreur:
        raise ErreurTaxref(texte_reponse="Impossible de contacter l'API TAXREF.") from erreur

    if reponse.status_code != 200:
        raise ErreurTaxref(
            reponse.status_code,
            reponse.text,
            attente_demandee=reponse.headers.get("Retry-After"),
        )

    try:
        contenu = reponse.json()
    except requests.exceptions.JSONDecodeError as erreur:
        raise ErreurTaxref(
            reponse.status_code,
            "La réponse de l'API TAXREF n'est pas un JSON valide.",
        ) from erreur

    return contenu


NOMBRE_TENTATIVES_TAXREF = 3
DELAI_INITIAL_NOUVEL_ESSAI = 2
DELAI_MAX_NOUVEL_ESSAI = 30
# Incidents passagers : un nouvel essai a des chances d'aboutir. 520 à 524 viennent de
# Cloudflare, placé devant le site de TAXREF : le serveur de TAXREF n'a pas répondu ou
# est momentanément injoignable (documentation Cloudflare, « Cloudflare 5xx errors »).
CODES_HTTP_TEMPORAIRES = {408, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524}


def attendre_avant_nouvel_essai(tentative: int, erreur: ErreurTaxref) -> None:
    """Attend entre deux essais, sans ignorer le délai demandé par TAXREF.

    Le délai de précaution double à chaque essai (2 s, puis 4 s…). Si TAXREF demande
    une attente plus longue (en-tête « Retry-After », en secondes ou sous forme de date),
    c'est elle qui est respectée. L'attente s'interrompt dès que l'annulation est
    demandée.

    Paramètres :
        tentative : le numéro de l'essai qui vient d'échouer, à partir de 1.
        erreur : l'erreur de cet essai, avec le délai éventuellement demandé par TAXREF
            (attente_demandee).

    Lève :
        ErreurTaxref : l'attente dépasse DELAI_MAX_NOUVEL_ESSAI secondes ; le traitement
            est alors interrompu.
        TraitementAnnule : l'annulation a été demandée pendant l'attente.
    """
    delai = DELAI_INITIAL_NOUVEL_ESSAI * 2 ** (tentative - 1)
    attente_demandee = getattr(erreur, "attente_demandee", None)

    if attente_demandee:
        texte = attente_demandee.strip()
        try:
            if re.fullmatch(r"[0-9]+", texte):
                delai_serveur = int(texte)
            else:
                date_reprise = parsedate_to_datetime(texte)
                if date_reprise.tzinfo is None:
                    date_reprise = date_reprise.replace(tzinfo=UTC)
                delai_serveur = (date_reprise - datetime.now(UTC)).total_seconds()
            delai = max(delai, delai_serveur)
        except (TypeError, ValueError, OverflowError):
            # Un en-tête illisible ne remplace pas notre délai de précaution.
            pass

    if delai > DELAI_MAX_NOUVEL_ESSAI:
        raise ErreurTaxref(
            code_http=erreur.code_http,
            texte_reponse=(
                f"TAXREF demande une attente supérieure à {DELAI_MAX_NOUVEL_ESSAI} secondes. "
                "Le traitement est interrompu ; réessayez plus tard."
            ),
            attente_demandee=attente_demandee,
        ) from erreur

    # Pause interrompue aussitôt si l'annulation est demandée (annulation.attendre).
    attendre(delai)


def charger_url_avec_nouveaux_essais(url: str) -> dict | list:
    """Appelle TAXREF ; seuls les incidents temporaires justifient un nouvel essai.

    Sont temporaires les codes HTTP de CODES_HTTP_TEMPORAIRES, le dépassement du délai
    d'attente, une connexion impossible (hors erreur SSL) et une réponse qui n'est pas du
    JSON. NOMBRE_TENTATIVES_TAXREF essais au plus.

    Paramètres :
        url : l'adresse complète de la requête.

    Renvoie :
        Le contenu JSON de la réponse.

    Lève :
        ErreurTaxref : erreur non temporaire, ou erreur temporaire au dernier essai.
        TraitementAnnule : l'annulation a été demandée.
        RuntimeError : NOMBRE_TENTATIVES_TAXREF n'est pas positif.
    """
    for tentative in range(1, NOMBRE_TENTATIVES_TAXREF + 1):
        try:
            return charger_url(url)
        except ErreurTaxref as erreur:
            cause = erreur.__cause__
            temporaire = erreur.code_http in CODES_HTTP_TEMPORAIRES or (
                isinstance(
                    cause,
                    (
                        requests.exceptions.Timeout,
                        requests.exceptions.ConnectionError,
                        requests.exceptions.JSONDecodeError,
                    ),
                )
                and not isinstance(cause, requests.exceptions.SSLError)
            )
            if not temporaire or tentative == NOMBRE_TENTATIVES_TAXREF:
                raise
            attendre_avant_nouvel_essai(tentative, erreur)
    raise RuntimeError("La limite des tentatives TAXREF doit être positive.")


def identifiants_du_taxon(taxon: dict) -> set[str]:
    """Renvoie les identifiants normalisés du taxon d'une ligne de statut.

    Un statut peut porter le CD_NOM d'un synonyme et le CD_REF demandé : les deux sont
    renvoyés, pour reconnaître la ligne quel que soit l'identifiant demandé.

    Paramètres :
        taxon : le champ taxon de la ligne, avec son CD_NOM (id) et son CD_REF
            (referenceId).

    Renvoie :
        Le CD_NOM et le CD_REF présents (un seul s'ils sont égaux).

    Lève :
        ValueError : un identifiant présent est invalide.
    """
    return {
        normaliser_identifiant_taxref(taxon[cle])
        for cle in ("id", "referenceId")
        if taxon.get(cle) is not None
    }


def code_type_statut(ligne: dict) -> str:
    """Renvoie le code du type de statut d'une ligne.

    Le code est la fin du lien vers le type de statut (champ _links, statusType, href).

    Paramètres :
        ligne : une ligne de statut reçue de TAXREF.

    Renvoie :
        Le code, par exemple « PN ».
    """
    chemin = urlsplit(ligne["_links"]["statusType"]["href"]).path
    return chemin.rstrip("/").rsplit("/", 1)[-1]


# Constats faits sur l'API TAXREF des statuts (décembre 2026), qui guident la collecte :
# 1. Une recherche sans résultat répond HTTP 404 (page HTML générique), et non une liste vide.
# 2. Dans une même réponse, TAXREF fusionne les lignes qui ont le même taxon, type,
#    territoire, source et code : il n'en renvoie qu'une, alors que « totalElements »
#    les compte toutes. Les lignes fusionnées ne diffèrent que par leur remarque
#    (par exemple la saison « Hivernant » ou « Visiteur » d'un oiseau).
#    Chaque combinaison taxon/type/territoire/source/code reste donc présente.
# 3. L'ordre des lignes, donc la ligne gardée lors d'une fusion, change avec la taille
#    de page (et parfois d'une heure à l'autre). Relire un taxon avec d'autres tailles
#    de page sépare les lignes fusionnées et permet de les récupérer toutes.
#    Le contrôle ne repose jamais sur cette stabilité : il compare au total annoncé.
CODE_HTTP_RECHERCHE_VIDE = 404
TAILLE_PAGE_MAX = 10000
TAILLES_RELECTURE = (2, 1, 3, 4, 5, 6, 7)
LIMITE_REQUETES_RELECTURE = 150  # par taxon et par type de statut


def charger_page_statuts(
    identifiants: list[str],
    code_type: str | None = None,
    numero_page: int = 1,
    taille_page: int = TAILLE_PAGE_MAX,
) -> tuple[int, int, list[dict]]:
    """Lit une page de lignes de statut pour un lot d'identifiants.

    Seuls les incidents temporaires justifient un nouvel essai. La réponse est contrôlée :
    forme du JSON, pagination cohérente avec le total annoncé, nombre de lignes, type de
    statut de chaque ligne et rattachement de chaque ligne à un identifiant demandé. Une
    recherche sans résultat (HTTP 404 sur la première page) donne zéro ligne.

    Paramètres :
        identifiants : les identifiants TAXREF du lot.
        code_type : le code du type de statut à lire ; None pour tous les types.
        numero_page : le numéro de la page, à partir de 1.
        taille_page : le nombre de lignes par page.

    Renvoie :
        Le nombre total de lignes annoncé, le nombre de pages annoncé et les lignes de
        la page.

    Lève :
        ErreurTaxref : erreur non temporaire, ou erreur temporaire au dernier essai.
        ErreurComptageStatuts : la pagination ou le nombre de lignes est incohérent.
        ValueError : la réponse est mal formée ou contient une ligne inattendue.
        TraitementAnnule : l'annulation a été demandée.
        RuntimeError : NOMBRE_TENTATIVES_TAXREF n'est pas positif.
    """
    cible = (
        f"taxon {identifiants[0]}"
        if len(identifiants) == 1
        else f"lot de {len(identifiants)} taxons"
    )
    contexte = f"TAXREF, {cible}, page {numero_page}"
    parametres = {"taxrefId": identifiants, "page": numero_page, "size": taille_page}
    if code_type is not None:
        contexte += f", type {code_type}"
        parametres["statusTypeId"] = code_type
    url = "https://taxref.mnhn.fr/api/status/search/lines?" + urlencode(parametres, doseq=True)

    for tentative in range(1, NOMBRE_TENTATIVES_TAXREF + 1):
        try:
            contenu = charger_url(url)
            break
        except ErreurTaxref as erreur:
            if erreur.code_http == CODE_HTTP_RECHERCHE_VIDE and numero_page == 1:
                # Recherche sans résultat : zéro ligne annoncée. Ce zéro est ensuite
                # confronté aux lignes reçues par les autres requêtes du lot.
                return 0, 0, []
            cause = erreur.__cause__
            temporaire = erreur.code_http in CODES_HTTP_TEMPORAIRES or (
                isinstance(
                    cause,
                    (
                        requests.exceptions.Timeout,
                        requests.exceptions.ConnectionError,
                        requests.exceptions.JSONDecodeError,
                    ),
                )
                and not isinstance(cause, requests.exceptions.SSLError)
            )
            if not temporaire or tentative == NOMBRE_TENTATIVES_TAXREF:
                raise
            attendre_avant_nouvel_essai(tentative, erreur)
    else:
        raise RuntimeError("La limite des tentatives TAXREF doit être positive.")

    if not isinstance(contenu, dict):
        raise ValueError(f"{contexte} : la réponse n'est pas un objet JSON.")
    page = contenu.get("page")
    if not isinstance(page, dict) or any(
        type(page.get(cle)) is not int or page[cle] < 0
        for cle in ("number", "size", "totalPages", "totalElements")
    ):
        raise ValueError(f"{contexte} : pagination absente ou invalide.")
    if page["number"] != numero_page or page["size"] != taille_page:
        raise ValueError(f"{contexte} : numéro ou taille de page inattendu.")

    total = page["totalElements"]
    pages_attendues = (total + taille_page - 1) // taille_page
    # TAXREF peut représenter un résultat vide par zéro ou une page.
    pages_valides = {pages_attendues} if total else {0, 1}
    if page["totalPages"] not in pages_valides or numero_page > max(1, pages_attendues):
        raise ErreurComptageStatuts(f"{contexte} : pagination incohérente.")

    bloc = contenu.get("_embedded", {})
    lignes = bloc.get("status", [] if total == 0 else None) if isinstance(bloc, dict) else None
    if not isinstance(lignes, list) or any(not isinstance(ligne, dict) for ligne in lignes):
        raise ValueError(f"{contexte} : liste de statuts absente ou invalide.")
    lignes_restantes = total - (numero_page - 1) * taille_page
    if len(lignes) > min(taille_page, lignes_restantes):
        raise ErreurComptageStatuts(f"{contexte} : trop de lignes reçues.")

    identifiants_attendus = set(identifiants)
    for ligne in lignes:
        taxon = ligne.get("taxon")
        liens = ligne.get("_links")
        lien_type = liens.get("statusType") if isinstance(liens, dict) else None
        href = lien_type.get("href") if isinstance(lien_type, dict) else None
        if not isinstance(taxon, dict) or not isinstance(href, str):
            raise ValueError(f"{contexte} : taxon ou lien de type absent.")
        chemin_type = urlsplit(href).path.rstrip("/")
        if not re.fullmatch(r"/api/status/types/[^/]+", chemin_type) or (
            code_type is not None and chemin_type != f"/api/status/types/{code_type}"
        ):
            raise ValueError(f"{contexte} : type de statut inattendu.")
        if identifiants_attendus.isdisjoint(identifiants_du_taxon(taxon)):
            raise ValueError(
                f"{contexte} : le taxon d'une ligne ne correspond pas au lot demandé."
            )

    return total, page["totalPages"], lignes


def lignes_distinctes(lignes: list[dict]) -> dict[str, dict]:
    """Renvoie les lignes sans doublon, chacune indexée par son contenu complet.

    La clé inclut tous les champs, notamment la source, le territoire et la saison.

    Paramètres :
        lignes : les lignes de statut reçues.

    Renvoie :
        Les lignes, avec pour clé leur texte JSON (champs triés).
    """
    return {json.dumps(ligne, sort_keys=True): ligne for ligne in lignes}


def charger_pages_statuts(
    identifiants: list[str],
    code_type: str | None = None,
    taille_page: int = TAILLE_PAGE_MAX,
) -> tuple[int, dict[str, dict]]:
    """Lit les pages annoncées pour le même lot, le même filtre et la même taille.

    La première page donne le total et le nombre de pages ; chaque page suivante doit
    annoncer les mêmes.

    Paramètres :
        identifiants : les identifiants TAXREF du lot.
        code_type : le code du type de statut à lire ; None pour tous les types.
        taille_page : le nombre de lignes par page.

    Renvoie :
        Le nombre total de lignes annoncé et les lignes distinctes reçues
        (lignes_distinctes).

    Lève :
        ErreurComptageStatuts : la pagination a changé en cours de lecture, ou voir
            charger_page_statuts.
        ErreurTaxref, ValueError, TraitementAnnule : voir charger_page_statuts.
    """
    total, nombre_pages, lignes = charger_page_statuts(identifiants, code_type, 1, taille_page)
    distinctes = lignes_distinctes(lignes)
    for numero in range(2, nombre_pages + 1):
        try:
            total_page, pages, lignes = charger_page_statuts(
                identifiants, code_type, numero, taille_page
            )
        except ErreurTaxref as erreur:
            if erreur.code_http != CODE_HTTP_RECHERCHE_VIDE:
                raise
            # Une page annoncée qui n'existe plus : le résultat a changé en cours de lecture.
            total_page, pages = 0, 0
        if (total_page, pages) != (total, nombre_pages):
            raise ErreurComptageStatuts(
                f"Lot de {len(identifiants)} identifiants ({code_type or 'tous statuts'}), "
                f"page {numero} : la pagination a changé."
            )
        distinctes.update(lignes_distinctes(lignes))
    return total, distinctes


class LignesReunies:
    """Lignes distinctes reçues pour un lot, toutes requêtes confondues.

    Elles sont indexées par identifiant d'entrée et par type de statut pour
    compter rapidement ce qui a été reçu dans le périmètre d'une requête.

    Attributs :
        attendus : les identifiants du lot.
        lignes : les lignes distinctes reçues, avec pour clé leur texte JSON
            (lignes_distinctes).
        _index : pour chaque identifiant du lot et chaque code de type, les clés des
            lignes reçues.
    """

    def __init__(self, identifiants: list[str]) -> None:
        """Prépare une réunion vide pour les identifiants du lot.

        Paramètres :
            identifiants : les identifiants TAXREF du lot.
        """
        self.attendus = set(identifiants)
        self.lignes: dict[str, dict] = {}
        self._index: dict[tuple[str, str], set[str]] = {}

    def lire(
        self,
        identifiants: list[str],
        code_type: str | None = None,
        taille_page: int = TAILLE_PAGE_MAX,
    ) -> int:
        """Interroge TAXREF, garde les lignes nouvelles et renvoie le total annoncé.

        Paramètres :
            identifiants : les identifiants à interroger (tout ou partie du lot).
            code_type : le code du type de statut à lire ; None pour tous les types.
            taille_page : le nombre de lignes par page.

        Renvoie :
            Le nombre total de lignes annoncé par TAXREF pour cette requête.

        Lève :
            ErreurComptageStatuts, ErreurTaxref, ValueError, TraitementAnnule : voir
                charger_pages_statuts.
        """
        total, lignes = charger_pages_statuts(identifiants, code_type, taille_page)
        for cle, ligne in lignes.items():
            if cle in self.lignes:
                continue
            self.lignes[cle] = ligne
            type_ligne = code_type_statut(ligne)
            for identifiant in self.attendus & identifiants_du_taxon(ligne["taxon"]):
                self._index.setdefault((identifiant, type_ligne), set()).add(cle)
        return total

    def compter(self, identifiants: list[str], code_type: str) -> int:
        """Renvoie le nombre de lignes distinctes reçues pour ces identifiants et ce type.

        Paramètres :
            identifiants : les identifiants concernés.
            code_type : le code du type de statut.
        """
        cles = set()
        for identifiant in identifiants:
            cles |= self._index.get((identifiant, code_type), set())
        return len(cles)

    def nom_taxon(self, identifiant: str) -> str | None:
        """Renvoie le nom de référence du taxon, le même que dans la feuille des statuts.

        Le nom est lu sur une ligne reçue pour cet identifiant, sans balises HTML. Le nom
        scientifique d'une ligne peut être celui d'un synonyme : il ne sert qu'à défaut
        du nom de référence.

        Paramètres :
            identifiant : un identifiant du lot.

        Renvoie :
            Le nom ; None si aucune ligne n'a été reçue pour cet identifiant, ou si elle
            n'a pas de nom.
        """
        for (identifiant_cle, _), cles in self._index.items():
            if identifiant_cle == identifiant and cles:
                taxon = self.lignes[next(iter(cles))]["taxon"]
                nom = taxon.get("referenceNameHtml") or taxon.get("scientificName")
                return re.sub(r"<[^>]+>", "", nom) if nom else None
        return None


# Conséquence de chaque problème, expliquée dans la feuille « Contrôle TAXREF ».
CONSEQUENCE_FUSION = (
    "Tous les codes de statut de ce type sont dans le fichier ; seule la remarque "
    "d'une ligne (par exemple une saison « Hivernant ») peut manquer. "
    "À comparer avec la fiche du taxon sur l'INPN."
)
CONSEQUENCE_INCOMPLET = (
    "Les statuts de ce type peuvent être incomplets pour ce taxon. Relancer le "
    "traitement plus tard ; si le problème persiste, vérifier sur la fiche du taxon "
    "sur l'INPN."
)
CONSEQUENCE_CONTRADICTION = (
    "Toutes les lignes reçues sont dans le fichier, mais TAXREF se contredit sur leur "
    "nombre : rien ne garantit qu'il n'en manque pas. À vérifier sur la fiche du taxon "
    "sur l'INPN."
)


def ecart_taxref(
    identifiants: list[str],
    code_type: str,
    annoncees: int | None,
    recuperees: int,
    motif: str,
    consequence: str,
) -> dict:
    """Décrit une vérification restée sans solution.

    Le problème (motif) et sa conséquence sont expliqués dans la feuille « Contrôle
    TAXREF » (construire_controle).

    Paramètres :
        identifiants : les identifiants concernés.
        code_type : le code du type de statut vérifié.
        annoncees : le nombre de lignes annoncé par TAXREF ; None s'il est inconnu.
        recuperees : le nombre de lignes distinctes reçues.
        motif : le problème, en clair.
        consequence : sa conséquence et la vérification conseillée (CONSEQUENCE_…).

    Renvoie :
        L'écart : un dictionnaire de ces informations, avec pour clés les noms des
        paramètres. charger_lot_statuts y ajoute ensuite le numéro du lot et les noms
        des taxons.
    """
    return {
        "identifiants": list(identifiants),
        "code_type": code_type,
        "annoncees": annoncees,
        "recuperees": recuperees,
        "motif": motif,
        "consequence": consequence,
    }


def relire_taxon(
    identifiant: str, code_type: str, total: int, reunies: LignesReunies
) -> list[dict]:
    """Relit un taxon avec d'autres tailles de page pour retrouver les lignes fusionnées.

    Les tailles de TAILLES_RELECTURE sont essayées dans l'ordre jusqu'à ce que toutes les
    lignes annoncées soient reçues ; une taille qui ferait dépasser
    LIMITE_REQUETES_RELECTURE requêtes est sautée.

    Paramètres :
        identifiant : l'identifiant du taxon.
        code_type : le code du type de statut.
        total : le nombre de lignes annoncé pour ce taxon et ce type.
        reunies : les lignes déjà reçues pour le lot, complétées par la relecture.

    Renvoie :
        Aucun écart si toutes les lignes sont reçues ; sinon un écart (ecart_taxref) qui
        décrit le problème : relecture incohérente, total changé, lignes en trop, aucune
        ligne reçue ou lignes fusionnées.

    Lève :
        ErreurTaxref, ValueError, TraitementAnnule : voir charger_page_statuts.
    """
    requetes = 0
    for taille in TAILLES_RELECTURE:
        if reunies.compter([identifiant], code_type) >= total:
            break
        pages = math.ceil(total / taille)
        if requetes + pages > LIMITE_REQUETES_RELECTURE:
            continue
        requetes += pages
        try:
            total_relu = reunies.lire([identifiant], code_type, taille)
        except ErreurComptageStatuts as erreur:
            return [
                ecart_taxref(
                    [identifiant],
                    code_type,
                    total,
                    reunies.compter([identifiant], code_type),
                    f"Relecture impossible : TAXREF a répondu de façon incohérente ({erreur}).",
                    CONSEQUENCE_INCOMPLET,
                )
            ]
        if total_relu != total:
            return [
                ecart_taxref(
                    [identifiant],
                    code_type,
                    total,
                    reunies.compter([identifiant], code_type),
                    f"TAXREF a annoncé {quantite(total, 'ligne')}, puis "
                    f"{total_relu} à la relecture : ses données ont pu changer pendant "
                    "le traitement.",
                    CONSEQUENCE_INCOMPLET,
                )
            ]

    recuperees = reunies.compter([identifiant], code_type)
    if recuperees == total:
        return []
    if recuperees > total:
        return [
            ecart_taxref(
                [identifiant],
                code_type,
                total,
                recuperees,
                "TAXREF renvoie "
                f"{quantite(recuperees, 'ligne distincte', 'lignes distinctes')} alors "
                f"qu'il en annonce {total}.",
                CONSEQUENCE_CONTRADICTION,
            )
        ]
    if recuperees == 0:
        # Sans aucune ligne reçue, ce n'est pas une fusion : rien n'est garanti.
        return [
            ecart_taxref(
                [identifiant],
                code_type,
                total,
                recuperees,
                f"TAXREF annonce {quantite(total, 'ligne')} mais n'en renvoie aucune, "
                "même après relecture.",
                CONSEQUENCE_INCOMPLET,
            )
        ]
    return [
        ecart_taxref(
            [identifiant],
            code_type,
            total,
            recuperees,
            f"TAXREF annonce {quantite(total, 'ligne')} mais n'en renvoie que "
            f"{recuperees}, même après relecture : il fusionne des lignes "
            "presque identiques (même statut, territoire et source).",
            CONSEQUENCE_FUSION,
        )
    ]


def verifier_perimetre(
    identifiants: list[str], code_type: str, total: int, reunies: LignesReunies
) -> list[dict]:
    """Compare le total annoncé aux lignes reçues et cherche l'origine d'un écart.

    En cas de manque, le périmètre est partagé en deux groupes relus séparément, puis
    chaque groupe de la même façon, jusqu'aux taxons concernés, relus seuls
    (relire_taxon). Les deux groupes sont, si possible, les taxons avec et sans ligne de
    ce type ; sinon les deux moitiés du périmètre.

    Paramètres :
        identifiants : les identifiants du périmètre.
        code_type : le code du type de statut.
        total : le nombre de lignes annoncé pour ce périmètre et ce type.
        reunies : les lignes déjà reçues pour le lot, complétées par les relectures.

    Renvoie :
        Les écarts restés sans solution (ecart_taxref) ; aucun si tout est reçu.

    Lève :
        ErreurTaxref, ValueError, TraitementAnnule : voir charger_page_statuts.
    """
    recuperees = reunies.compter(identifiants, code_type)
    if recuperees == total:
        return []
    if recuperees > total:
        return [
            ecart_taxref(
                identifiants,
                code_type,
                total,
                recuperees,
                "TAXREF renvoie "
                f"{quantite(recuperees, 'ligne distincte', 'lignes distinctes')} alors "
                f"qu'il en annonce {total}.",
                CONSEQUENCE_CONTRADICTION,
            )
        ]
    if len(identifiants) == 1:
        return relire_taxon(identifiants[0], code_type, total, reunies)

    # Une ligne fusionnée a toujours une jumelle reçue : les taxons sans aucune ligne
    # de ce type sont mis à part et confirmés ensemble en une seule requête.
    avec_lignes = [i for i in identifiants if reunies.compter([i], code_type)]
    sans_ligne = [i for i in identifiants if not reunies.compter([i], code_type)]
    if avec_lignes and sans_ligne:
        groupes = [avec_lignes, sans_ligne]
    else:
        milieu = len(identifiants) // 2
        groupes = [identifiants[:milieu], identifiants[milieu:]]

    ecarts = []
    for groupe in groupes:
        try:
            total_groupe = reunies.lire(groupe, code_type)
        except ErreurComptageStatuts as erreur:
            ecarts.append(
                ecart_taxref(
                    groupe,
                    code_type,
                    None,
                    reunies.compter(groupe, code_type),
                    f"Relecture impossible : TAXREF a répondu de façon incohérente ({erreur}).",
                    CONSEQUENCE_INCOMPLET,
                )
            )
            continue
        ecarts.extend(verifier_perimetre(groupe, code_type, total_groupe, reunies))
    return ecarts


def charger_lot_statuts(
    identifiants: list[str],
    types_demandes: list[str],
    numero_lot: int,
    progression: Callable[[float], None] | None = None,
) -> tuple[list[dict], list[dict]]:
    """Réunit les lignes d'un lot et vérifie, type par type, qu'aucune ne manque.

    Une première lecture, tous types confondus, suffit si elle renvoie toutes les lignes
    annoncées. Sinon chaque type demandé est lu et vérifié (verifier_perimetre). Un écart
    ne concerne que les types demandés.

    Paramètres :
        identifiants : les identifiants TAXREF du lot.
        types_demandes : les codes des types de statuts demandés.
        numero_lot : le numéro du lot, noté dans chaque écart.
        progression : reçoit la part du lot déjà vérifiée, de 0 à 1, après chaque type ;
            None pour ne rien suivre.

    Renvoie :
        Les lignes distinctes reçues (tous types) et les écarts restés sans solution,
        chacun complété par le numéro du lot et les noms des taxons concernés.

    Lève :
        ErreurTaxref, ValueError, TraitementAnnule : voir charger_page_statuts.
    """
    reunies = LignesReunies(identifiants)
    ecarts = []

    try:
        total_general = reunies.lire(identifiants)
    except ErreurComptageStatuts:
        # La recherche par type suffit : la recherche générale n'est qu'un raccourci.
        total_general = None
    general_complet = total_general == len(reunies.lignes)

    for rang, code_type in enumerate(types_demandes, start=1):
        if general_complet:
            # Toutes les lignes annoncées sont reçues, donc toutes celles de ce type.
            ecarts_type = []
        else:
            try:
                annoncees = reunies.lire(identifiants, code_type)
                erreur_controle = None
            except ErreurComptageStatuts as erreur:
                annoncees, erreur_controle = None, erreur
            premier_passage = reunies.compter(identifiants, code_type)
            if erreur_controle is None:
                ecarts_type = verifier_perimetre(identifiants, code_type, annoncees, reunies)
            else:
                ecarts_type = [
                    ecart_taxref(
                        identifiants,
                        code_type,
                        None,
                        premier_passage,
                        "Contrôle impossible : TAXREF a répondu de "
                        f"façon incohérente ({erreur_controle}).",
                        CONSEQUENCE_INCOMPLET,
                    )
                ]
        for ecart in ecarts_type:
            ecart["lot"] = numero_lot
        ecarts.extend(ecarts_type)
        if progression is not None:
            progression(rang / len(types_demandes))

    # Noms relevés une fois le lot entièrement lu : chaque taxon concerné a alors le sien.
    for ecart in ecarts:
        ecart["noms"] = {
            identifiant: reunies.nom_taxon(identifiant) for identifiant in ecart["identifiants"]
        }

    return list(reunies.lignes.values()), ecarts


TAILLE_LOT_NOMS = 100
LONGUEUR_MAX_URL_NOMS = 2048


def charger_lot_fiches_taxons(
    url: str, identifiants: list[str], absents_permis: bool = False
) -> dict[str, dict]:
    """Récupère les fiches TAXREF d'un lot complet.

    Trois essais au plus en cas d'erreur temporaire (NOMBRE_TENTATIVES_TAXREF). La
    réponse doit tenir sur une seule page et contenir exactement une fiche par
    identifiant demandé, sauf si absents_permis est vrai.

    Paramètres :
        url : l'adresse de recherche du lot (construite par charger_fiches_taxons).
        identifiants : les identifiants du lot, normalisés.
        absents_permis : vrai si des identifiants peuvent ne pas exister dans TAXREF, qui
            les omet de sa réponse sans le signaler ; ils n'ont alors pas de fiche.

    Renvoie :
        Les fiches, avec pour clé l'identifiant (id) de chacune, qui est l'un des
        identifiants demandés.

    Lève :
        ErreurTaxref : erreur non temporaire, ou erreur temporaire au dernier essai.
        ValueError : réponse mal formée ou incomplète, ou fiche inattendue ou répétée.
        TraitementAnnule : l'annulation a été demandée.
        RuntimeError : NOMBRE_TENTATIVES_TAXREF n'est pas positif.
    """
    for tentative in range(1, NOMBRE_TENTATIVES_TAXREF + 1):
        try:
            reponse = charger_url(url)
            break
        except ErreurTaxref as erreur:
            cause = erreur.__cause__
            temporaire = erreur.code_http in CODES_HTTP_TEMPORAIRES or (
                isinstance(
                    cause,
                    (
                        requests.exceptions.Timeout,
                        requests.exceptions.ConnectionError,
                        requests.exceptions.JSONDecodeError,
                    ),
                )
                and not isinstance(cause, requests.exceptions.SSLError)
            )
            if not temporaire or tentative == NOMBRE_TENTATIVES_TAXREF:
                raise
            attendre_avant_nouvel_essai(tentative, erreur)
    else:
        raise RuntimeError("La limite des tentatives TAXREF doit être positive.")

    if not isinstance(reponse, dict):
        raise ValueError("La réponse des noms TAXREF n'est pas un objet JSON.")

    page = reponse.get("page")
    if not isinstance(page, dict) or any(
        type(page.get(cle)) is not int or page[cle] < 0
        for cle in ("number", "totalPages", "totalElements")
    ):
        raise ValueError("La pagination des noms TAXREF est absente ou invalide.")

    bloc = reponse.get("_embedded")
    taxons = bloc.get("taxa") if isinstance(bloc, dict) else None
    if not isinstance(taxons, list):
        raise ValueError("La liste des taxons TAXREF est absente ou invalide.")

    # Un lot de 100 identifiants au plus doit tenir sur la page demandée. Sans aucune
    # fiche, TAXREF annonce zéro page.
    nombre_attendu = len(identifiants)
    if absents_permis:
        nombre_attendu = min(page["totalElements"], nombre_attendu)
    if (
        page["number"] != 1
        or page["totalPages"] != (1 if nombre_attendu else 0)
        or page["totalElements"] != nombre_attendu
        or len(taxons) != nombre_attendu
    ):
        raise ValueError(
            "Réponse TAXREF incomplète ou incohérente pour les noms "
            "vernaculaires. Le traitement est interrompu."
        )

    attendus = set(identifiants)
    fiches = {}
    for taxon in taxons:
        if not isinstance(taxon, dict):
            raise ValueError("Une fiche TAXREF n'est pas un objet JSON.")
        identifiant = normaliser_identifiant_taxref(taxon.get("id"))
        if identifiant not in attendus or identifiant in fiches:
            raise ValueError(f"Identifiant TAXREF inattendu ou répété : {identifiant}.")
        fiches[identifiant] = taxon

    return fiches


def nom_vernaculaire(identifiant: str, fiche: dict) -> str | None:
    """Renvoie le nom vernaculaire d'une fiche TAXREF.

    Paramètres :
        identifiant : l'identifiant de la fiche, cité dans le message d'erreur.
        fiche : la fiche TAXREF du taxon.

    Renvoie :
        Le champ frenchVernacularName tel quel ; None s'il est absent ou vide.

    Lève :
        ValueError : le champ n'est pas un texte.
    """
    nom = fiche.get("frenchVernacularName")
    if nom is not None and not isinstance(nom, str):
        raise ValueError(f"Nom vernaculaire TAXREF invalide pour le CD_REF {identifiant}.")
    return nom if nom and nom.strip() else None


def identite_taxon(identifiant: str, fiche: dict) -> dict[str, str | None]:
    """Renvoie le CD_REF à jour, le nom de référence et le nom vernaculaire d'une fiche.

    Pour un synonyme, la fiche donne le CD_REF et le nom du taxon de référence. Le nom
    est celui de référence, à défaut le nom complet de la fiche, sans balises HTML.

    Paramètres :
        identifiant : l'identifiant de la fiche, cité dans les messages d'erreur.
        fiche : la fiche TAXREF du taxon.

    Renvoie :
        Un dictionnaire : cd_ref, nom (None s'il est absent) et nom_vernaculaire (voir
        nom_vernaculaire).

    Lève :
        ValueError : le CD_REF est absent ou invalide, ou le nom vernaculaire n'est pas
            un texte.
    """
    try:
        cd_ref = normaliser_identifiant_taxref(fiche.get("referenceId"))
    except ValueError as erreur:
        raise ValueError(
            f"CD_REF absent ou invalide dans la fiche TAXREF de {identifiant}."
        ) from erreur
    nom = fiche.get("referenceNameHtml") or fiche.get("fullNameHtml")
    return {
        "cd_ref": cd_ref,
        "nom": re.sub(r"<[^>]+>", "", nom) if isinstance(nom, str) and nom.strip() else None,
        "nom_vernaculaire": nom_vernaculaire(identifiant, fiche),
    }


def charger_fiches_taxons(
    identifiants_taxref: pd.Series, absents_permis: bool = False
) -> dict[str, dict]:
    """Récupère les fiches par lots successifs, sans modifier les identifiants sources.

    Les identifiants vides sont ignorés et les doublons retirés. Un lot compte au plus
    TAILLE_LOT_NOMS identifiants et son adresse au plus LONGUEUR_MAX_URL_NOMS caractères.

    Paramètres :
        identifiants_taxref : les identifiants à lire (CD_NOM ou CD_REF).
        absents_permis : vrai pour accepter qu'un identifiant n'existe pas dans TAXREF ;
            par défaut, c'est une erreur.

    Renvoie :
        Les fiches, avec pour clé l'identifiant normalisé ; un identifiant absent de
        TAXREF n'y figure pas.

    Lève :
        ValueError : identifiant invalide, adresse trop longue pour un seul identifiant,
            ou réponse TAXREF incorrecte (charger_lot_fiches_taxons).
        ErreurTaxref, TraitementAnnule : voir charger_lot_fiches_taxons.
    """
    identifiants = (
        identifiants_taxref.dropna().map(normaliser_identifiant_taxref).drop_duplicates().tolist()
    )

    def construire_url(lot: list[str]) -> str:
        """Renvoie l'adresse de recherche des fiches d'un lot d'identifiants.

        Paramètres :
            lot : les identifiants du lot.
        """
        parametres = {"taxrefIds": lot, "page": 1, "size": TAILLE_LOT_NOMS}
        return "https://taxref.mnhn.fr/api/taxa?" + urlencode(parametres, doseq=True)

    lots = []
    lot = []
    for identifiant in identifiants:
        if len(construire_url([identifiant])) > LONGUEUR_MAX_URL_NOMS:
            raise ValueError("Un identifiant TAXREF produit une adresse trop longue.")
        candidat = lot + [identifiant]
        if lot and (
            len(candidat) > TAILLE_LOT_NOMS
            or len(construire_url(candidat)) > LONGUEUR_MAX_URL_NOMS
        ):
            lots.append(lot)
            lot = []
        lot.append(identifiant)
    if lot:
        lots.append(lot)

    fiches = {}
    for lot in lots:
        fiches.update(charger_lot_fiches_taxons(construire_url(lot), lot, absents_permis))
    return fiches


def charger_noms_vernaculaires(cd_refs: pd.Series) -> dict[str, str | None]:
    """Renvoie les noms vernaculaires des CD_REF, lus sur leurs fiches TAXREF par lots.

    charger_statuts s'en sert aussi pour vérifier que des identifiants existent.

    Paramètres :
        cd_refs : les CD_REF à lire.

    Renvoie :
        Pour chaque identifiant normalisé, son nom vernaculaire ; None s'il n'en a pas.

    Lève :
        ValueError, ErreurTaxref, TraitementAnnule : voir charger_fiches_taxons.
    """
    return {
        identifiant: nom_vernaculaire(identifiant, fiche)
        for identifiant, fiche in charger_fiches_taxons(cd_refs).items()
    }


def charger_fiches_sources(identifiants_sources: Iterable[object]) -> dict[str, dict | None]:
    """Lit la fiche de chaque source (document) citée par des lignes de statut.

    La fiche (https://taxref.mnhn.fr/api/sources/{identifiant}) donne notamment l'année
    de publication du document (champ year, un texte : « 2014 ») et sa citation courte
    (shortCitation). Chaque source n'est demandée qu'une fois ; les incidents temporaires
    donnent lieu à de nouveaux essais. Une fiche illisible ne bloque pas le traitement :
    elle vaut None, et le terminal le signale.

    Paramètres :
        identifiants_sources : les identifiants des sources (champ sourceId des lignes de
            statut) ; les valeurs vides sont ignorées.

    Renvoie :
        Pour chaque identifiant normalisé, sa fiche ; None si TAXREF ne l'a pas fournie
        (erreur, même après de nouveaux essais) ou si la réponse décrit une autre source.

    Lève :
        ValueError : un identifiant n'est pas un entier positif.
        TraitementAnnule : l'annulation a été demandée.
        RuntimeError : NOMBRE_TENTATIVES_TAXREF n'est pas positif.
    """
    identifiants = dict.fromkeys(
        normaliser_identifiant_taxref(valeur)
        for valeur in identifiants_sources
        if not pd.isna(valeur) and str(valeur).strip()
    )

    fiches: dict[str, dict | None] = {}
    for identifiant in identifiants:
        try:
            fiche = charger_url_avec_nouveaux_essais(
                f"https://taxref.mnhn.fr/api/sources/{identifiant}"
            )
        except ErreurTaxref as erreur:
            journal.info(f"  Fiche de la source {identifiant} illisible : {erreur}")
            fiches[identifiant] = None
            continue

        # La réponse doit décrire la source demandée : une autre fiche donnerait une
        # autre année.
        try:
            conforme = (
                isinstance(fiche, dict)
                and normaliser_identifiant_taxref(fiche.get("id")) == identifiant
            )
        except ValueError:
            conforme = False
        if not conforme:
            journal.info(
                f"  Fiche de la source {identifiant} : TAXREF a envoyé une réponse qui ne "
                "décrit pas cette source."
            )
        fiches[identifiant] = fiche if conforme else None
    return fiches


def ordre_identifiant(identifiant: str) -> tuple[int, str]:
    """Renvoie la clé de tri d'un identifiant normalisé, pour l'ordre numérique.

    Les identifiants normalisés n'ont pas de zéro initial : le plus court est le plus
    petit, et à longueur égale l'ordre alphabétique est l'ordre numérique.

    Paramètres :
        identifiant : l'identifiant normalisé (chiffres sans zéro initial).

    Renvoie :
        Sa longueur, puis l'identifiant lui-même.
    """
    return len(identifiant), identifiant


def construire_controle(
    ecarts: list[dict], types_statuts: list[TypeStatut]
) -> pd.DataFrame | None:
    """Construit la feuille « Contrôle TAXREF ».

    Une ligne par CD_REF et par type de statut dont la vérification n'a pas abouti, avec
    le problème et sa conséquence. Un écart qui concerne plusieurs identifiants donne une
    ligne pour chacun. Les lignes sont triées par CD_REF puis par type de statut.

    Paramètres :
        ecarts : les vérifications restées sans solution (ecart_taxref).
        types_statuts : les types de statuts demandés, pour écrire leur nom.

    Renvoie :
        Le tableau de la feuille ; None quand tout a été vérifié : le fichier n'a alors
        pas de feuille de contrôle.
    """
    if not ecarts:
        return None
    noms_types = {statut.code_type: statut.nom for statut in types_statuts}
    lignes = []
    for ecart in ecarts:
        identifiants_concernes = ecart["identifiants"]
        probleme = ecart["motif"]
        if len(identifiants_concernes) > 1:
            # TAXREF n'a pas permis d'isoler le taxon concerné : chacun est signalé.
            probleme = (
                f"Vérification groupée de {len(identifiants_concernes)} identifiants "
                f"(dont celui-ci), sans pouvoir isoler le taxon concerné. {probleme}"
            )
        for identifiant in identifiants_concernes:
            lignes.append(
                {
                    "CD_REF": identifiant,
                    "Nom scientifique": ecart.get("noms", {}).get(identifiant),
                    "Type de statut": noms_types.get(ecart["code_type"], ecart["code_type"]),
                    "Problème": probleme,
                    "Conséquence et vérification": ecart["consequence"],
                }
            )
    lignes.sort(key=lambda ligne: (ordre_identifiant(ligne["CD_REF"]), ligne["Type de statut"]))
    return pd.DataFrame(lignes)


NOMBRE_MAX_CD_REF_AVERTISSEMENT = 10


def resumer_ecarts(ecarts: list[dict], types_statuts: list[TypeStatut]) -> str | None:
    """Écrit le message affiché à l'utilisateur quand des vérifications ont échoué.

    Le message cite les CD_REF concernés (dix au plus, NOMBRE_MAX_CD_REF_AVERTISSEMENT),
    avec leur nom et les types de statuts concernés ; le problème de chacun est expliqué
    dans la feuille « Contrôle TAXREF ».

    Paramètres :
        ecarts : les vérifications restées sans solution (ecart_taxref).
        types_statuts : les types de statuts demandés, pour écrire leur nom.

    Renvoie :
        Le message ; None s'il n'y a aucun écart.
    """
    if not ecarts:
        return None
    noms_types = {statut.code_type: statut.nom for statut in types_statuts}
    noms, types = {}, {}
    for ecart in ecarts:
        for identifiant in ecart["identifiants"]:
            noms[identifiant] = noms.get(identifiant) or ecart.get("noms", {}).get(identifiant)
            types.setdefault(identifiant, []).append(
                noms_types.get(ecart["code_type"], ecart["code_type"])
            )
    concernes = sorted(types, key=ordre_identifiant)
    details = [
        f"- {identifiant} ({noms[identifiant] or 'nom inconnu'}) : "
        + ", ".join(types[identifiant])
        for identifiant in concernes[:NOMBRE_MAX_CD_REF_AVERTISSEMENT]
    ]
    if len(concernes) > NOMBRE_MAX_CD_REF_AVERTISSEMENT:
        details.append(
            f"- et {quantite(len(concernes) - NOMBRE_MAX_CD_REF_AVERTISSEMENT, 'autre')}"
            " : voir la feuille."
        )
    # La fenêtre de fin dit déjà que le fichier est enregistré, avec des réserves.
    return (
        f"Pour {len(concernes)} CD_REF, "
        "TAXREF n'a pas permis de vérifier que toutes les lignes de statut ont été "
        "reçues. La feuille « Contrôle TAXREF » explique le problème de chacun.\n\n"
        + "\n".join(details)
    )


def charger_statuts(
    tableau: pd.DataFrame, colonne: str, types_statuts: list[TypeStatut], avancement: Avancement
) -> tuple[pd.DataFrame, pd.DataFrame | None, str | None]:
    """Télécharge et vérifie les statuts des identifiants de la colonne choisie.

    Les identifiants sont répartis en lots (decouper_en_urls) ; chaque lot est lu et
    vérifié (charger_lot_statuts). Les identifiants sans aucune ligne de statut sont
    confirmés dans TAXREF (charger_noms_vernaculaires) avant tout export.

    Paramètres :
        tableau : les données d'entrée.
        colonne : le nom de la colonne des identifiants TAXREF.
        types_statuts : les types de statuts demandés.
        avancement : reçoit l'avancement, en pourcentage.

    Renvoie :
        Les lignes des types demandés (filtrer_types_statuts) ; puis, si des
        vérifications restent sans solution, le tableau de contrôle à exporter et le
        message à afficher (sinon None pour chacun).

    Lève :
        ValueError : aucun type demandé, colonne vide, identifiant invalide,
            identifiants sans statut non confirmés, aucun statut reçu ou aucun du
            type retenu, ou réponse TAXREF mal formée.
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée.
    """
    avant_identifiants = "https://taxref.mnhn.fr/api/status/search/lines?"
    apres_identifiants = "&page="
    types_demandes = list(dict.fromkeys(statut.code_type for statut in types_statuts))
    if not types_demandes:
        raise ValueError("Aucun type de statut n'a été sélectionné.")
    # Le lot doit tenir dans l'URL même avec le plus long des filtres demandés.
    filtre_max = max((urlencode({"statusTypeId": code}) for code in types_demandes), key=len)
    fin_adresse = f"&size=10000&{filtre_max}"

    identifiants = tableau[colonne].dropna()

    if identifiants.empty:
        raise ValueError("La colonne sélectionnée ne contient aucun identifiant TAXREF.")

    identifiants = identifiants.map(normaliser_identifiant_taxref)

    urls_des_lots = decouper_en_urls(
        identifiants,
        avant_identifiants=avant_identifiants,
        apres_identifiants=apres_identifiants,
        fin_adresse=fin_adresse,
    )

    lots_a_traiter = [parse_qs(urlsplit(url).query)["taxrefId"] for url in urls_des_lots]
    nombre_identifiants = sum(len(lot) for lot in lots_a_traiter)
    # Messages du terminal : écrits pour la personne qui suit le traitement. Le détail
    # d'un problème est dans la feuille « Contrôle TAXREF ».
    journal.info(
        f"Lecture des statuts dans TAXREF : {quantite(nombre_identifiants, 'identifiant')}, "
        f"en {quantite(len(lots_a_traiter), 'paquet')}."
    )
    noms_types = {statut.code_type: statut.nom for statut in types_statuts}
    nombre_traites = 0
    tableaux_lots = []
    ecarts = []
    sans_ligne = set(identifiants)
    sans_type_demande = sans_ligne.copy()

    for numero, lot in enumerate(lots_a_traiter, start=1):

        def progression(
            fraction: float, deja_traites: int = nombre_traites, taille: int = len(lot)
        ) -> None:
            """Transmet l'avancement de l'ensemble à partir de celui du lot en cours.

            Les valeurs par défaut figent, pour ce lot, le nombre d'identifiants déjà
            traités et la taille du lot.

            Paramètres :
                fraction : la part du lot déjà vérifiée, de 0 à 1.
                deja_traites : le nombre d'identifiants des lots précédents.
                taille : le nombre d'identifiants du lot.
            """
            avancement.emit(100 * (deja_traites + fraction * taille) / nombre_identifiants)

        lignes_statuts, ecarts_lot = charger_lot_statuts(lot, types_demandes, numero, progression)
        ecarts.extend(ecarts_lot)
        attendus = set(lot)
        recus = 0
        for ligne in lignes_statuts:
            identifiants_concernes = attendus.intersection(identifiants_du_taxon(ligne["taxon"]))
            sans_ligne.difference_update(identifiants_concernes)
            if code_type_statut(ligne) in types_demandes:
                sans_type_demande.difference_update(identifiants_concernes)
                recus += 1

        texte = (
            f"  Paquet {numero} sur {len(lots_a_traiter)} "
            f"({quantite(len(lot), 'identifiant')}) : "
            f"{quantite(recus, 'statut reçu', 'statuts reçus')} pour les types recherchés"
        )
        if ecarts_lot:
            incomplets = dict.fromkeys(
                noms_types.get(ecart["code_type"], ecart["code_type"]) for ecart in ecarts_lot
            )
            texte += (
                ", vérification incomplète pour : "
                + ", ".join(incomplets)
                + " (voir la feuille « Contrôle TAXREF »)."
            )
        else:
            texte += ", aucun manquant."
        journal.info(texte)

        if lignes_statuts:
            tableau_lot = pd.json_normalize(lignes_statuts, sep="_")
            colonnes_requises = [
                "taxon_referenceId",
                "statusTypeName",
                "_links_statusType_href",
            ]
            manquantes = set(colonnes_requises) - set(tableau_lot.columns)
            if manquantes:
                raise ValueError("Champs TAXREF manquants : " + ", ".join(sorted(manquantes)))
            if tableau_lot[colonnes_requises].isna().any().any():
                raise ValueError("Certaines lignes TAXREF ont des champs obligatoires vides.")
            tableaux_lots.append(tableau_lot)

        nombre_traites += len(lot)
        avancement.emit(100 * nombre_traites / nombre_identifiants)

    avertissement = resumer_ecarts(ecarts, types_statuts)
    if ecarts:
        concernes = {identifiant for ecart in ecarts for identifiant in ecart["identifiants"]}
        journal.info(
            f"  Attention : pour {quantite(len(concernes), 'identifiant')}, TAXREF n'a pas "
            "permis de vérifier que tous les statuts ont été reçus. Détail dans la feuille "
            "« Contrôle TAXREF » du fichier."
        )

    if sans_ligne:
        # Une réponse groupée cohérente ne prouve pas qu'un ID absent existe.
        identifiants_a_verifier = sorted(sans_ligne)
        try:
            charger_noms_vernaculaires(pd.Series(identifiants_a_verifier))
        except (ValueError, ErreurTaxref) as erreur:
            raise ValueError(
                "Impossible de confirmer tous les identifiants sans ligne de statut : "
                + ", ".join(identifiants_a_verifier)
                + f". Aucun export. Détail : {erreur}"
            ) from erreur
    if sans_type_demande:
        # sans_ligne est inclus dans sans_type_demande : « Parmi eux ».
        journal.info(
            "  Aucun statut des types recherchés dans TAXREF, quelle que soit la région, "
            f"pour {quantite(len(sans_type_demande), 'identifiant')} : "
            + ", ".join(sorted(sans_type_demande, key=ordre_identifiant))
            + "."
        )
        if sans_ligne:
            parmi = quantite(len(sans_ligne), "identifiant n'a", "identifiants n'ont")
            journal.info(
                f"  Parmi eux, {parmi} aucun statut, quel qu'en soit le type "
                "(existence dans TAXREF vérifiée)."
            )

    if not tableaux_lots:
        raise ValueError(
            "TAXREF n'a retourné aucun statut pour les identifiants interrogés. "
            "Cela ne permet pas de conclure à une absence de protection."
        )

    tableau_complet = pd.concat(tableaux_lots, ignore_index=True)
    tableau_complet["taxon_referenceId"] = tableau_complet["taxon_referenceId"].astype(str)
    resultat = filtrer_types_statuts(tableau_complet, types_statuts)

    if resultat.empty:
        raise ValueError(
            "Des statuts ont été reçus, mais aucun ne correspond aux types "
            "retenus par le programme."
        )

    return resultat, construire_controle(ecarts, types_statuts), avertissement
