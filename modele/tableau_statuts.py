# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Tableau des statuts : tri selon la région, contenu des cases, une ligne par taxon (modèle).

Les statuts lus dans TAXREF (une ligne par statut et par territoire) sont d'abord
limités à la région ou au territoire d'outre-mer choisi (filtrer_par_region), puis réunis
en un tableau d'une ligne par taxon, avec une colonne par type de statut
(construire_tableau_statuts). Chaque case résume les statuts du taxon pour ce type :
articles, annexes, catégories de liste rouge ou territoires, selon le groupe du type
(contenu_case_statut).
"""

import logging
import re
import unicodedata

import pandas as pd

from modele.listes_recentes import saisons_des_lignes
from modele.plans_nationaux import PLANS_LOCAUX
from modele.regions import (
    CODES_HORS_METROPOLE,
    DEPARTEMENT,
    LIEU_METROPOLE,
    LIEUX_EUROPE_MONDE,
    MER_PAR_TYPE,
    NOUVELLES_REGIONS,
    REGIONS_PAR_MER,
)
from modele.taxref import charger_noms_vernaculaires, normaliser_identifiant_taxref
from modele.territoires_outre_mer import LIEU_ETAT, TERRITOIRES_OUTRE_MER, TerritoireOutreMer
from modele.textes import quantite
from modele.types_statuts import (
    LISTE_ROUGE_NATIONALE,
    LISTE_ROUGE_REGIONALE,
    TYPES_STATUTS,
    TypeStatut,
)

# Messages du terminal : leur affichage est réglé au lancement (main.configurer_terminal).
journal = logging.getLogger(__name__)


def filtrer_par_region(statuts: pd.DataFrame, region: str) -> pd.DataFrame:
    """Garde les statuts qui s'appliquent à la région ou au territoire choisi.

    Pour une ancienne région de métropole, sont gardés les statuts de l'Europe et du
    monde (listes rouges européenne et mondiale, LIEUX_EUROPE_MONDE), de la France
    entière (lieu LIEU_ETAT) et de la métropole (lieu LIEU_METROPOLE), repérés par leur
    identifiant, puis ceux de l'ancienne région choisie, de la ou des régions actuelles
    qui la contiennent et de ses départements, repérés par leur nom (voir regions.py).
    Les textes rattachés à la France entière mais propres à l'outre-mer
    (regions.CODES_HORS_METROPOLE) sont écartés, et leur nombre de lignes est signalé
    dans le terminal. De même pour les conventions marines (regions.MER_PAR_TYPE), si
    la région ne borde pas leur mer (regions.REGIONS_PAR_MER). Pour un territoire
    d'outre-mer, voir filtrer_par_territoire_outre_mer. Dans les deux cas, les plans
    nationaux d'action limités à d'autres lieux sont écartés
    (ecarter_plans_d_autres_lieux).

    Paramètres :
        statuts : les statuts lus dans TAXREF, avec les colonnes locationId,
            locationAdminLevel, locationName, statusCode, statusTypeId et sourceId
            (locationId et sourceId suffisent pour un territoire d'outre-mer).
        region : l'ancienne région choisie (clé de regions.NOUVELLES_REGIONS) ou le
            territoire d'outre-mer (clé de territoires_outre_mer.TERRITOIRES_OUTRE_MER).

    Renvoie :
        Les seules lignes de statut qui concernent la région ou le territoire.

    Lève :
        ValueError : région ou territoire inconnu ou qui n'est pas un texte, ou colonnes
            de localisation absentes.
    """
    if not isinstance(region, str):
        raise ValueError("La région sélectionnée doit être un nom de région.")

    if region in TERRITOIRES_OUTRE_MER:
        gardes = filtrer_par_territoire_outre_mer(statuts, TERRITOIRES_OUTRE_MER[region])
        return ecarter_plans_d_autres_lieux(gardes, region)

    if region not in NOUVELLES_REGIONS or region not in DEPARTEMENT:
        raise ValueError(
            f"La région ou le territoire {region!r} est inconnu, ou ses correspondances "
            "géographiques sont incomplètes."
        )

    colonnes_requises = {
        "locationId",
        "locationAdminLevel",
        "locationName",
        "statusCode",
        "statusTypeId",
    }
    colonnes_manquantes = colonnes_requises - set(statuts.columns)

    if colonnes_manquantes:
        raise ValueError(
            "Impossible de filtrer les statuts géographiquement : "
            "colonnes manquantes : " + ", ".join(sorted(colonnes_manquantes))
        )

    nouvelles_regions = NOUVELLES_REGIONS

    departements = DEPARTEMENT

    # La France entière et la métropole sont repérées par leur identifiant : si TAXREF
    # renommait l'une d'elles, ses statuts ne doivent pas disparaître (voir regions.py).
    condition_etat = statuts["locationId"] == LIEU_ETAT
    condition_territoire = statuts["locationId"] == LIEU_METROPOLE
    condition_europe_monde = statuts["locationId"].isin(LIEUX_EUROPE_MONDE)
    condition_ancienne_region = (statuts["locationAdminLevel"] == "Ancienne région") & (
        statuts["locationName"] == region
    )
    condition_region = (statuts["locationAdminLevel"] == "Région") & (
        statuts["locationName"].isin(nouvelles_regions[region])
    )
    condition_departement = (statuts["locationAdminLevel"] == "Département") & (
        statuts["locationName"].isin(departements[region])
    )

    gardes = (
        condition_europe_monde
        | condition_etat
        | condition_territoire
        | condition_region
        | condition_ancienne_region
        | condition_departement
    )

    # Textes rattachés à la France entière mais propres à l'outre-mer : écartés, avec un
    # message qui les nomme (traçabilité).
    ecartes = gardes & statuts["statusCode"].isin(CODES_HORS_METROPOLE)
    if ecartes.any():
        textes = sorted(
            {CODES_HORS_METROPOLE[code] for code in statuts.loc[ecartes, "statusCode"]}
        )
        journal.info(
            "Textes propres à l'outre-mer, écartés en métropole : "
            f"{quantite(int(ecartes.sum()), 'ligne')} ({' ; '.join(textes)})."
        )

    # Conventions marines, rattachées par TAXREF à toute la métropole : écartées si la
    # région ne borde pas leur mer, avec un message qui les nomme (voir regions.py).
    types_hors_mer = [
        code for code, mer in MER_PAR_TYPE.items() if region not in REGIONS_PAR_MER[mer]
    ]
    hors_mer = gardes & ~ecartes & statuts["statusTypeId"].isin(types_hors_mer)
    if hors_mer.any():
        noms_types = {type_statut.code_type: type_statut.nom for type_statut in TYPES_STATUTS}
        conventions = sorted(
            f"{noms_types.get(code, code)} : {MER_PAR_TYPE[code]}"
            for code in set(statuts.loc[hors_mer, "statusTypeId"])
        )
        journal.info(
            "Conventions marines écartées, la région ne bordant pas leur mer : "
            f"{quantite(int(hors_mer.sum()), 'ligne')} ({' ; '.join(conventions)})."
        )

    return ecarter_plans_d_autres_lieux(statuts[gardes & ~ecartes & ~hors_mer], region)


def ecarter_plans_d_autres_lieux(statuts: pd.DataFrame, region: str) -> pd.DataFrame:
    """Écarte les plans nationaux d'action limités à d'autres lieux que celui choisi.

    TAXREF rattache tous les plans à la France entière. Ceux d'une région ou d'un
    territoire sont repérés par leur document (sourceId, plans_nationaux.PLANS_LOCAUX) ;
    les plans écartés sont nommés dans le terminal.

    Paramètres :
        statuts : les statuts déjà triés par lieu, avec la colonne sourceId.
        region : la région ou le territoire choisi.

    Renvoie :
        Les statuts, sans les plans des autres lieux.

    Lève :
        ValueError : colonne sourceId absente.
    """
    if "sourceId" not in statuts.columns:
        raise ValueError(
            "Impossible de trier les plans nationaux d'action : colonne manquante : sourceId"
        )
    autres_plans = [source for source, plan in PLANS_LOCAUX.items() if region not in plan.lieux]
    ecartes = statuts["sourceId"].isin(autres_plans)
    if ecartes.any():
        noms = sorted(
            {PLANS_LOCAUX[int(source)].nom for source in statuts.loc[ecartes, "sourceId"]},
            key=str.casefold,
        )
        journal.info(
            "Plans nationaux d'action limités à d'autres lieux, écartés : "
            f"{quantite(int(ecartes.sum()), 'ligne')} ({' ; '.join(noms)})."
        )
    return statuts[~ecartes]


def filtrer_par_territoire_outre_mer(
    statuts: pd.DataFrame, territoire: TerritoireOutreMer
) -> pd.DataFrame:
    """Garde les statuts de la France entière et des lieux d'un territoire d'outre-mer.

    Les lieux sont comparés par leur identifiant TAXREF (locationId) et non par leur
    nom : « Guadeloupe » désigne à la fois un territoire, une région et un département.

    Paramètres :
        statuts : les statuts lus dans TAXREF, avec la colonne locationId.
        territoire : le territoire choisi (territoires_outre_mer.TERRITOIRES_OUTRE_MER).

    Renvoie :
        Les seules lignes de statut de l'État (LIEU_ETAT) ou des lieux du territoire.

    Lève :
        ValueError : colonne locationId absente.
    """
    if "locationId" not in statuts.columns:
        raise ValueError(
            "Impossible de filtrer les statuts géographiquement : colonnes manquantes : locationId"
        )
    return statuts[statuts["locationId"].isin({LIEU_ETAT, *territoire.lieux})]


def types_hors_liste(statuts: pd.DataFrame, types_statuts: list[TypeStatut]) -> list[str]:
    """Renvoie les types de statut trouvés qui ne figurent pas dans la liste affichée.

    Filet de sécurité de la liste fixe de chaque territoire d'outre-mer : un statut d'un
    autre type, publié par TAXREF après le relevé de la liste, n'aurait pas de colonne.

    Paramètres :
        statuts : les statuts de la région ou du territoire, avec la colonne
            statusTypeName (nom du type dans le programme).
        types_statuts : les types affichés en colonnes.

    Renvoie :
        Les noms des types absents de la liste, dans l'ordre alphabétique ; une liste
        vide si tous y figurent.
    """
    affiches = {type_statut.nom for type_statut in types_statuts}
    return sorted(set(statuts["statusTypeName"].dropna()) - affiches)


# Niveaux de lieu dont le nom précède la référence dans une case de protection : un même
# taxon peut y avoir des articles différents selon le département ou la province.
NIVEAUX_LOCALISES = frozenset({"Département", "Subdivision administrative"})


def extraire_article(ligne: pd.Series, avec_localisation: bool = False) -> str:
    """Extrait l'annexe ou l'article qui termine l'intitulé d'un statut.

    Formes reconnues : « Annexe II », « Annexe 1er », « Annexe II/1 », « Article 3 »,
    « Article 1er », et, outre-mer, « Article 251-1 » ou « Article 3 II ». Un intitulé
    qui ne se termine par aucune de ces formes (« … protégées à Mayotte : 8 », ou « … : »
    sans rien après) est gardé en entier, sans « : » final : une case vide laisserait
    croire à une absence de statut.

    Paramètres :
        ligne : une ligne de statut de TAXREF (statusName, locationName,
            locationAdminLevel).
        avec_localisation : vrai pour faire précéder la référence du nom du lieu, pour un
            statut départemental ou provincial (« Ain : Article 3 », « Province Nord :
            Article 251-1 »).

    Renvoie :
        La référence trouvée, ou l'intitulé entier ; un texte vide si l'intitulé est
        absent ou vide.
    """
    if not pd.notna(ligne["statusName"]):
        return ""
    intitule = ligne["statusName"].strip()
    trouve = re.search(
        r"(Annexe [IVXLCDM]+|Annexe \d+(er)?|Annexe [IVXLCDM]+/\d+"
        r"|Article [IVXLCDM]+|Article \d+(er)?"
        r"|Article \d+-\d+|Article \d+ [IVXLCDM]+)$",
        intitule,
    )
    # Sans forme reconnue, l'intitulé entier : une case vide ferait croire à une absence
    # de statut.
    reference = trouve.group(1) if trouve else intitule.removesuffix(":").strip()
    if not reference:
        return ""
    prefixe = (
        f"{ligne['locationName']} : "
        if avec_localisation and ligne["locationAdminLevel"] in NIVEAUX_LOCALISES
        else ""
    )
    return prefixe + reference


def extraire_reference_convention(ligne: pd.Series) -> str:
    """Extrait ce qui suit le dernier « : » de l'intitulé d'une convention internationale.

    « … (Convention de Berne) : Annexe II » donne « Annexe II », et « … (CMS - Convention
    de Bonn) : Accord AEWA [1999] » donne « Accord AEWA [1999] ». extraire_article ne
    reconnaît pas ces accords ni « ANNEXE 1 » en majuscules (« Accord EUROBATS - ANNEXE
    1 ») : il garderait l'intitulé entier. Un « : » final, sans rien après, est d'abord
    retiré ; un intitulé sans « : » est gardé en entier : une case vide laisserait croire
    à une absence de statut.

    Paramètres :
        ligne : une ligne de statut de TAXREF (statusName).

    Renvoie :
        La référence trouvée, ou l'intitulé entier ; un texte vide si l'intitulé est
        absent ou vide.
    """
    if not pd.notna(ligne["statusName"]):
        return ""
    intitule = ligne["statusName"].strip().removesuffix(":").strip()
    return intitule.rpartition(" : ")[2].strip()


def intitule_reglementation(ligne: pd.Series) -> str:
    """Renvoie l'intitulé complet d'un statut de réglementation, ou son code à défaut.

    Les types de réglementation réunissent des textes différents (CITES, gibier, liste
    CNPN…) : l'annexe ou l'article seul ne dirait pas de quel texte il s'agit.

    Paramètres :
        ligne : une ligne de statut de TAXREF (statusName, statusCode).

    Renvoie :
        L'intitulé ; le code du statut si l'intitulé est absent ou vide (une case vide
        laisserait croire à une absence de statut) ; un texte vide si les deux manquent.
    """
    for champ in ("statusName", "statusCode"):
        valeur = ligne.get(champ)
        if isinstance(valeur, str) and valeur.strip():
            return valeur.strip()
    return ""


def formater_lutte(ligne: pd.Series) -> str:
    """Écrit un statut de lutte contre certaines espèces : territoire, code et article.

    Forme : « territoire: code - Article N », ou « - Annexe … » si l'intitulé cite une
    annexe ; sans article ni annexe, « territoire: code ».

    Paramètres :
        ligne : une ligne de statut de TAXREF (locationName, statusCode, statusName).

    Renvoie :
        Le texte de la case ; un texte vide si le territoire ou le code manquent.
    """
    code = ligne["statusCode"]
    if (
        pd.isna(ligne["locationName"])
        or pd.isna(code)
        or (isinstance(code, str) and not code.strip())
    ):
        return ""
    article_trouve = (
        re.search(r"Article (\d+)", ligne["statusName"]) if pd.notna(ligne["statusName"]) else None
    )
    annexe_trouvee = (
        re.search(r"Annexe\s+(.+)", ligne["statusName"]) if pd.notna(ligne["statusName"]) else None
    )

    if article_trouve:
        suffixe = f" - Article {article_trouve.group(1)}"
    elif annexe_trouvee:
        suffixe = f" - Annexe {annexe_trouvee.group(1)}"
    else:
        suffixe = ""

    return f"{ligne['locationName']}: {ligne['statusCode']}{suffixe}"


def formater_liste_rouge(ligne: pd.Series, mots_cles: list[str]) -> str | None:
    """Écrit une catégorie de liste rouge, précisée par sa remarque s'il y a lieu.

    Si la remarque contient un mot-clé (« Nicheur », « Hivernant », « Visiteur »), elle
    suit le code (« VU : … ») ; sinon, l'intitulé de la liste, s'il en contient un. Une
    liste rouge régionale de département serait précédée du nom du département
    (« Cher : LC »), pour ne pas la confondre avec une liste de région : TAXREF n'en
    donne aucune (relevé du 21/12/2026), mais pourrait en ajouter.

    Paramètres :
        ligne : une ligne de statut de TAXREF (statusCode, statusRemarks, statusName,
            statusTypeId, locationAdminLevel, locationName).
        mots_cles : les mots recherchés dans la remarque et l'intitulé.

    Renvoie :
        Le texte de la case ; None si le code manque.
    """
    code = ligne.get("statusCode")
    if pd.isna(code) or (isinstance(code, str) and not code.strip()):
        return None

    remarque_avec_mot_cle = pd.notna(ligne["statusRemarks"]) and any(
        mot in ligne["statusRemarks"] for mot in mots_cles
    )

    intitule_avec_mot_cle = pd.notna(ligne["statusName"]) and any(
        mot in ligne["statusName"] for mot in mots_cles
    )

    if remarque_avec_mot_cle:
        texte = f"{ligne['statusCode']} : {ligne['statusRemarks']}"
    elif intitule_avec_mot_cle:
        # Si seul l'intitulé de la liste précise la saison, conserver cette information.
        texte = f"{ligne['statusCode']} : {ligne['statusName']}"
    else:
        texte = ligne["statusCode"]

    if (
        ligne.get("statusTypeId") == LISTE_ROUGE_REGIONALE.code_type
        and ligne.get("locationAdminLevel") == "Département"
    ):
        texte = f"{ligne['locationName']} : {texte}"
    return texte


# Saisons toujours écrites devant une catégorie de liste rouge régionale d'un oiseau.
# « nicheurs » ne l'est que si la case réunit plusieurs saisons : c'est la saison
# habituelle des listes d'oiseaux. Rien n'est écrit pour un autre taxon
# (listes_recentes.saisons_des_lignes).
SAISONS_TOUJOURS_ECRITES = {"hivernants", "de passage"}


def formater_listes_rouges_regionales(lignes: pd.DataFrame, mots_cles: list[str]) -> pd.Series:
    """Écrit les catégories de liste rouge régionale d'un taxon, précédées de leur saison.

    TAXREF ne donne la saison d'une liste que dans le titre de sa source ; elle ne compte
    que pour un oiseau (listes_recentes.saisons_des_lignes). Elle est écrite devant la
    catégorie :
    - toujours pour une liste d'hivernants ou d'oiseaux de passage (« hivernants : NT ») ;
    - pour une liste de nicheurs, seulement si la case réunit des listes de plusieurs
      saisons (« hivernants : NA; nicheurs : NT »). Une liste sans saison dans son titre
      ne compte pas.
    Une liste qui couvre plusieurs saisons (oiseaux nicheurs, de passage et hivernants de
    Provence-Alpes-Côte d'Azur, 2020) ne dit pas à laquelle se rapporte chaque
    catégorie : aucune saison n'est écrite. Les enjeux lisent la catégorie après le
    dernier « : » (enjeux.Enjeu.ajouter_niveau_selon_codes).

    Paramètres :
        lignes : les lignes de liste rouge régionale d'un taxon ; en métropole, avec sa
            classe (colonne taxon_className, listes_recentes.ajouter_classe_des_taxons).
        mots_cles : voir formater_liste_rouge.

    Renvoie :
        Le texte de chaque ligne (formater_liste_rouge), précédé de sa saison s'il y a
        lieu ; None si le code manque.
    """
    saisons = saisons_des_lignes(lignes)
    plusieurs_saisons = saisons[saisons != ""].nunique() > 1

    textes = []
    for (_, ligne), saison in zip(lignes.iterrows(), saisons, strict=True):
        texte = formater_liste_rouge(ligne, mots_cles)
        ecrite = saison in SAISONS_TOUJOURS_ECRITES or (saison == "nicheurs" and plusieurs_saisons)
        textes.append(f"{saison} : {texte}" if texte is not None and ecrite else texte)
    return pd.Series(textes, index=lignes.index, dtype="object")


def contenu_case_statut(
    cd_ref: int | str,
    nom_scientifique: str,
    statuts_groupes: pd.api.typing.DataFrameGroupBy,
    type_statut: TypeStatut,
    mots_cles: list[str],
) -> str | None:
    """Rédige la case d'un taxon pour un type de statut.

    Les lignes de statut du taxon pour ce type sont mises en forme selon le groupe du
    type (article, catégorie de liste rouge, territoire…), sans valeur vide ni doublon,
    triées (cle_de_tri) puis séparées par « ; ».

    Paramètres :
        cd_ref : le CD_REF du taxon.
        nom_scientifique : son nom scientifique, deuxième clé du regroupement.
        statuts_groupes : les statuts regroupés par CD_REF, nom scientifique et type.
        type_statut : le type de statut de la colonne.
        mots_cles : voir formater_liste_rouge.

    Renvoie :
        Le texte de la case ; None si le taxon n'a aucun statut de ce type.
    """
    # Chaque traitement extrait les valeurs sans les assembler.
    extracteurs = {
        "protection": lambda g: g.apply(
            lambda r: extraire_article(r, avec_localisation=True), axis=1
        ),
        "directive": lambda g: g.apply(extraire_article, axis=1),
        "convention": lambda g: g.apply(extraire_reference_convention, axis=1),
        "znieff": lambda g: g["locationName"],
        "lutte": lambda g: g.apply(formater_lutte, axis=1),
        "reglementation": lambda g: g.apply(intitule_reglementation, axis=1),
        "liste_rouge_regionale": lambda g: formater_listes_rouges_regionales(g, mots_cles),
        "liste_rouge": lambda g: g.apply(lambda r: formater_liste_rouge(r, mots_cles), axis=1),
        "par_defaut": lambda g: g.apply(
            lambda r: r["statusRemarks"] if pd.notna(r["statusRemarks"]) else r["locationName"],
            axis=1,
        ),
    }

    nom_type = type_statut.nom
    if (cd_ref, nom_scientifique, nom_type) in statuts_groupes.groups:
        lignes_taxon = statuts_groupes.get_group((cd_ref, nom_scientifique, nom_type))
        extracteur = (
            extracteurs["protection"]
            if type_statut.est_protection()
            else extracteurs["directive"]
            if type_statut.est_directive()
            else extracteurs["convention"]
            if type_statut.est_convention()
            else extracteurs["znieff"]
            if type_statut.est_znieff()
            else extracteurs["lutte"]
            if type_statut.est_lutte()
            else extracteurs["reglementation"]
            if type_statut.est_reglementation()
            else extracteurs["liste_rouge_regionale"]
            if type_statut.code_type == LISTE_ROUGE_REGIONALE.code_type
            else extracteurs["liste_rouge"]
            if type_statut.est_liste_rouge()
            else extracteurs["par_defaut"]
        )

        # Même regroupement pour tous les statuts : ignorer les valeurs vides.
        valeurs = extracteur(lignes_taxon).dropna()
        valeurs = [
            valeur for valeur in valeurs if not (isinstance(valeur, str) and not valeur.strip())
        ]
        # Deux lignes TAXREF qui ne diffèrent que par leur remarque donnent le même
        # texte ici (même territoire, même article) : il n'est écrit qu'une fois.
        # TAXREF ne renvoie pas toujours ses lignes dans le même ordre : le tri donne la
        # même case d'un traitement à l'autre. Les enjeux ne dépendent pas de cet ordre.
        valeurs = sorted(dict.fromkeys(valeurs), key=cle_de_tri)
        return "; ".join(valeurs) or None

    return None


def cle_de_tri(valeur: object) -> tuple[list, str]:
    """Renvoie la clé de tri d'une valeur de case.

    Ordre alphabétique sans tenir compte des accents ni des majuscules (« Ain »,
    « Ardèche », « Isère »), nombres dans l'ordre numérique (« Article 3 » avant
    « Article 13 »). Le texte exact départage deux valeurs égales à ces détails près.

    Paramètres :
        valeur : la valeur à classer, lue comme un texte.

    Renvoie :
        La clé : les morceaux du texte simplifié, nombres convertis, puis le texte exact.
    """
    texte = "".join(
        caractere
        for caractere in unicodedata.normalize("NFKD", str(valeur))
        if not unicodedata.combining(caractere)
    ).casefold()
    morceaux = [
        int(morceau) if morceau.isdecimal() else morceau for morceau in re.split(r"(\d+)", texte)
    ]
    return morceaux, str(valeur)


def extraire_codes_avant_mot_cle(texte: str, mot_cle: str) -> str | None:
    """Extrait les catégories de liste rouge dont la remarque cite le mot-clé.

    Dans « VU : Nicheur; NT : Hivernant », le mot-clé « Hivernant » donne « NT ». La
    catégorie est formée des deux caractères qui précèdent « : ».

    Paramètres :
        texte : le contenu d'une case de liste rouge.
        mot_cle : le mot recherché (« Nicheur », « Hivernant », « Visiteur »…).

    Renvoie :
        Les catégories trouvées, séparées par « ; » ; None s'il n'y en a aucune.
    """
    # Expression régulière pour trouver les deux lettres avant " : " et "Hivernant"
    motif = rf"(\w{{2}})\s*:\s*[^:]*\b{re.escape(mot_cle)}\b"

    # Rechercher toutes les correspondances dans la chaîne
    codes = re.findall(motif, texte)

    # Joindre les lettres trouvées avec un "; "
    resultat = "; ".join(codes)

    return resultat if codes else None  # Retourne None si aucune correspondance n'est trouvée


def retirer_segments_avec_mot_cle(texte: str, mot_cle: str) -> str:
    """Retire d'une case de liste rouge les morceaux qui citent le mot-clé.

    Les morceaux sont séparés par « ; ». Dans « LC; NT : Hivernant », le mot-clé
    « Hivernant » laisse « LC ».

    Paramètres :
        texte : le contenu d'une case de liste rouge.
        mot_cle : le mot recherché (« Nicheur », « Hivernant », « Visiteur »…).

    Renvoie :
        Le reste du texte, sans « ; » en trop au début ni à la fin.
    """
    # Expression régulière pour capturer les segments contenant le mot-clé
    motif = rf"(?:[^;]*\b{re.escape(mot_cle)}\b[^;]*;?)"

    # Supprimer les segments correspondants
    resultat = re.sub(motif, "", texte).strip()

    # Nettoyer les séparateurs superflus
    resultat = re.sub(r";\s*$", "", resultat)  # Supprime le dernier ";" éventuel
    resultat = re.sub(r"^\s*;", "", resultat)  # Supprime un ";" en début de chaîne

    return resultat


def tri_oiseaux(tableau: pd.DataFrame, mots_cles: list[str]) -> pd.DataFrame:
    """Sépare de la liste rouge nationale les catégories précisées par un mot-clé.

    Pour chaque mot-clé, une colonne « Liste rouge nationale - <mot-clé> » reçoit les
    catégories dont la précision (remarque ou intitulé, voir formater_liste_rouge) le
    cite (extraire_codes_avant_mot_cle), et les morceaux correspondants sont retirés
    de la colonne « Liste rouge nationale ». Ces colonnes servent au calcul de l'enjeu des
    oiseaux (enjeux.determiner_enjeu).

    Paramètres :
        tableau : une ligne par taxon, avec la colonne « Liste rouge nationale ».
        mots_cles : les mots recherchés (« Hivernant », « Nicheur », « Visiteur »…).

    Renvoie :
        Un nouveau tableau, avec une colonne de plus par mot-clé.
    """
    for statut in ["Liste rouge nationale"]:  # , "Liste rouge régionale"] :
        for mot_cle in mots_cles:
            tableau = tableau.assign(
                **{
                    f"{statut} - {mot_cle}": [
                        extraire_codes_avant_mot_cle(valeur, mot_cle) if valeur else None
                        for valeur in tableau[statut]
                    ]
                }
            )

            tableau = tableau.assign(
                **{
                    statut: [
                        retirer_segments_avec_mot_cle(valeur, mot_cle) if valeur else None
                        for valeur in tableau[statut]
                    ]
                }
            )

    return tableau


def construire_tableau_statuts(
    statuts: pd.DataFrame,
    types_statuts: list[TypeStatut],
    mots_cles: list[str],
    separer_saisons: bool = True,
) -> pd.DataFrame:
    """Réunit les statuts en un tableau d'une ligne par taxon et d'une colonne par type.

    Seules les lignes des types de la liste comptent : un taxon qui n'a que des statuts
    d'autres types n'a pas de ligne (voir types_hors_liste). Colonnes : CD_REF
    (taxon_referenceId), nom scientifique de référence, nom vernaculaire (lu dans
    TAXREF), puis une colonne par type de statut (contenu_case_statut). La liste rouge
    nationale est ensuite séparée par mot-clé (tri_oiseaux), sauf demande contraire : les
    colonnes de saison sont rangées juste après la liste rouge régionale (ou la nationale,
    sans colonne régionale). En métropole, les listes rouges régionales et ZNIEFF ont été
    choisies avant (listes_recentes.garder_listes_recentes) : une case garde toutes les
    listes reçues, par exemple deux listes d'un même niveau.

    Paramètres :
        statuts : les statuts de la région ou du territoire (filtrer_par_region, puis
            en métropole listes_recentes.garder_listes_recentes).
        types_statuts : les types de statuts, dans l'ordre des colonnes.
        mots_cles : les mots recherchés dans les listes rouges (« Hivernant »,
            « Nicheur », « Visiteur »…).
        separer_saisons : vrai pour ajouter une colonne de liste rouge nationale par
            mot-clé (utilisée par les enjeux de la métropole) ; faux pour l'outre-mer,
            où la remarque reste dans la case.

    Renvoie :
        Le tableau des statuts, une ligne par taxon.

    Lève :
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée pendant la lecture des noms
            vernaculaires.
    """
    # Seules les lignes des types affichés comptent (les autres : types_hors_liste).
    statuts = statuts[statuts["statusTypeName"].isin([t.nom for t in types_statuts])]

    # Nom de référence du CD_REF : le même sur toutes ses lignes. Le nom complet d'une
    # ligne peut être celui d'un synonyme, et le taxon apparaîtrait sur deux lignes.
    noms = statuts["taxon_referenceNameHtml"].fillna(statuts["taxon_fullNameHtml"])
    statuts = statuts.assign(**{"Nom scientifique": noms.str.replace(r"<[^>]+>", "", regex=True)})

    # Identifiants uniques pour le tableau de sortie
    cd_refs = statuts["taxon_referenceId"].drop_duplicates()
    tableau = pd.DataFrame(cd_refs, columns=["taxon_referenceId"])

    # Ajout des noms scientifiques
    noms_scientifiques = statuts[["taxon_referenceId", "Nom scientifique"]].drop_duplicates()
    tableau = tableau.merge(noms_scientifiques, on="taxon_referenceId", how="left")

    # Noms vernaculaires récupérés par lots, associés à leur CD_REF.
    noms_vernaculaires = charger_noms_vernaculaires(cd_refs)
    tableau["Nom vernaculaire"] = tableau["taxon_referenceId"].map(
        lambda cd_ref: noms_vernaculaires[normaliser_identifiant_taxref(cd_ref)]
    )

    # Préparation des données groupées pour éviter les répétitions
    statuts_groupes = statuts.groupby(["taxon_referenceId", "Nom scientifique", "statusTypeName"])

    # Ajout des colonnes pour chaque statut. apply appelle la fonction tout de suite,
    # pendant ce tour de boucle : type_statut a donc la bonne valeur (B023 est une fausse
    # alerte ici).
    for type_statut in types_statuts:
        tableau[type_statut.nom] = tableau[["taxon_referenceId", "Nom scientifique"]].apply(
            lambda x: contenu_case_statut(
                x["taxon_referenceId"],
                x["Nom scientifique"],
                statuts_groupes,
                type_statut,  # noqa: B023
                mots_cles,
            ),
            axis=1,
        )

    # Tri pour les oiseaux (colonnes de saison, pour les enjeux de la métropole).
    if separer_saisons:
        tableau = tri_oiseaux(tableau, mots_cles)
        # tri_oiseaux ajoute les colonnes de saison à la fin : elles sont rangées juste
        # après la liste rouge régionale (ou la nationale, sans colonne régionale).
        saisons = [f"{LISTE_ROUGE_NATIONALE.nom} - {mot_cle}" for mot_cle in mots_cles]
        autres = [colonne for colonne in tableau.columns if colonne not in saisons]
        if LISTE_ROUGE_REGIONALE.nom in autres:
            repere = LISTE_ROUGE_REGIONALE.nom
        else:
            repere = LISTE_ROUGE_NATIONALE.nom
        position = autres.index(repere) + 1
        tableau = tableau[autres[:position] + saisons + autres[position:]]

    return tableau
