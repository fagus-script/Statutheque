# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Calcul de l'enjeu de chaque taxon d'après ses statuts (modèle).

Avec les lignes d'origine, les synonymes et la classification de chaque taxon ayant au
moins un statut dans la région sont lus dans TAXREF (une ou deux requêtes par taxon),
puis determiner_enjeu_et_detail en déduit l'enjeu (colonne « Enjeux ») et le niveau
proposé par chaque statut (colonne « Détail de l'enjeu »). calcul_enjeux rattache ensuite
les résultats aux lignes d'origine du fichier ; sans barème (pas de règles pour le lieu
choisi, ou pas de fichier de barème : bareme.py), il les y rattache sans calculer d'enjeu.

Sans les lignes d'origine (tableau condensé, une ligne par taxon), les synonymes sont
inutiles : enjeux_par_taxon lit seulement la classification, par lots de fiches.

Les taxons sans statut reçoivent leur CD_REF à jour et leurs noms : sur leurs lignes
d'origine (completer_sans_statut) ou, sans les lignes d'origine, à la fin du tableau
condensé (ajouter_taxons_sans_statut). Leur enjeu reste vide.
"""

import pandas as pd

from modele.avancement import Avancement
from modele.bareme import A_DETERMINER, Bareme
from modele.taxref import (
    charger_fiches_taxons,
    charger_url_avec_nouveaux_essais,
    identite_taxon,
    normaliser_identifiant_taxref,
)

# Colonne qui donne, à côté de l'enjeu, le niveau proposé par chaque statut.
COLONNE_DETAIL = "Détail de l'enjeu"
COLONNES_ENJEU = ["Enjeux", COLONNE_DETAIL]
# Sépare les statuts dans le détail. Pas « ; », qui sépare déjà les saisons ou les
# départements dans une case de liste rouge régionale.
SEPARATEUR_DETAIL = " | "
DETAIL_SANS_GROUPE = "Aucun groupe du barème ne reconnaît ce taxon"
DETAIL_SANS_STATUT = "Aucun statut pris en compte par le barème"


class Enjeu:
    """Niveaux d'enjeu proposés par les statuts d'un taxon, et enjeu qui en résulte.

    Chaque statut examiné propose un niveau (méthodes ajouter_niveau…) ; nom_du_niveau
    donne l'enjeu et detail le niveau proposé par chaque statut. Une case de liste rouge à
    plusieurs catégories ne propose qu'un niveau possible, dit ambigu. Une règle avec
    fourchette propose son minimum ; son maximum n'est écrit que dans le détail.

    Attributs :
        ligne : la ligne du tableau des statuts du taxon.
        niveaux_enjeu : le numéro de chaque niveau, de 0 (« À déterminer ») au plus haut
            (Bareme.niveaux).
        noms_par_niveau : le nom de chaque numéro de niveau.
        niveaux : les niveaux certains proposés, à partir de 0.
        niveaux_ambigus : le plus haut niveau possible de chaque case de liste rouge à
            plusieurs catégories ; None si l'une d'elles n'est pas dans le barème.
        bareme : le niveau de chaque catégorie de liste rouge (« VU »…).
        details : pour chaque statut examiné qui a donné un résultat, le niveau qui sert à
            le classer dans le détail, et son texte.
    """

    def __init__(
        self, ligne: pd.Series, niveaux_enjeu: dict[str, int], bareme: dict[str, int]
    ) -> None:
        """Prépare le calcul pour un taxon.

        Paramètres :
            ligne, niveaux_enjeu, bareme : voir les attributs de la classe.
        """
        self.ligne: pd.Series = ligne
        self.niveaux_enjeu: dict[str, int] = niveaux_enjeu
        self.noms_par_niveau: dict[int, str] = {
            niveau: nom for nom, niveau in niveaux_enjeu.items()
        }
        self.niveaux: list[int] = [niveaux_enjeu[A_DETERMINER]]
        self.niveaux_ambigus: list[int | None] = []
        self.bareme: dict[str, int] = bareme
        self.details: list[tuple[int, str]] = []

    def ajouter_niveau(self, niveau: int) -> None:
        """Ajoute un niveau certain."""
        self.niveaux.append(niveau)

    def nom_du_niveau(self) -> str:
        """Renvoie le nom de l'enjeu qui résulte des niveaux proposés.

        Renvoie :
            Le nom du plus haut niveau certain ; « À déterminer » si aucun niveau n'a été
            proposé, si un niveau ambigu pourrait le dépasser, ou si une case ambiguë
            contient une catégorie absente du barème.
        """
        niveau_certain = max(self.niveaux)

        for niveau_ambigu in self.niveaux_ambigus:
            if niveau_ambigu is None or niveau_ambigu > niveau_certain:
                return A_DETERMINER

        return self.noms_par_niveau[niveau_certain]

    def fourchette(self, niveau: int, niveau_maximal: int | None) -> str:
        """Renvoie le nom du niveau, ou la fourchette s'il y a un niveau maximal.

        Les noms de la fourchette sont entre guillemets : un nom peut lui-même contenir
        « à » (de « Bas à moyen » à « Haut »).
        """
        minimum = self.noms_par_niveau[niveau]
        if niveau_maximal is None:
            return minimum
        return f"de « {minimum} » à « {self.noms_par_niveau[niveau_maximal]} »"

    def detail(self) -> str:
        """Renvoie le niveau proposé par chaque statut examiné, pour la colonne du détail.

        Les statuts vont du plus haut niveau au plus bas : le premier donne l'enjeu, sauf
        si celui-ci est « À déterminer ». À niveau égal, ils restent dans l'ordre des
        règles du barème. Une case de liste rouge à plusieurs catégories est classée
        d'après la plus haute, une catégorie absente du barème en dernier.
        """
        if not self.details:
            return DETAIL_SANS_STATUT
        # sorted garde l'ordre des éléments égaux, même avec reverse=True.
        classes = sorted(self.details, key=lambda element: element[0], reverse=True)
        return SEPARATEUR_DETAIL.join(texte for _, texte in classes)

    def ajouter_niveau_selon_codes(self, colonne: str) -> None:
        """Propose le niveau du barème pour la catégorie de liste rouge d'une colonne.

        Une seule catégorie propose son niveau, si elle est dans le barème. Plusieurs
        catégories (séparées par « ; ») proposent un niveau ambigu : le plus haut d'entre
        eux, ou None si l'une n'est pas dans le barème. Une catégorie précédée d'une
        saison ou d'un département (« hivernants : NA », « Cher : LC » :
        tableau_statuts.formater_listes_rouges_regionales) est lue après le dernier « : ».
        Dans tous les cas, la case et ce qu'elle propose sont écrits dans le détail.

        Paramètres :
            colonne : le nom de la colonne de liste rouge (« Liste rouge régionale »…).
        """
        valeur = self.ligne.get(colonne)
        if not isinstance(valeur, str):
            return

        codes = {code.rsplit(":", 1)[-1].strip() for code in valeur.split(";") if code.strip()}
        codes.discard("")
        if not codes:
            return

        debut = f"{colonne} ({valeur.strip()})"
        absents = sorted(code for code in codes if code not in self.bareme)
        if absents:
            if len(codes) > 1:
                # Une catégorie non classée empêche de borner l'ambiguïté.
                self.niveaux_ambigus.append(None)
            accord = "absent" if len(absents) == 1 else "absents"
            self.details.append(
                (0, f"{debut} : pas de niveau, {', '.join(absents)} {accord} du barème")
            )
            return

        niveaux = sorted({self.bareme[code] for code in codes})
        if len(codes) > 1:
            self.niveaux_ambigus.append(niveaux[-1])
            noms = [self.noms_par_niveau[niveau] for niveau in niveaux]
            if len(noms) > 1:
                texte = f"{', '.join(noms[:-1])} ou {noms[-1]} selon la catégorie"
            else:
                texte = noms[0]
            self.details.append((niveaux[-1], f"{debut} : {texte}"))
            return

        self.ajouter_niveau(niveaux[0])
        self.details.append((niveaux[0], f"{debut} : {self.noms_par_niveau[niveaux[0]]}"))

    def ajouter_niveau_selon_annexe(
        self, colonne: str, annexes: list[str], niveau: int, niveau_maximal: int | None = None
    ) -> None:
        """Propose un niveau si la colonne cite l'une des annexes ou l'un des articles.

        Le préfixe géographique (« Ain : Article 3 ») est ignoré, et une subdivision
        (« Annexe II/1 ») vaut son annexe (« Annexe II »). Le détail cite les annexes ou
        articles du barème trouvés dans la colonne.

        Paramètres :
            colonne : le nom de la colonne (directive ou protection).
            annexes : les annexes ou articles recherchés (« Annexe II », « Article 3 »…).
            niveau : le niveau proposé si l'un d'eux est cité ; le minimum de la fourchette
                s'il y a un niveau maximal.
            niveau_maximal : le haut de la fourchette, écrit seulement dans le détail ;
                None sans fourchette.
        """
        texte = self.ligne.get(colonne)
        if not isinstance(texte, str):
            return

        # Sépare les références et retire leur éventuel préfixe géographique.
        references = {element.rsplit(":", 1)[-1].strip() for element in texte.split(";")}

        # Une subdivision numérique satisfait aussi le critère de son annexe.
        for reference in list(references):
            annexe, separateur, subdivision = reference.partition("/")
            if annexe.startswith("Annexe ") and separateur and subdivision.isdecimal():
                references.add(annexe)

        citees = [annexe for annexe in annexes if annexe in references]
        if citees:
            self.ajouter_niveau(niveau)
            niveaux = self.fourchette(niveau, niveau_maximal)
            self.details.append((niveau, f"{colonne} ({', '.join(citees)}) : {niveaux}"))

    def statut_renseigne(self, colonne: str) -> bool:
        """Vrai si la colonne contient une valeur, autre qu'un texte vide.

        Paramètres :
            colonne : le nom de la colonne.
        """
        valeur = self.ligne.get(colonne)

        if pd.isna(valeur):
            return False

        if isinstance(valeur, str):
            return bool(valeur.strip())

        return True

    def ajouter_niveau_si_un_renseigne(
        self, colonnes: list[str], niveau: int, niveau_maximal: int | None = None
    ) -> None:
        """Propose un niveau si au moins une des colonnes est renseignée.

        Le détail cite les colonnes renseignées.

        Paramètres :
            colonnes : les noms des colonnes de statut.
            niveau : le niveau proposé ; le minimum de la fourchette s'il y a un niveau
                maximal.
            niveau_maximal : le haut de la fourchette, écrit seulement dans le détail ;
                None sans fourchette.
        """
        renseignees = [colonne for colonne in colonnes if self.statut_renseigne(colonne)]
        if renseignees:
            self.ajouter_niveau(niveau)
            self.details.append(
                (niveau, f"{', '.join(renseignees)} : {self.fourchette(niveau, niveau_maximal)}")
            )


# Rubriques de la fiche TAXREF qui donnent la classification d'un taxon, avec le nom de la
# colonne que lit determiner_enjeu.
CHAMPS_CLASSIFICATION = {
    "regne": "kingdomName",
    "ordre": "orderName",
    "classe": "className",
    "groupe": "vernacularGroup2",
}


def synonymes_et_classification(cd_ref: int | str) -> tuple[list[str], str, str, str, str]:
    """Lit dans TAXREF les synonymes et la classification d'un taxon.

    La classification vient de la première fiche de la liste des synonymes, ou de la
    fiche du taxon s'il n'a pas de synonyme.

    Paramètres :
        cd_ref : le CD_REF du taxon.

    Renvoie :
        Les identifiants du taxon et de ses synonymes (textes, sans ordre), puis son
        règne, son ordre, sa classe et son groupe vernaculaire (vernacularGroup2). Une
        rubrique absente de TAXREF vaut NaN, la valeur manquante de pandas.

    Lève :
        ValueError : TAXREF a renvoyé une réponse vide.
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée.
    """
    url_synonymes = f"https://taxref.mnhn.fr/api/taxa/{cd_ref}/synonyms"
    url_fiche = f"https://taxref.mnhn.fr/api/taxa/{cd_ref}"

    contenu = charger_url_avec_nouveaux_essais(url_synonymes)

    if not contenu:
        raise ValueError(f"Le JSON retourné est vide pour cd_ref={cd_ref}")
    if "_embedded" not in contenu:
        taxons = charger_url_avec_nouveaux_essais(url_fiche)
    else:
        taxons = contenu["_embedded"]["taxa"]

        # Sans synonyme, récupérer la classification sur la fiche du taxon.
        if taxons == []:
            taxons = charger_url_avec_nouveaux_essais(url_fiche)

    tableau_taxons = pd.json_normalize(taxons, sep="_")

    # Le CD_REF et ses synonymes, sans doublon.
    synonymes = list(set([str(cd_ref)] + tableau_taxons["id"].astype(str).to_list()))
    # Une rubrique absente reste manquante ; les autres restent utilisables.
    classification = tableau_taxons.reindex(columns=list(CHAMPS_CLASSIFICATION.values())).iloc[0]
    regne = classification["kingdomName"]
    ordre = classification["orderName"]
    classe = classification["className"]
    groupe = classification["vernacularGroup2"]

    return synonymes, regne, ordre, classe, groupe


def determiner_enjeu_et_detail(ligne: pd.Series, bareme: Bareme) -> tuple[str, str]:
    """Détermine l'enjeu d'un taxon d'après ses statuts et son groupe taxonomique.

    Le premier groupe du barème qui reconnaît le taxon (règne, classe, groupe vernaculaire
    ou ordre) donne le niveau des catégories de liste rouge et les autres statuts à
    examiner, chacun avec le niveau qu'il propose (le minimum, pour une règle avec
    fourchette). L'enjeu est le plus élevé des niveaux proposés. Une case de liste rouge à
    plusieurs catégories rend l'enjeu « À déterminer » si l'une d'elles n'est pas dans le
    barème, ou si la plus élevée dépasse le niveau retenu.

    Paramètres :
        ligne : une ligne du tableau des statuts, complétée par les colonnes regne,
            ordre, classe et groupe (synonymes_et_classification).
        bareme : le barème des enjeux (bareme.lire_bareme).

    Renvoie :
        Le nom du niveau, « À déterminer » si aucun statut ne propose de niveau ou si le
        groupe n'est pas reconnu ; puis le détail : le niveau proposé par chaque statut
        (Enjeu.detail), ou la raison d'un enjeu « À déterminer » sans statut examiné.
    """
    for groupe in bareme.groupes:
        valeur = ligne.get(groupe.champ)
        if isinstance(valeur, str) and valeur in groupe.valeurs:
            enjeu = Enjeu(ligne, bareme.niveaux, groupe.niveaux_listes_rouges)
            for colonne in groupe.colonnes_listes_rouges:
                enjeu.ajouter_niveau_selon_codes(colonne)
            for colonne, textes, niveau, niveau_maximal in groupe.annexes_ou_articles:
                enjeu.ajouter_niveau_selon_annexe(colonne, textes, niveau, niveau_maximal)
            for colonnes, niveau, niveau_maximal in groupe.colonnes_renseignees:
                enjeu.ajouter_niveau_si_un_renseigne(colonnes, niveau, niveau_maximal)
            return enjeu.nom_du_niveau(), enjeu.detail()

    # Sans groupe reconnu, aucun barème n'est appliqué.
    return A_DETERMINER, DETAIL_SANS_GROUPE


def determiner_enjeu(ligne: pd.Series, bareme: Bareme) -> str:
    """Renvoie l'enjeu seul, sans son détail (voir determiner_enjeu_et_detail)."""
    return determiner_enjeu_et_detail(ligne, bareme)[0]


def enjeux_et_details(tableau: pd.DataFrame, bareme: Bareme) -> pd.DataFrame:
    """Calcule l'enjeu et son détail pour chaque ligne du tableau.

    Paramètres :
        tableau : les statuts, une ligne par taxon, complétés par les colonnes regne,
            ordre, classe et groupe.
        bareme : le barème des enjeux.

    Renvoie :
        Les colonnes « Enjeux » et « Détail de l'enjeu » (COLONNES_ENJEU), avec l'index
        du tableau.
    """
    resultats = [determiner_enjeu_et_detail(ligne, bareme) for _, ligne in tableau.iterrows()]
    return pd.DataFrame(resultats, index=tableau.index, columns=COLONNES_ENJEU, dtype=object)


def rechercher_par_cd_nom(
    cd_nom: str,
    tableau: pd.DataFrame,
) -> pd.DataFrame:
    """Retrouve la ligne du taxon dont l'identifiant d'entrée est le CD_REF ou un synonyme.

    Paramètres :
        cd_nom : l'identifiant d'entrée (CD_NOM ou CD_REF).
        tableau : les statuts et l'enjeu de chaque taxon, avec la liste de ses synonymes
            (colonne synonymes).

    Renvoie :
        La ligne trouvée, ou aucune, avec l'identifiant d'entrée dans la colonne
        _identifiant_entree.

    Lève :
        ValueError : plusieurs taxons correspondent à l'identifiant.
    """
    cd_nom = normaliser_identifiant_taxref(cd_nom)

    lignes = tableau[tableau["synonymes"].apply(lambda synonymes: cd_nom in map(str, synonymes))]

    if len(lignes) > 1:
        raise ValueError(
            f"Plusieurs résultats correspondent à l'identifiant TAXREF {cd_nom}. "
            "Le rattachement ne peut pas être choisi automatiquement."
        )

    # Conserve le CD_REF dans taxon_referenceId.
    # Ajoute séparément l'identifiant utilisé pour retrouver la ligne d'entrée.
    return lignes.assign(_identifiant_entree=cd_nom)


def enjeux_par_identifiant(
    identifiants_entree: pd.Series,
    tableau: pd.DataFrame,
    progression: Avancement | None = None,
    bareme: Bareme | None = None,
) -> pd.DataFrame:
    """Calcule l'enjeu de chaque taxon et le relie aux identifiants d'entrée distincts.

    Paramètres :
        identifiants_entree : la colonne d'entrée ; les valeurs du fichier ne sont pas
            modifiées.
        tableau : les statuts, une ligne par taxon (construire_tableau_statuts).
        progression : reçoit l'avancement en pourcentage, par sa méthode emit, après
            chaque taxon ; facultatif.
        bareme : le barème des enjeux ; None pour relier les statuts aux identifiants
            sans calculer d'enjeu : pas de colonnes « Enjeux » et « Détail de l'enjeu ».

    Renvoie :
        Une ligne par identifiant d'entrée retrouvé : statuts, enjeu et son détail
        (colonnes « Enjeux » et « Détail de l'enjeu », sauf sans barème) et identifiant
        d'entrée (colonne _identifiant_entree).

    Lève :
        ValueError : un identifiant correspond à plusieurs taxons, ou TAXREF a renvoyé
            une réponse vide.
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée.
    """
    # Normalise les identifiants sans modifier les valeurs du fichier d'entrée.
    identifiants = (
        identifiants_entree.dropna().map(normaliser_identifiant_taxref).drop_duplicates()
    )

    tableau = tableau.copy()

    # Cette colonne reste toujours le CD_REF fourni par TAXREF.
    tableau["taxon_referenceId"] = tableau["taxon_referenceId"].map(normaliser_identifiant_taxref)

    # Conserve une structure exploitable même sans correspondance à chercher.
    if identifiants.empty or tableau.empty:
        vide = tableau.iloc[:0]
        if bareme is not None:
            vide = vide.assign(**{nom: pd.Series(dtype="object") for nom in COLONNES_ENJEU})
        return vide.assign(_identifiant_entree=pd.Series(dtype="object"))

    # Récupère les synonymes et la classification à partir du CD_REF : une ou deux
    # requêtes TAXREF par taxon, l'essentiel de la durée du calcul des enjeux.
    colonnes_taxonomie = ["synonymes", "regne", "ordre", "classe", "groupe"]
    taxonomies = []
    for numero, cd_ref in enumerate(tableau["taxon_referenceId"], start=1):
        taxonomies.append(synonymes_et_classification(cd_ref))
        if progression is not None:
            progression.emit(100 * numero / len(tableau))
    tableau[colonnes_taxonomie] = pd.DataFrame(
        taxonomies, index=tableau.index, columns=colonnes_taxonomie
    )

    # Sans barème, les synonymes servent seulement à retrouver les lignes d'origine.
    if bareme is not None:
        tableau[COLONNES_ENJEU] = enjeux_et_details(tableau, bareme)
    tableau = tableau.drop(columns=["regne", "ordre", "classe", "groupe"])

    # Utilise réellement les identifiants normalisés.
    lignes_par_identifiant = [
        rechercher_par_cd_nom(identifiant, tableau) for identifiant in identifiants
    ]

    resultat = pd.concat(lignes_par_identifiant, ignore_index=True)
    return resultat.drop(columns=["synonymes"])


def enjeux_par_taxon(tableau: pd.DataFrame, bareme: Bareme) -> pd.DataFrame:
    """Ajoute l'enjeu de chaque taxon au tableau à une ligne par taxon.

    Sert sans les lignes d'origine (tableau condensé) : les synonymes, qui relient les
    statuts aux lignes d'origine, y sont inutiles. Seule la classification de chaque taxon
    est lue dans sa fiche TAXREF, par lots (charger_fiches_taxons) : une requête pour 100
    taxons, au lieu d'une ou deux par taxon (synonymes_et_classification). Il n'y a donc
    pas de limite de 500 taxons. Le 16/12/2026, les deux façons de lire la classification
    donnaient le même résultat pour 23 taxons de groupes variés, dont des reptiles et un
    champignon sans classe dans TAXREF.

    Paramètres :
        tableau : les statuts, une ligne par taxon ayant au moins un statut
            (construire_tableau_statuts) ; ce tableau n'est pas modifié.
        bareme : les règles du barème pour le lieu choisi (Bareme.pour_le_lieu).

    Renvoie :
        Une copie du tableau, avec les colonnes « Enjeux » et « Détail de l'enjeu » en
        dernier.

    Lève :
        ValueError, ErreurTaxref, TraitementAnnule : voir charger_fiches_taxons.
    """
    tableau = tableau.copy()
    if tableau.empty:
        for nom in COLONNES_ENJEU:
            tableau[nom] = pd.Series(dtype="object")
        return tableau

    fiches = charger_fiches_taxons(tableau["taxon_referenceId"])
    cles = tableau["taxon_referenceId"].map(normaliser_identifiant_taxref)
    # Une rubrique absente de la fiche reste manquante (None) : le taxon n'est alors pas
    # reconnu par les groupes du barème qui reposent sur elle.
    classification = pd.DataFrame(
        [
            {colonne: fiches[cle].get(champ) for colonne, champ in CHAMPS_CLASSIFICATION.items()}
            for cle in cles
        ],
        index=tableau.index,
    )
    tableau[COLONNES_ENJEU] = enjeux_et_details(
        pd.concat([tableau, classification], axis=1), bareme
    )
    return tableau


# Colonnes remplies d'après la fiche TAXREF pour un identifiant sans statut
# (mêmes noms que les colonnes créées par construire_tableau_statuts).
COLONNES_IDENTITE = {
    "taxon_referenceId": "cd_ref",
    "Nom scientifique": "nom",
    "Nom vernaculaire": "nom_vernaculaire",
}


def completer_sans_statut(donnees_reunies: pd.DataFrame, cle_jointure: str) -> pd.DataFrame:
    """Complète les lignes des identifiants qui n'ont aucun statut retenu.

    Sans ce complément, leurs colonnes de résultat resteraient entièrement vides. La fiche
    TAXREF de l'identifiant donne au moins le CD_REF à jour (celui du taxon de référence
    pour un synonyme) et les noms ; les colonnes de statut et l'enjeu restent vides.

    Paramètres :
        donnees_reunies : les lignes d'origine réunies aux statuts ; ce tableau n'est pas
            modifié.
        cle_jointure : le nom de la colonne des identifiants d'entrée normalisés.

    Renvoie :
        Une copie complétée du tableau ; le tableau reçu lui-même s'il n'y a rien à
        compléter.

    Lève :
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée pendant la lecture des fiches.
    """
    sans_statut = (
        donnees_reunies["taxon_referenceId"].isna() & donnees_reunies[cle_jointure].notna()
    )
    if not sans_statut.any():
        return donnees_reunies

    identifiants = donnees_reunies.loc[sans_statut, cle_jointure]
    identites = {
        identifiant: identite_taxon(identifiant, fiche)
        for identifiant, fiche in charger_fiches_taxons(identifiants).items()
    }

    donnees_reunies = donnees_reunies.copy()
    for colonne, champ in COLONNES_IDENTITE.items():
        # Type « objet » : la colonne peut ne contenir que des valeurs manquantes.
        donnees_reunies[colonne] = donnees_reunies[colonne].astype(object)
        # map appelle la fonction tout de suite, pendant ce tour de boucle : champ a donc
        # la bonne valeur (B023 est une fausse alerte ici).
        donnees_reunies.loc[sans_statut, colonne] = identifiants.map(
            lambda identifiant: identites[identifiant][champ]  # noqa: B023
        )
    return donnees_reunies


def ajouter_taxons_sans_statut(tableau: pd.DataFrame, identifiants: pd.Series) -> pd.DataFrame:
    """Ajoute au tableau condensé une ligne par taxon du fichier qui n'a aucun statut.

    Tableau condensé : une ligne par taxon, sans les lignes d'origine. Les nouvelles lignes
    suivent les taxons ayant au moins un statut dans la région, dans l'ordre du fichier,
    avec leur CD_REF à jour et leurs noms ; leurs colonnes de statut restent vides. Un
    CD_NOM synonyme d'un taxon déjà présent n'ajoute pas de ligne.

    Paramètres :
        tableau : les statuts, une ligne par taxon (construire_tableau_statuts).
        identifiants : la colonne d'entrée (CD_REF ou CD_NOM).

    Renvoie :
        Le tableau complété ; le tableau reçu lui-même s'il n'y a rien à ajouter.

    Lève :
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée pendant la lecture des fiches.
    """
    presents = set(tableau["taxon_referenceId"].map(normaliser_identifiant_taxref))
    identifiants = identifiants.dropna().map(normaliser_identifiant_taxref).drop_duplicates()
    # Un CD_REF déjà présent a un statut : seuls les autres identifiants sont lus dans TAXREF.
    a_lire = identifiants[~identifiants.isin(presents)]
    if a_lire.empty:
        return tableau
    fiches = charger_fiches_taxons(a_lire)

    nouvelles = []
    for identifiant in a_lire:
        identite = identite_taxon(identifiant, fiches[identifiant])
        if identite["cd_ref"] in presents:
            continue  # synonyme d'un taxon déjà présent, ou CD_REF déjà ajouté
        presents.add(identite["cd_ref"])
        nouvelles.append(
            {colonne: identite[champ] for colonne, champ in COLONNES_IDENTITE.items()}
        )
    if not nouvelles:
        return tableau
    # Type « objet » : une colonne de statut vide ne doit pas changer le type de la colonne.
    sans_statut = pd.DataFrame(nouvelles, columns=tableau.columns, dtype=object)
    return pd.concat([tableau.astype(object), sans_statut], ignore_index=True)


def calcul_enjeux(
    tableau: pd.DataFrame,
    donnees: pd.DataFrame,
    colonne: str,
    progression: Avancement | None = None,
    bareme: Bareme | None = None,
) -> pd.DataFrame:
    """Rattache les résultats aux lignes d'origine, sans les multiplier.

    Les identifiants sans statut reçoivent au moins leur CD_REF à jour et leurs noms.

    Paramètres :
        tableau : les statuts, une ligne par taxon.
        donnees : les lignes du fichier d'entrée.
        colonne : le nom de la colonne des identifiants TAXREF.
        progression : reçoit l'avancement en pourcentage, taxon par taxon (voir
            enjeux_par_identifiant) ; facultatif.
        bareme : le barème des enjeux ; None pour garder les lignes d'origine sans
            calculer d'enjeu : pas de colonnes « Enjeux » et « Détail de l'enjeu ».

    Renvoie :
        Les lignes d'origine, complétées par les statuts et, avec un barème, l'enjeu de
        chaque taxon et son détail.

    Lève :
        ValueError, ErreurTaxref, TraitementAnnule : voir enjeux_par_identifiant.
    """
    correspondances = enjeux_par_identifiant(
        identifiants_entree=donnees[colonne],
        tableau=tableau,
        progression=progression,
        bareme=bareme,
    )

    # Choisit un nom temporaire qui n'écrase aucune colonne existante.
    cle_jointure = "_identifiant_taxref_jointure"
    while cle_jointure in donnees.columns or cle_jointure in correspondances.columns:
        cle_jointure += "_"

    donnees = donnees.copy()

    # Les valeurs d'origine restent intactes dans la colonne choisie (colonne).
    donnees[cle_jointure] = donnees[colonne].map(
        lambda valeur: None if pd.isna(valeur) else normaliser_identifiant_taxref(valeur)
    )

    correspondances = correspondances.rename(columns={"_identifiant_entree": cle_jointure})

    # Une seule réunion : chaque ligne d'entrée a au plus une correspondance.
    donnees_reunies = pd.merge(
        donnees,
        correspondances,
        on=cle_jointure,
        how="left",
        sort=False,
        validate="many_to_one",
    )
    donnees_reunies = completer_sans_statut(donnees_reunies, cle_jointure)

    # La clé technique n'apparaît pas dans le résultat exporté.
    return donnees_reunies.drop(columns=[cle_jointure])


def version_taxref_actuelle() -> int:
    """Renvoie le numéro de la version actuelle de TAXREF, lu dans son API.

    Lève :
        ErreurTaxref : TAXREF n'a pas répondu correctement, même après de nouveaux
            essais.
        TraitementAnnule : l'annulation a été demandée.
    """
    url = "https://taxref.mnhn.fr/api/taxrefVersions/current"

    contenu = charger_url_avec_nouveaux_essais(url)

    version = contenu["id"]
    return version
