# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Choix de la liste la plus récente : listes rouges régionales et ZNIEFF (modèle).

Pour une ancienne région, TAXREF peut donner à un même taxon des listes de plusieurs
niveaux : celle de la région actuelle (liste rouge des poissons du Grand Est, 2025),
celle de l'ancienne région (Alsace, 2014) et celles des départements.
garder_listes_recentes ne garde, pour chaque taxon, type de statut et saison, que le
niveau de la liste la plus récente.

Règle reprise d'AutoUpdateTAXREF (choix validés les 19 et 20/12/2026) :
- l'année d'une liste est celle de son document source (fiche de la source dans
  TAXREF, champ year) ; un niveau prend l'année de sa liste la plus récente ;
- la règle s'applique taxon par taxon : un taxon que la liste récente ne cite pas garde
  l'ancienne, car TAXREF ne dit pas quelles espèces couvre une liste. Ces cas sont
  signalés, pour vérification ;
- des saisons différentes (nicheurs, hivernants, de passage), repérées dans le titre
  des sources, ne se comparent pas.

Choix propres à Statuthèque (validés le 21/12/2026) :
- la saison ne compte que pour un oiseau (classe Aves dans TAXREF : saisons_des_lignes),
  car deux listes réunissent des oiseaux nicheurs et d'autres groupes ;
- à année égale, ou si une année est inconnue, la région actuelle est préférée, puis
  l'ancienne région, puis le département (AutoUpdateTAXREF, lui, garde tout) ;
- seuls les listes rouges régionales et les listes ZNIEFF sont concernés : un texte
  réglementaire plus récent n'abroge pas un texte plus ancien (par exemple, les deux
  arrêtés de protection nationale du brochet, de 1988 et 2008) ;
- la règle ne vaut qu'en métropole : outre-mer, les niveaux sont organisés autrement ;
- un taxon qui garde une liste plus ancienne n'est signalé que si la liste plus récente
  porte sur les mêmes espèces, c'est-à-dire si les deux listes ont au moins un taxon du
  fichier en commun. AutoUpdateTAXREF compare groupe taxonomique par groupe ; ici, le
  groupe des taxons n'est pas connu, et une liste des poissons ne dit rien d'un
  mammifère.
"""

import html
import logging
import re

import pandas as pd

from modele.taxref import (
    charger_fiches_sources,
    charger_fiches_taxons,
    normaliser_identifiant_taxref,
)
from modele.textes import quantite
from modele.types_statuts import DETERMINANT_ZNIEFF, LISTE_ROUGE_REGIONALE

# Messages du terminal : leur affichage est réglé au lancement (main.configurer_terminal).
journal = logging.getLogger(__name__)

# Types concernés, par code TAXREF (statusTypeId).
TYPES_LISTE_PLUS_RECENTE = {
    LISTE_ROUGE_REGIONALE.code_type: LISTE_ROUGE_REGIONALE,
    DETERMINANT_ZNIEFF.code_type: DETERMINANT_ZNIEFF,
}

# Niveaux comparés (champ locationAdminLevel de TAXREF), du préféré au moins préféré à
# année égale ou inconnue, avec leur nom dans la feuille de contrôle : « Région » seul
# pourrait faire croire à l'ancienne région.
NIVEAUX = {
    "Région": "Région actuelle",
    "Ancienne région": "Ancienne région",
    "Département": "Département",
}

# Saisons repérées dans le titre des sources (listes d'oiseaux surtout), comme dans
# AutoUpdateTAXREF. Elles servent aussi aux étiquettes des cases de liste rouge
# régionale (tableau_statuts.formater_listes_rouges_regionales), et ne comptent que pour
# un oiseau (saisons_des_lignes).
MOTIFS_SAISONS = {
    "nicheurs": r"nicheu",
    "hivernants": r"hivern",
    "de passage": r"passage|migrat|visiteu",
}

# Classe des oiseaux dans TAXREF (champ className de la fiche d'un taxon).
CLASSE_OISEAUX = "Aves"

# Constats de la feuille de contrôle « Listes régionales ».
ECARTEE_PLUS_ANCIENNE = "Écartée : liste plus récente à un autre niveau"
ECARTEE_MEME_ANNEE = "Écartée : même année, niveau préféré gardé"
ECARTEE_ANNEE_INCONNUE = "Écartée : année inconnue, niveau préféré gardé"
GARDEE_A_VERIFIER = (
    "Gardée, à vérifier : la liste plus récente d'un autre niveau ne cite pas ce taxon"
)

COLONNES_CONTROLE = [
    "CD_REF",
    "Nom scientifique",
    "Type de statut",
    "Constat",
    "Liste concernée",
    "Année",
    "Niveau",
    "Lieu",
    "Valeur",
    "Liste retenue ou plus récente",
    "Niveau de cette liste",
    "Lieu de cette liste",
]


def detecter_saisons(source: object) -> str:
    """Repère les saisons citées dans le titre d'une source.

    Exemple : « Liste rouge des Oiseaux hivernants du Grand Est » donne « hivernants ».
    Dans les citations de TAXREF, le titre est en italique (<em>…</em>) : la saison n'est
    cherchée que là, car le reste de la citation peut tromper (éditeur « Bretagne Grands
    Migrateurs » des listes des poissons et des écrevisses de Bretagne, relevé du
    21/12/2026). Sans italique, toute la citation est lue.

    Paramètres :
        source : la citation de la source (champ source d'une ligne de statut).

    Renvoie :
        Les saisons trouvées, triées et séparées par des virgules ; un texte vide si
        aucune n'est citée ou si la citation manque.
    """
    if not isinstance(source, str):
        return ""
    titre = re.search(r"<em>(.*?)</em>", source, flags=re.DOTALL | re.IGNORECASE)
    texte = html.unescape(titre.group(1) if titre else source).lower()
    return ", ".join(
        sorted(nom for nom, motif in MOTIFS_SAISONS.items() if re.search(motif, texte))
    )


def saisons_des_lignes(lignes: pd.DataFrame) -> pd.Series:
    """Renvoie la saison de chaque ligne de statut, seulement pour un oiseau.

    La saison est lue dans le titre de la source (detecter_saisons). Elle ne compte que
    pour un oiseau : « nicheurs » n'a pas de sens pour un mammifère, et deux listes
    réunissent des oiseaux nicheurs et d'autres groupes (oiseaux nicheurs et mammifères
    d'Auvergne-Rhône-Alpes, 2024 ; oiseaux nicheurs, reptiles et amphibiens de Corse,
    2017 ; relevé du 21/12/2026). La classe du taxon vient de la colonne taxon_className
    (ajouter_classe_des_taxons) ; sans cette colonne, la saison du titre est gardée.

    Paramètres :
        lignes : des lignes de statut, avec la colonne source si TAXREF la donne.

    Renvoie :
        La saison de chaque ligne (detecter_saisons), avec le même index ; un texte vide
        pour un taxon qui n'est pas un oiseau, ou dont TAXREF ne donne pas la classe (les
        reptiles n'en ont pas).
    """
    if "source" in lignes:
        saisons = lignes["source"].map(detecter_saisons)
    else:
        saisons = pd.Series("", index=lignes.index, dtype="object")
    if "taxon_className" in lignes:
        saisons = saisons.where(lignes["taxon_className"] == CLASSE_OISEAUX, "")
    return saisons


def ajouter_classe_des_taxons(statuts: pd.DataFrame) -> pd.DataFrame:
    """Ajoute aux statuts la classe TAXREF des taxons cités par une liste à saison.

    Seuls les taxons d'une liste rouge régionale ou d'une liste ZNIEFF dont le titre
    nomme une saison (detecter_saisons) sont lus dans TAXREF, par lots de 100 fiches
    (taxref.charger_fiches_taxons) : la saison ne compte que pour un oiseau
    (saisons_des_lignes). Le 21/12/2026, les listes rouges régionales à saison citaient
    625 taxons pour toute la métropole (7 requêtes), et de 160 à 481 taxons pour une
    région (2 à 5 requêtes).

    Paramètres :
        statuts : les statuts de la région choisie (filtrer_par_region), avec les
            colonnes taxon_referenceId et statusTypeId ; source, si TAXREF la donne. Ce
            tableau n'est pas modifié.

    Renvoie :
        Une copie des statuts avec la colonne taxon_className : la classe du taxon
        (« Aves » pour un oiseau) pour les taxons concernés ; vide pour les autres, et
        si la fiche ne donne pas de classe.

    Lève :
        ValueError : réponse TAXREF incorrecte (taxref.charger_fiches_taxons).
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée pendant la lecture des fiches.
    """
    statuts = statuts.copy()
    avec_saison = statuts["statusTypeId"].isin(TYPES_LISTE_PLUS_RECENTE)
    if "source" in statuts:
        avec_saison &= statuts["source"].map(detecter_saisons) != ""
    else:
        avec_saison &= False
    concernes = set(statuts.loc[avec_saison, "taxon_referenceId"])
    # Un taxon sans fiche n'arrête pas le traitement : sa classe reste inconnue.
    fiches = (
        charger_fiches_taxons(pd.Series(list(concernes)), absents_permis=True) if concernes else {}
    )
    # La classe est celle du taxon : elle va sur toutes ses lignes.
    statuts["taxon_className"] = pd.Series(
        [
            fiches.get(normaliser_identifiant_taxref(cd_ref), {}).get("className")
            if cd_ref in concernes
            else None
            for cd_ref in statuts["taxon_referenceId"]
        ],
        index=statuts.index,
        dtype="object",
    )
    return statuts


def annee_de_la_fiche(fiche: dict | None) -> int | None:
    """Renvoie l'année de publication d'une source, lue dans sa fiche.

    Paramètres :
        fiche : la fiche de la source (taxref.charger_fiches_sources) ; None si elle
            n'a pas pu être lue.

    Renvoie :
        L'année (quatre chiffres) ; None si la fiche manque ou ne donne pas d'année.
    """
    if not isinstance(fiche, dict):
        return None
    annee = str(fiche.get("year") or "").strip()
    return int(annee) if re.fullmatch(r"[0-9]{4}", annee) else None


def citer_source(identifiant: str | None, fiche: dict | None) -> str:
    """Écrit la citation courte d'une source, suivie de son identifiant TAXREF.

    Exemple : « Onema et al. (2014), source 185869 ». Les balises (<i>…) sont retirées.

    Paramètres :
        identifiant : l'identifiant normalisé de la source ; None s'il manque.
        fiche : sa fiche ; None si elle n'a pas pu être lue.

    Renvoie :
        La citation ; « Source 185869 » sans citation courte ; « Source inconnue » sans
        identifiant.
    """
    if identifiant is None:
        return "Source inconnue"
    courte = fiche.get("shortCitation") if isinstance(fiche, dict) else None
    if isinstance(courte, str) and courte.strip():
        texte = re.sub(r"<[^>]+>", "", html.unescape(courte)).strip()
        return f"{texte}, source {identifiant}"
    return f"Source {identifiant}"


def identifiant_source(valeur: object) -> str | None:
    """Renvoie l'identifiant normalisé d'une source ; None s'il est vide ou invalide."""
    try:
        return normaliser_identifiant_taxref(valeur)
    except ValueError:
        return None


def valeur_du_statut(ligne: pd.Series) -> str:
    """Renvoie la valeur d'un statut pour la feuille de contrôle.

    La catégorie pour une liste rouge (« VU »), « Déterminante » pour une liste ZNIEFF
    (TAXREF y écrit « true »).
    """
    if ligne["statusTypeId"] == DETERMINANT_ZNIEFF.code_type:
        return "Déterminante"
    code = ligne.get("statusCode")
    return str(code) if pd.notna(code) else ""


def nom_scientifique(ligne: pd.Series) -> str:
    """Renvoie le nom de référence du taxon d'une ligne, sans balises.

    Le nom complet de la ligne peut être celui d'un synonyme : il ne sert qu'à défaut.
    """
    nom = ligne.get("taxon_referenceNameHtml")
    if not isinstance(nom, str):
        nom = ligne.get("taxon_fullNameHtml")
    return re.sub(r"<[^>]+>", "", nom).strip() if isinstance(nom, str) else ""


def garder_listes_recentes(
    statuts: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame | None, str | None]:
    """Ne garde, pour chaque taxon, que le niveau de la liste la plus récente.

    Concerne les listes rouges régionales et les listes ZNIEFF des niveaux région
    actuelle, ancienne région et département (voir le début du module). Les autres
    lignes ne changent pas. Pour chaque taxon, type et saison :
    1. chaque niveau prend l'année de sa liste la plus récente ; elle est inconnue si
       l'année de l'une de ses listes l'est. Les fiches des sources ne sont lues que là
       où plusieurs niveaux coexistent, pour un même type et une même saison ;
    2. les niveaux dont l'année est connue et plus ancienne que celle du niveau le plus
       récent sont écartés ;
    3. s'il reste plusieurs niveaux (même année, ou année inconnue), seul le niveau
       préféré est gardé : région actuelle, puis ancienne région, puis département ;
    4. les listes gardées alors qu'une liste plus récente d'un autre niveau, qui porte
       sur les mêmes espèces (au moins un taxon du fichier en commun) mais ne cite pas
       le taxon, existe pour le même type et la même saison sont signalées.
    Plusieurs listes d'un même niveau (deux listes du Grand Est, ou de plusieurs
    départements) restent toutes gardées.

    Paramètres :
        statuts : les statuts de l'ancienne région choisie (filtrer_par_region), avec
            les colonnes taxon_referenceId, statusTypeId, locationAdminLevel et
            locationName ; sourceId et source, si TAXREF les donne ; taxon_className
            (ajouter_classe_des_taxons), pour ne compter la saison que pour un oiseau.

    Renvoie :
        Les statuts gardés (index renuméroté) ; la feuille de contrôle « Listes
        régionales » (COLONNES_CONTROLE), None s'il n'y a rien à signaler ; la réserve
        pour la fenêtre de fin (année inconnue, taxons à vérifier : rediger_reserve),
        None s'il n'y a rien à signaler.

    Lève :
        TraitementAnnule : l'annulation a été demandée pendant la lecture des fiches.
    """
    statuts = statuts.reset_index(drop=True)
    concernees = statuts["statusTypeId"].isin(TYPES_LISTE_PLUS_RECENTE) & statuts[
        "locationAdminLevel"
    ].isin(NIVEAUX)
    if not concernees.any():
        return statuts, None, None

    lignes = statuts[concernees].copy()
    # TAXREF peut omettre l'identifiant ou la citation de la source : l'année est alors
    # inconnue (réserve), et la saison n'est pas repérée. La saison ne compte que pour un
    # oiseau.
    vide = pd.Series(None, index=lignes.index, dtype="object")
    lignes["_source"] = lignes.get("sourceId", vide).map(identifiant_source)
    lignes["_saison"] = saisons_des_lignes(lignes)
    lignes["_rang"] = lignes["locationAdminLevel"].map(list(NIVEAUX).index)
    cle_taxon = ["taxon_referenceId", "statusTypeId", "_saison"]

    # 1. Années des sources, lues seulement là où plusieurs niveaux coexistent pour un
    # même type et une même saison : ailleurs, il n'y a rien à comparer.
    a_comparer = (
        lignes.groupby(["statusTypeId", "_saison"])["locationAdminLevel"].transform("nunique") > 1
    )
    sources_a_dater = list(dict.fromkeys(lignes.loc[a_comparer, "_source"].dropna()))
    fiches = charger_fiches_sources(sources_a_dater) if sources_a_dater else {}
    lignes["_annee"] = pd.Series(
        [
            annee_de_la_fiche(fiches.get(source)) if comparer and source else None
            for source, comparer in zip(lignes["_source"], a_comparer, strict=True)
        ],
        index=lignes.index,
        dtype="float",
    )
    # Année d'un niveau : celle de sa liste la plus récente ; inconnue si l'une de ses
    # listes n'a pas d'année connue.
    annees = lignes.groupby(cle_taxon + ["locationAdminLevel"])["_annee"]
    toutes_connues = annees.transform("count") == annees.transform("size")
    lignes["_annee_niveau"] = annees.transform("max").where(toutes_connues)

    # 2. Niveaux plus anciens que le plus récent : écartés.
    annee_max = lignes.groupby(cle_taxon)["_annee_niveau"].transform("max")
    plus_ancienne = lignes["_annee_niveau"].notna() & (lignes["_annee_niveau"] < annee_max)

    # 3. Plusieurs niveaux restants (même année, ou année inconnue) : le niveau préféré.
    rang_prefere = (
        lignes["_rang"]
        .where(~plus_ancienne)
        .groupby([lignes[colonne] for colonne in cle_taxon])
        .transform("min")
    )
    non_prefere = ~plus_ancienne & (lignes["_rang"] > rang_prefere)
    # Même année si les deux niveaux ont une année connue ; sinon, année inconnue.
    annee_gardee = (
        lignes["_annee_niveau"]
        .where(lignes["_rang"] == rang_prefere)
        .groupby([lignes[colonne] for colonne in cle_taxon])
        .transform("max")
    )
    meme_annee = non_prefere & lignes["_annee_niveau"].notna() & annee_gardee.notna()

    lignes["_constat"] = None
    lignes.loc[plus_ancienne, "_constat"] = ECARTEE_PLUS_ANCIENNE
    lignes.loc[non_prefere & meme_annee, "_constat"] = ECARTEE_MEME_ANNEE
    lignes.loc[non_prefere & ~meme_annee, "_constat"] = ECARTEE_ANNEE_INCONNUE
    ecartees = lignes[lignes["_constat"].notna()]
    gardees = lignes[lignes["_constat"].isna()]

    # 4. Listes gardées alors qu'une liste plus récente d'un autre niveau, sur les mêmes
    # espèces, existe pour le même type et la même saison, sans citer le taxon.
    a_verifier = listes_gardees_a_verifier(lignes, gardees)

    controle = construire_controle_listes(ecartees, gardees, a_verifier, fiches)
    resumer_dans_le_terminal(ecartees, a_verifier)

    sans_source = int((a_comparer & lignes["_source"].isna()).sum())
    reserve = rediger_reserve(sources_a_dater, fiches, sans_source, a_verifier)

    return statuts.drop(index=ecartees.index).reset_index(drop=True), controle, reserve


def rediger_reserve(
    sources_a_dater: list[str],
    fiches: dict[str, dict | None],
    sans_source: int,
    a_verifier: pd.DataFrame,
) -> str | None:
    """Rédige la réserve de la fenêtre de fin sur les listes régionales.

    Deux cas peuvent fausser une liste rouge régionale ou ZNIEFF affichée, chacun dans
    son paragraphe :
    - une année inconnue (fiche de source illisible ou sans année, ligne sans identifiant
      de source) : le niveau de la liste a été préféré à son année. Ce paragraphe est
      aussi écrit dans le terminal ;
    - un taxon qui garde une liste plus ancienne : il a peut-être été retiré de la liste
      plus récente (le terminal le signale déjà, resumer_dans_le_terminal).

    Paramètres :
        sources_a_dater : les sources dont l'année a été demandée.
        fiches : leurs fiches (None si illisible).
        sans_source : le nombre de lignes à comparer sans identifiant de source.
        a_verifier : les listes gardées à vérifier (listes_gardees_a_verifier).

    Renvoie :
        La réserve (paragraphes séparés par une ligne vide) ; None s'il n'y a rien à
        signaler.
    """
    paragraphes = []
    causes = []
    inconnues = [source for source in sources_a_dater if annee_de_la_fiche(fiches[source]) is None]
    if inconnues:
        causes.append(
            f"L'année de {quantite(len(inconnues), 'document source', 'documents sources')} "
            "n'a pas pu être lue dans TAXREF"
        )
    if sans_source:
        verbe = "n'a" if sans_source == 1 else "n'ont"
        causes.append(
            f"{quantite(sans_source, 'ligne')} de statut {verbe} pas d'identifiant de source "
            "dans TAXREF"
        )
    if causes:
        annee_inconnue = (
            " ; ".join(causes) + ". Pour les listes rouges régionales et les listes ZNIEFF "
            "concernées, le niveau de la liste a été préféré à son année (région actuelle, "
            "puis ancienne région, puis département) : voir la feuille « Listes régionales »."
        )
        journal.info("  " + annee_inconnue)
        paragraphes.append(annee_inconnue)

    taxons = a_verifier["taxon_referenceId"].nunique()
    if taxons:
        verbe, pronom = ("garde", "le") if taxons == 1 else ("gardent", "les")
        paragraphes.append(
            f"{quantite(taxons, 'taxon')} {verbe} une liste rouge régionale ou une liste ZNIEFF "
            f"plus ancienne : la liste plus récente d'un autre niveau, sur les mêmes espèces, "
            f"ne {pronom} cite pas. À vérifier dans la feuille « Listes régionales »."
        )
    return "\n\n".join(paragraphes) or None


def listes_gardees_a_verifier(lignes: pd.DataFrame, gardees: pd.DataFrame) -> pd.DataFrame:
    """Repère les listes gardées alors qu'une liste plus récente d'un autre niveau existe.

    Pour un même type et une même saison, la liste la plus récente d'un autre niveau ne
    cite pas le taxon : il a peut-être été retiré lors d'une révision. Seules comptent
    les listes qui portent sur les mêmes espèces que celle du taxon, c'est-à-dire qui
    ont avec elle au moins un taxon du fichier en commun ; sinon (liste rouge des
    poissons face à celle des mammifères), rien n'est signalé. Seules les années connues
    sont comparées.

    Paramètres :
        lignes : toutes les lignes concernées, avec les colonnes _source, _saison et
            _annee (garder_listes_recentes).
        gardees : les lignes gardées.

    Renvoie :
        Les lignes gardées à vérifier, avec la colonne _references : l'index (dans
        lignes) des lignes de la liste plus récente.
    """
    datees = gardees[gardees["_annee"].notna()]
    if datees.empty:
        return datees.assign(_references=None)

    # Sources déjà rattachées à chaque taxon, même écartées : une liste récente qui cite
    # le taxon n'est pas une liste « qui ne le cite pas ».
    sources_du_taxon = lignes.groupby(["taxon_referenceId", "statusTypeId", "_saison"])[
        "_source"
    ].agg(set)
    # Taxons du fichier cités par chaque liste, lignes écartées comprises : deux listes
    # qui en ont au moins un en commun portent sur les mêmes espèces.
    taxons_par_source = lignes.groupby("_source")["taxon_referenceId"].agg(set).to_dict()

    a_verifier = []
    references = []
    for index, ligne in datees.iterrows():
        meme_liste = (gardees["statusTypeId"] == ligne["statusTypeId"]) & (
            gardees["_saison"] == ligne["_saison"]
        )
        plus_recentes = gardees[
            meme_liste
            & (gardees["locationAdminLevel"] != ligne["locationAdminLevel"])
            & (gardees["_annee"] > ligne["_annee"])
        ]
        # Filtre avant de prendre la plus récente : une liste des poissons de 2025 ne doit
        # pas masquer une liste des mammifères de 2020.
        taxons_de_la_liste = taxons_par_source.get(ligne["_source"], set())
        plus_recentes = plus_recentes.loc[
            [
                bool(taxons_par_source.get(source, set()) & taxons_de_la_liste)
                for source in plus_recentes["_source"]
            ]
        ]
        if plus_recentes.empty:
            continue
        annee_recente = plus_recentes["_annee"].max()
        recentes = plus_recentes[plus_recentes["_annee"] == annee_recente]
        deja_citees = sources_du_taxon[
            (ligne["taxon_referenceId"], ligne["statusTypeId"], ligne["_saison"])
        ]
        if deja_citees & set(recentes["_source"].dropna()):
            continue
        a_verifier.append(index)
        references.append(list(recentes.index))

    resultat = datees.loc[a_verifier].copy()
    resultat["_references"] = pd.Series(references, index=resultat.index, dtype="object")
    return resultat


def decrire_liste(ligne: pd.Series, fiches: dict[str, dict | None]) -> dict[str, object]:
    """Décrit la liste d'une ligne : citation, année, niveau et lieu."""
    annee = ligne["_annee"]
    return {
        "Liste concernée": citer_source(ligne["_source"], fiches.get(ligne["_source"])),
        "Année": int(annee) if pd.notna(annee) else "inconnue",
        "Niveau": NIVEAUX[ligne["locationAdminLevel"]],
        "Lieu": ligne["locationName"],
    }


def decrire_references(references: pd.DataFrame, fiches: dict[str, dict | None]) -> dict:
    """Décrit la ou les listes retenues (ou plus récentes), sans doublon.

    Plusieurs listes (de plusieurs départements, par exemple) sont séparées par « ; ».
    """

    def joindre(valeurs: list[str]) -> str:
        return " ; ".join(dict.fromkeys(valeurs))

    return {
        "Liste retenue ou plus récente": joindre(
            [citer_source(source, fiches.get(source)) for source in references["_source"]]
        ),
        "Niveau de cette liste": joindre(
            [NIVEAUX[niveau] for niveau in references["locationAdminLevel"]]
        ),
        "Lieu de cette liste": joindre(list(references["locationName"])),
    }


def construire_controle_listes(
    ecartees: pd.DataFrame,
    gardees: pd.DataFrame,
    a_verifier: pd.DataFrame,
    fiches: dict[str, dict | None],
) -> pd.DataFrame | None:
    """Construit la feuille de contrôle « Listes régionales ».

    Une ligne par liste écartée, avec la liste retenue pour le même taxon, type et
    saison ; une ligne par liste gardée à vérifier, avec la liste plus récente qui ne
    cite pas le taxon. Le niveau de chaque liste est écrit en toutes lettres (région
    actuelle, ancienne région ou département).

    Paramètres :
        ecartees, gardees, a_verifier : voir garder_listes_recentes.
        fiches : les fiches des sources lues.

    Renvoie :
        La feuille (COLONNES_CONTROLE), triée par type, nom et constat ; None s'il n'y a
        rien à signaler.
    """
    rangees = []
    for _, ligne in ecartees.iterrows():
        retenues = gardees[
            (gardees["taxon_referenceId"] == ligne["taxon_referenceId"])
            & (gardees["statusTypeId"] == ligne["statusTypeId"])
            & (gardees["_saison"] == ligne["_saison"])
        ]
        rangees.append(
            rangee_controle(ligne, ligne["_constat"], fiches)
            | decrire_references(retenues, fiches)
        )
    for _, ligne in a_verifier.iterrows():
        recentes = gardees.loc[ligne["_references"]]
        rangees.append(
            rangee_controle(ligne, GARDEE_A_VERIFIER, fiches)
            | decrire_references(recentes, fiches)
        )
    if not rangees:
        return None

    controle = pd.DataFrame(rangees, columns=COLONNES_CONTROLE)
    return controle.sort_values(
        ["Type de statut", "Nom scientifique", "Constat", "Niveau", "Lieu"], kind="stable"
    ).reset_index(drop=True)


def rangee_controle(ligne: pd.Series, constat: str, fiches: dict[str, dict | None]) -> dict:
    """Début d'une ligne de la feuille de contrôle : taxon, type, constat et liste."""
    return {
        "CD_REF": ligne["taxon_referenceId"],
        "Nom scientifique": nom_scientifique(ligne),
        "Type de statut": TYPES_LISTE_PLUS_RECENTE[ligne["statusTypeId"]].nom,
        "Constat": constat,
        **decrire_liste(ligne, fiches),
        "Valeur": valeur_du_statut(ligne),
    }


def resumer_dans_le_terminal(ecartees: pd.DataFrame, a_verifier: pd.DataFrame) -> None:
    """Écrit dans le terminal, par type, le nombre de listes écartées et à vérifier."""
    for code, type_statut in TYPES_LISTE_PLUS_RECENTE.items():
        nombre_ecartees = int((ecartees["statusTypeId"] == code).sum())
        taxons_a_verifier = a_verifier.loc[
            a_verifier["statusTypeId"] == code, "taxon_referenceId"
        ].nunique()
        if not nombre_ecartees and not taxons_a_verifier:
            continue
        journal.info(
            f"{type_statut.nom}, liste la plus récente : "
            f"{quantite(nombre_ecartees, 'ligne écartée', 'lignes écartées')}, "
            f"{quantite(taxons_a_verifier, 'taxon')} gardant une liste plus ancienne "
            "(à vérifier). Détail dans la feuille « Listes régionales »."
        )
