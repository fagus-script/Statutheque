# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Traitement en arrière-plan : enchaîne les étapes du modèle (contrôleur).

ParametresTraitement réunit les choix de l'utilisateur, demandés avant le traitement
(deroulement.demander_parametres). TraitementEnArrierePlan les reçoit et enchaîne, dans
un fil d'exécution séparé, la recherche des noms, la lecture des statuts dans TAXREF, le
tri par région ou territoire d'outre-mer, les enjeux (si le barème a des règles pour ce
lieu, avec ou sans les lignes d'origine) et l'enregistrement du fichier Excel, pendant
que la fenêtre « Traitement en cours » reste active.

Ce fichier n'ouvre aucune fenêtre : d'après la documentation de Qt, les fenêtres ne
fonctionnent que dans le fil principal (vérifié par tests/test_architecture.py).
"""

import logging
from dataclasses import dataclass
from datetime import date
from typing import ClassVar

import pandas as pd
from PyQt5.QtCore import QThread, pyqtSignal

from modele.annulation import annulation_demandee, verifier_annulation
from modele.avancement import Avancement
from modele.bareme import Bareme
from modele.correspondance_noms import (
    TYPE_NOMS_SCIENTIFIQUES,
    TYPE_NOMS_VERNACULAIRES,
    rattacher_noms,
)
from modele.enjeux import (
    ajouter_taxons_sans_statut,
    calcul_enjeux,
    enjeux_par_taxon,
    version_taxref_actuelle,
)
from modele.fichiers import enregistrer_excel, feuille_informations
from modele.identifiants import rattacher_identifiants
from modele.listes_recentes import ajouter_classe_des_taxons, garder_listes_recentes
from modele.tableau_statuts import (
    construire_tableau_statuts,
    filtrer_par_region,
    types_hors_liste,
)
from modele.taxons_supra_specifiques import (
    marquer_enjeux_a_determiner,
    reperer_taxons_supra_specifiques,
)
from modele.taxref import charger_statuts
from modele.territoires_outre_mer import TERRITOIRES_OUTRE_MER, TYPES_TELECHARGES_OUTRE_MER
from modele.textes import quantite
from modele.types_statuts import TYPES_STATUTS, TypeStatut
from vue.fenetres import FenetreAttente

# Messages du terminal : leur affichage est réglé au lancement (main.configurer_terminal).
journal = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParametresTraitement:
    """Choix de l'utilisateur, demandés avant le traitement (demander_parametres).

    frozen=True : un choix ne peut pas être modifié par erreur pendant le traitement.

    Attributs :
        donnees : la colonne des taxons et les colonnes à recopier du fichier d'entrée.
        colonne : le nom de la colonne des taxons.
        type_entree : son contenu (identifiants TAXREF, noms scientifiques ou vernaculaires).
        region : la région ou le territoire d'outre-mer de l'étude.
        avec_lignes_origine : vrai si la case « Garder les lignes d'origine » est cochée ;
            faux pour une ligne par taxon. Les enjeux ne dépendent pas de ce choix : ils
            sont calculés dans les deux cas si le barème a des règles pour le lieu choisi.
        bareme : le barème des enjeux, avec les règles de tous les lieux ; None sans
            fichier de barème (bareme.lire_bareme).
        chemin_sortie : le fichier Excel de résultats.
    """

    donnees: pd.DataFrame
    colonne: str
    type_entree: str
    region: str
    avec_lignes_origine: bool
    bareme: Bareme | None
    chemin_sortie: str


class TraitementEnArrierePlan(QThread):
    """Traitement complet, exécuté dans un fil séparé pendant que la fenêtre reste active.

    Attributs :
        progression : signal Qt vers « Traitement en cours » : pourcentage de l'ensemble
            du traitement et texte du temps restant estimé (avancement.py).
        etape : signal Qt vers « Traitement en cours » : nom de l'étape en cours.
        types_statuts : les types de statuts recherchés pour une région de métropole
            (TYPES_STATUTS).
        types_statuts_outre_mer : les types téléchargés pour un territoire d'outre-mer
            (territoires_outre_mer.TYPES_TELECHARGES_OUTRE_MER) ; seule la liste fixe du
            territoire est affichée.
        mots_cles : les mots qui séparent des catégories de la liste rouge nationale
            (tableau_statuts.tri_oiseaux).
        erreur_traitement : l'erreur qui a arrêté le traitement ; None sinon.
        avertissement_traitement : les réserves à afficher dans la fenêtre de fin ; None
            s'il n'y en a pas.
        remarque_traitement : une information pour la fenêtre de fin, qui n'est pas une
            réserve (lignes d'origine demandées mais non gardées) ; None sinon.
        annule : vrai si l'utilisateur a annulé pendant le traitement.
        enregistrement_commence : vrai dès que l'écriture du fichier Excel commence.
        donnees, colonne_choisie, type_entree, region, avec_lignes_origine, chemin_sortie :
            les choix de l'utilisateur (ParametresTraitement, où colonne_choisie s'appelle
            colonne).
        territoire : le territoire d'outre-mer choisi (TERRITOIRES_OUTRE_MER) ; None pour
            une région de métropole.
        designation_lieu : « la région » ou « le territoire », pour les messages.
        bareme : les règles du barème pour le lieu choisi (Bareme.pour_le_lieu) ; None si
            le barème n'en a pas pour ce lieu, ou sans fichier de barème : les enjeux ne
            sont pas calculés.
        fenetre_attente : la fenêtre « Traitement en cours ».
        avancement : le calcul de l'avancement et du temps restant, créé au début
            d'executer_traitement.
    """

    progression = pyqtSignal(float, str)
    etape = pyqtSignal(str)

    types_statuts = TYPES_STATUTS
    # Outre-mer, les types téléchargés qui ne sont pas dans la liste fixe du territoire sont
    # signalés (filet de sécurité, types_hors_liste).
    types_statuts_outre_mer: ClassVar[list[TypeStatut]] = list(TYPES_TELECHARGES_OUTRE_MER)

    mots_cles: ClassVar[list[str]] = ["Hivernant", "Nicheur", "Visiteur"]

    def __init__(self, parametres: ParametresTraitement, fenetre_attente: FenetreAttente) -> None:
        """Prépare le traitement et relie ses signaux à la fenêtre « Traitement en cours ».

        Une éventuelle demande d'annulation restée d'un traitement précédent est effacée.

        Paramètres :
            parametres : les choix de l'utilisateur, recopiés dans les attributs.
            fenetre_attente : voir les attributs de la classe.
        """
        super().__init__()

        self.erreur_traitement: Exception | None = None
        self.avertissement_traitement: str | None = None
        # Information pour la fenêtre de fin, qui n'est pas une réserve : lignes d'origine
        # demandées mais non gardées, au-delà de 500 taxons ayant un statut.
        self.remarque_traitement: str | None = None
        # Vrai si l'utilisateur a annulé pendant le traitement (« Annuler », croix ou Échap
        # de « Traitement en cours »).
        self.annule = False
        # Vrai dès que l'écriture du fichier Excel commence : une annulation n'arrête plus
        # le traitement, le fichier est enregistré en entier, ce que dit la fenêtre
        # « Traitement annulé ».
        self.enregistrement_commence = False

        # Choix de l'utilisateur, demandés avant le traitement (demander_parametres).
        self.donnees = parametres.donnees
        self.colonne_choisie = parametres.colonne
        self.type_entree = parametres.type_entree
        self.region = parametres.region
        self.avec_lignes_origine = parametres.avec_lignes_origine
        self.chemin_sortie = parametres.chemin_sortie

        # Territoire d'outre-mer choisi ; None pour une ancienne région de métropole. Le
        # lieu est désigné ainsi dans les messages (« pour la région Rhône-Alpes »).
        self.territoire = TERRITOIRES_OUTRE_MER.get(self.region)
        self.designation_lieu = "la région" if self.territoire is None else "le territoire"

        # Seules les règles du lieu choisi : celles de la métropole, ou celles du territoire
        # (rubrique « outre_mer » du barème). Un lieu sans règles n'a pas d'enjeux.
        self.bareme = (
            parametres.bareme.pour_le_lieu(self.region) if parametres.bareme is not None else None
        )

        self.fenetre_attente = fenetre_attente

        # Aucune annulation en attente au début du traitement (annulation.annulation_demandee).
        annulation_demandee.clear()

        self.progression.connect(self.fenetre_attente.afficher_avancement)
        self.etape.connect(self.fenetre_attente.afficher_etape)

        self.fenetre_attente.demande_annulation.connect(self.annuler)

    def run(self) -> None:
        """Exécute le traitement dans le fil séparé ; Qt l'appelle après start.

        Une erreur n'est pas levée mais gardée dans erreur_traitement : la fenêtre de fin,
        affichée dans le fil principal, l'explique.
        """
        self.erreur_traitement = None
        self.avertissement_traitement = None
        self.remarque_traitement = None

        try:
            self.executer_traitement()
        # Toute erreur est gardée pour le contrôleur, qui l'affiche à la fin.
        except Exception as erreur:  # noqa: BLE001
            self.erreur_traitement = erreur

    def executer_traitement(self) -> None:
        """Enchaîne le téléchargement, les filtres et l'export.

        Étapes : rattachement des noms ou des identifiants à leur CD_REF, lecture des
        statuts dans TAXREF, repérage des taxons supra-spécifiques, tri par région ou
        territoire (en métropole, avec le choix de la liste rouge régionale ou ZNIEFF la
        plus récente), puis lignes d'origine gardées (500 taxons ayant un statut au plus) ou
        tableau condensé (une ligne par taxon), avec les enjeux dans les deux cas si un
        barème s'applique, et enregistrement du fichier Excel. Outre-mer, seule la liste
        fixe des types du territoire est affichée, sans séparer les saisons de la liste
        rouge nationale. Les réserves sont gardées dans avertissement_traitement.

        Lève :
            TraitementAnnule : l'annulation a été demandée avant l'enregistrement.
            Exception : toute autre erreur du modèle (TAXREF, données, écriture du
                fichier), gardée par run.
        """
        jour = date.today()  # jour de la recherche, écrit dans la feuille « Informations »
        donnees, colonne = self.donnees, self.colonne_choisie
        avec_noms = self.type_entree in (TYPE_NOMS_SCIENTIFIQUES, TYPE_NOMS_VERNACULAIRES)
        # Outre-mer : tous les types téléchargés, la seule liste fixe affichée, les saisons
        # non séparées (elles ne servent qu'aux enjeux de métropole) et pas d'enjeu.
        outre_mer = self.territoire is not None
        if outre_mer:
            types_telecharges = self.types_statuts_outre_mer
            types_affiches = list(self.territoire.types_statuts)
        else:
            types_telecharges = types_affiches = self.types_statuts

        # Durée prévue de chaque étape (avancement.py), révisée au fil du traitement :
        # d'après les taxons rattachés (noms), puis d'après les taxons ayant un statut.
        nombre_distincts = donnees[colonne].dropna().nunique()
        self.avancement = Avancement(self.progression.emit)
        self.avancement.prevoir(
            noms=nombre_distincts if avec_noms else 0,
            identifiants=0 if avec_noms else nombre_distincts,
            statuts=nombre_distincts,
            reperage=nombre_distincts,
            tri=nombre_distincts,
            **self.durees_de_sortie(donnees, colonne),
        )

        # Avec des noms, chacun est d'abord rattaché à un CD_REF, placé dans une colonne
        # technique qui sert ensuite d'identifiant ; la feuille « Correspondance des noms »
        # garde la trace de chaque rattachement.
        correspondance, avertissement_noms = None, None
        controle_identifiants, avertissement_identifiants = None, None
        if avec_noms:
            journal.info("Recherche des noms dans TAXREF (cela peut prendre plusieurs minutes)…")
            donnees, colonne, correspondance, avertissement_noms = rattacher_noms(
                self.donnees,
                self.colonne_choisie,
                self.type_entree,
                self.commencer_etape("Recherche des noms dans TAXREF", "noms"),
                # La présence sur le lieu choisi départage les noms vernaculaires.
                region=self.region,
            )
            resultats = correspondance["Résultat"].value_counts()
            journal.info(
                f"  {quantite(len(correspondance), 'nom différent', 'noms différents')} : "
                + ", ".join(f"{nombre} « {resultat} »" for resultat, nombre in resultats.items())
                + ". Détail dans la feuille « Correspondance des noms »."
            )
        else:
            # Synonymes remplacés par leur CD_REF, identifiants absents de TAXREF signalés.
            self.commencer_etape("Vérification des identifiants dans TAXREF", "identifiants")
            donnees, colonne, controle_identifiants, avertissement_identifiants = (
                rattacher_identifiants(donnees, colonne)
            )
        # Les étapes suivantes portent sur les taxons rattachés, et non plus sur les noms ou
        # les identifiants du fichier.
        nombre_distincts = donnees[colonne].dropna().nunique()
        self.avancement.prevoir(
            statuts=nombre_distincts,
            reperage=nombre_distincts,
            tri=nombre_distincts,
            **self.durees_de_sortie(donnees, colonne),
        )

        # Les écarts éventuels sont détaillés dans le contrôle, sans arrêter le traitement.
        statuts_taxref, controle, avertissement = charger_statuts(
            donnees,
            colonne,
            types_telecharges,
            self.commencer_etape("Lecture des statuts dans TAXREF", "statuts"),
        )
        # Genres, familles… : TAXREF ne leur attribue pas les statuts de leurs espèces ; la
        # feuille « Taxons supra-spécifiques » les signale.
        self.commencer_etape("Repérage des genres, familles…", "reperage")
        supra_specifiques = reperer_taxons_supra_specifiques(donnees[colonne])
        journal.info(
            "Repérage des taxons de rang supérieur à l'espèce (genres, familles…) : "
            f"{len(supra_specifiques) or 'aucun'}."
        )
        lieu = f"{self.designation_lieu} {self.region}"
        self.commencer_etape(f"Tri des statuts pour {lieu}", "tri")
        statuts_region = filtrer_par_region(statuts_taxref, region=self.region)
        # Métropole : pour les listes rouges régionales et ZNIEFF, seul le niveau de la
        # liste la plus récente est gardé (région actuelle, ancienne région ou
        # département) ; détail dans la feuille « Listes régionales ». La saison d'une liste
        # (nicheurs, hivernants…) ne compte que pour un oiseau : classe lue dans TAXREF.
        listes_regionales, avertissement_listes = None, None
        if not outre_mer:
            statuts_region = ajouter_classe_des_taxons(statuts_region)
            statuts_region, listes_regionales, avertissement_listes = garder_listes_recentes(
                statuts_region
            )
        # Filet de sécurité : types trouvés pour le territoire mais hors de sa liste fixe.
        hors_liste = (
            types_hors_liste(statuts_region, self.territoire.types_statuts) if outre_mer else []
        )
        tableau = construire_tableau_statuts(
            statuts_region, types_affiches, self.mots_cles, separer_saisons=not outre_mer
        )

        nombre_taxons = tableau.shape[0]
        journal.info(
            f"Tri des statuts pour {lieu} : au moins un statut retenu "
            f"pour {quantite(nombre_taxons, 'taxon')}."
        )
        avertissement_types = None
        if hors_liste:
            journal.info(
                "  Types hors de la liste fixe du territoire, non affichés : "
                + ", ".join(hors_liste)
                + "."
            )
            avertissement_types = (
                f"Des statuts ont été trouvés pour le territoire {self.region} mais ne sont pas "
                "dans le tableau, car leur type n'est pas dans la liste fixe de ce territoire : "
                + ", ".join(hors_liste)
                + ". Cette liste est sans doute à mettre à jour dans le programme "
                "(modele/territoires_outre_mer.py)."
            )
        # Les lignes d'origine ne sont gardées que si 500 taxons au plus ont un statut ; ce
        # nombre n'est connu qu'ici. Au-delà, une ligne par taxon, signalée dans la fenêtre
        # de fin. Les enjeux, eux, sont calculés aussi sur une ligne par taxon, sans limite.
        lignes_origine = self.avec_lignes_origine and nombre_taxons <= 500
        if self.avec_lignes_origine and not lignes_origine:
            enjeux = "" if self.bareme is None else " Les enjeux sont tout de même calculés."
            journal.info(f"Plus de 500 taxons : le tableau est condensé.{enjeux}")
            choisi = "le territoire choisi" if outre_mer else "la région choisie"
            self.remarque_traitement = (
                f"{quantite(nombre_taxons, 'taxon')} ont au moins un statut dans {choisi}. "
                "Au-delà de 500, les lignes d'origine ne sont pas gardées : le fichier contient "
                "une ligne par taxon, qu'il ait ou non un statut, sans les autres colonnes de "
                f"votre fichier.{enjeux}"
            )

        if lignes_origine:
            # Durée d'après le nombre réel de taxons ayant un statut : lire leurs synonymes,
            # qui relient les statuts aux lignes d'origine, est le plus long.
            self.avancement.prevoir(enjeux=nombre_taxons)
            if self.bareme is None:
                # Pas de règles pour ce lieu, ou pas de fichier de barème : les lignes
                # d'origine seulement.
                etape = "Rattachement aux lignes d'origine"
                journal.info("Rattachement des statuts aux lignes d'origine…")
            else:
                etape = "Calcul des enjeux"
                journal.info("Calcul des enjeux…")
            # Durée : voir le temps restant estimé, sous la barre.
            donnees_reunies = calcul_enjeux(
                tableau,
                donnees,
                colonne,
                self.commencer_etape(etape, "enjeux"),
                bareme=self.bareme,
            )
            # Une case vide laisserait croire à une absence d'enjeu.
            donnees_reunies = marquer_enjeux_a_determiner(donnees_reunies, supra_specifiques)
            if colonne != self.colonne_choisie:
                # La colonne technique des CD_REF rattachés n'est pas exportée.
                donnees_reunies = donnees_reunies.drop(columns=[colonne])
            tableau_final = donnees_reunies
        else:
            tableau_final = self.tableau_condense(tableau, donnees[colonne], supra_specifiques)
        version_taxref = version_taxref_actuelle()
        self.commencer_enregistrement()
        enregistrer_excel(
            tableau_final,
            self.chemin_sortie,
            version_taxref,
            controle,
            correspondance,
            supra_specifiques=supra_specifiques,
            identifiants=controle_identifiants,
            informations=feuille_informations(
                "Territoire" if outre_mer else "Région", self.region, jour, version_taxref
            ),
            listes_regionales=listes_regionales,
        )

        # Seules les réserves qui peuvent fausser les statuts vont dans le message de fin :
        # noms non rattachés ou à vérifier, identifiants absents de TAXREF, statuts non
        # vérifiés, listes régionales (année inconnue, taxons à vérifier), puis types hors
        # de la liste fixe d'un territoire. Les taxons supra-spécifiques sont signalés par
        # leur feuille et dans le terminal.
        reserves = (
            avertissement_noms,
            avertissement_identifiants,
            avertissement,
            avertissement_listes,
            avertissement_types,
        )
        self.avertissement_traitement = "\n\n".join(texte for texte in reserves if texte) or None
        journal.info(f"Terminé. Fichier enregistré : {self.chemin_sortie}")
        if self.avertissement_traitement:
            # La fenêtre de fin se referme ; le terminal en garde la trace.
            journal.info(
                "\nRéserves (également affichées dans la fenêtre de fin) :\n"
                + self.avertissement_traitement
            )
        # La fenêtre reste visible derrière le message de fin : barre pleine.
        self.etape.emit("Traitement terminé")
        self.avancement.terminer()

    def durees_de_sortie(self, donnees: pd.DataFrame, colonne: str) -> dict[str, int]:
        """Renvoie le nombre d'éléments des dernières étapes, pour avancement.py.

        Avec les lignes d'origine : synonymes (et enjeux) lus taxon par taxon, et toutes
        les lignes d'origine à enregistrer ; sinon, une ligne par taxon, avec les enjeux lus
        par lots s'il y a un barème pour ce lieu.

        Paramètres :
            donnees : les données, avec la colonne des identifiants.
            colonne : le nom de la colonne des identifiants (CD_REF rattachés pour des
                noms).

        Renvoie :
            Le nombre d'éléments de chaque étape, avec pour clé le nom de l'étape
            (enjeux et enregistrement, ou enjeux_par_taxon, sans_statut et
            enregistrement).
        """
        nombre_distincts = donnees[colonne].dropna().nunique()
        if self.avec_lignes_origine:
            return {"enjeux": nombre_distincts, "enregistrement": len(donnees)}
        return {
            "enjeux_par_taxon": nombre_distincts if self.bareme is not None else 0,
            "sans_statut": nombre_distincts,
            "enregistrement": nombre_distincts,
        }

    def commencer_etape(self, nom: str, cle: str) -> Avancement:
        """Affiche le nom de l'étape et commence sa durée prévue.

        Point de contrôle de l'annulation : une étape ne commence pas après « Annuler ».

        Paramètres :
            nom : le nom de l'étape, affiché dans « Traitement en cours ».
            cle : le nom de l'étape dans avancement.py.

        Renvoie :
            L'objet qui reçoit l'avancement de l'étape, par sa méthode emit.

        Lève :
            TraitementAnnule : l'annulation a été demandée.
        """
        verifier_annulation()
        self.etape.emit(nom)
        return self.avancement.commencer(cle)

    def commencer_enregistrement(self) -> None:
        """Annonce l'écriture du fichier Excel et la note.

        Dernier point de contrôle de l'annulation (commencer_etape) ; ensuite,
        l'enregistrement va jusqu'au bout et la fenêtre « Traitement annulé » dit que le
        fichier est complet.

        Lève :
            TraitementAnnule : l'annulation a été demandée.
        """
        journal.info("Enregistrement du fichier Excel…")
        self.commencer_etape("Enregistrement du fichier Excel", "enregistrement")
        self.enregistrement_commence = True

    def tableau_condense(
        self, tableau: pd.DataFrame, identifiants: pd.Series, supra_specifiques: pd.DataFrame
    ) -> pd.DataFrame:
        """Construit le tableau sans les lignes d'origine : une ligne par taxon.

        Si le barème a des règles pour le lieu choisi, l'enjeu de chaque taxon ayant un
        statut est calculé d'abord (enjeux_par_taxon), sans limite de nombre. Les taxons
        sans statut dans la région sont ensuite ajoutés (ajouter_taxons_sans_statut), avec
        un enjeu vide ; un taxon supra-spécifique sans enjeu reçoit « À déterminer ». Le
        seuil de 500 porte sur les seuls taxons ayant un statut, décomptés avant cet ajout.

        Paramètres :
            tableau : une ligne par taxon ayant au moins un statut dans la région.
            identifiants : la colonne des identifiants des données d'entrée.
            supra_specifiques : la feuille « Taxons supra-spécifiques »
                (reperer_taxons_supra_specifiques).

        Renvoie :
            Le tableau, avec ou sans statut dans la région pour chaque taxon, et les
            colonnes « Enjeux » et « Détail de l'enjeu » si le barème a des règles pour ce
            lieu.

        Lève :
            ValueError, ErreurTaxref, TraitementAnnule : voir enjeux_par_taxon et
                ajouter_taxons_sans_statut ; TraitementAnnule aussi si l'annulation précède
                une étape.
        """
        # Sans les lignes d'origine (non demandées, ou plus de 500 taxons ayant un statut) :
        # une ligne par taxon. La durée prévue pour les lignes d'origine est retirée : la
        # barre fait un bond en avant.
        nombre_distincts = identifiants.dropna().nunique()
        self.avancement.prevoir(
            enjeux=0,
            enjeux_par_taxon=len(tableau) if self.bareme is not None else 0,
            sans_statut=nombre_distincts,
            enregistrement=nombre_distincts,
        )
        if self.bareme is not None:
            journal.info("Calcul des enjeux…")
            self.commencer_etape("Calcul des enjeux", "enjeux_par_taxon")
            tableau = enjeux_par_taxon(tableau, self.bareme)
        journal.info(f"Ajout des taxons sans statut dans {self.designation_lieu}…")
        self.commencer_etape("Ajout des taxons sans statut", "sans_statut")
        tableau_par_taxon = ajouter_taxons_sans_statut(tableau, identifiants)
        ajoutes = len(tableau_par_taxon) - len(tableau)
        journal.info(
            f"  {quantite(ajoutes, 'taxon sans statut ajouté', 'taxons sans statut ajoutés')} : "
            f"le tableau compte {quantite(len(tableau_par_taxon), 'taxon')}."
        )
        # Une case vide laisserait croire à une absence d'enjeu ; sans colonne « Enjeux »,
        # rien ne change.
        return marquer_enjeux_a_determiner(tableau_par_taxon, supra_specifiques)

    def annuler(self) -> None:
        """Demande l'annulation du traitement.

        Appelée par le signal demande_annulation de « Traitement en cours » (« Annuler »,
        croix ou Échap). Le traitement n'est pas coupé net (QThread.terminate, déconseillé
        par Qt) : il s'arrête de lui-même au prochain point de contrôle
        (annulation.annulation_demandee), après l'appel à TAXREF en cours.
        L'enregistrement du fichier Excel, s'il a commencé, va jusqu'au bout.
        """
        self.annule = True  # Fenêtre « Traitement annulé » au lieu de « Traitement terminé ».
        annulation_demandee.set()
