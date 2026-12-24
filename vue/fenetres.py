# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Fenêtres de l'interface : « Traitement en cours », choix de la colonne, options (vue).

Les fenêtres de choix gardent les réponses dans leurs attributs, que les fonctions de
questions.py renvoient. « Traitement en cours » est ouverte par le contrôleur et reçoit
l'avancement du traitement par des signaux Qt.
"""

from typing import ClassVar

from pandas import DataFrame, Series
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGridLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from modele.bareme import NOM_FICHIER, Bareme
from modele.correspondance_noms import (
    TYPE_IDENTIFIANTS,
    TYPE_NOMS_SCIENTIFIQUES,
    TYPE_NOMS_VERNACULAIRES,
    proposer_type_entree,
)
from modele.regions import NOUVELLES_REGIONS
from modele.territoires_outre_mer import TERRITOIRES_OUTRE_MER


class FenetreAttente(QDialog):
    """Fenêtre « Traitement en cours » : étape, avancement, temps restant et « Annuler ».

    Elle reste active pendant le traitement en arrière-plan, qui lui envoie l'étape et
    l'avancement (afficher_etape, afficher_avancement).

    Attributs :
        demande_annulation : signal Qt émis à la première demande d'annulation.
        texte_attente, texte_etape, texte_temps_restant : les textes de la fenêtre.
        barre_progression : la barre d'avancement de l'ensemble du traitement, de 0 à
            1000 (un dixième de pour cent par pas).
        bouton_annuler : le bouton « Annuler », désactivé après la demande.
        annulation_en_cours : vrai après la demande d'annulation ; les textes de l'étape
            et du temps restant ne changent plus.
    """

    demande_annulation = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        """Construit la fenêtre, sans l'afficher.

        Paramètres :
            parent : la fenêtre parente ; None pour une fenêtre indépendante.
        """
        super().__init__(parent)
        self.setWindowTitle("Traitement en cours")
        # Largeur fixe : la fenêtre ne change pas de taille avec le nom de l'étape.
        self.setMinimumWidth(460)
        disposition = QVBoxLayout(self)

        self.texte_attente = QLabel(
            "Le traitement est en cours, veuillez patienter. Le "
            "détail de chaque étape s'affiche aussi dans le terminal."
        )
        self.texte_attente.setWordWrap(True)
        disposition.addWidget(self.texte_attente)

        self.texte_etape = QLabel("Étape : démarrage")
        disposition.addWidget(self.texte_etape)
        # Une seule barre, pour l'ensemble du traitement (calcul dans avancement.py).
        self.barre_progression = QProgressBar()
        self.barre_progression.setRange(0, 1000)
        # Pourcentage entier, écrit à la française (« 45 % », espace insécable).
        self.barre_progression.setFormat("%p\u00a0%")
        disposition.addWidget(self.barre_progression)
        self.texte_temps_restant = QLabel("Temps restant estimé : pas encore calculé")
        disposition.addWidget(self.texte_temps_restant)

        self.bouton_annuler = QPushButton("Annuler")
        self.bouton_annuler.clicked.connect(self.annuler)
        disposition.addWidget(self.bouton_annuler)

        # Vrai après « Annuler » : les textes de l'étape et du temps restant ne changent plus.
        self.annulation_en_cours = False

        self.setLayout(disposition)

    def afficher_etape(self, nom: str) -> None:
        """Affiche le nom de l'étape en cours, au-dessus de la barre.

        Sans effet pendant l'annulation, pour laisser « Annulation en cours… » affiché.

        Paramètres :
            nom : le nom de l'étape.
        """
        if not self.annulation_en_cours:
            self.texte_etape.setText(f"Étape : {nom}")

    def afficher_avancement(self, pourcentage: float, temps_restant: str) -> None:
        """Affiche l'avancement de l'ensemble du traitement et le temps restant estimé.

        Pendant l'annulation, seule la barre avance ; le texte du temps restant ne change
        plus.

        Paramètres :
            pourcentage : l'avancement, de 0 à 100.
            temps_restant : le texte du temps restant estimé.
        """
        self.barre_progression.setValue(int(pourcentage * 10))
        if not self.annulation_en_cours:
            self.texte_temps_restant.setText(temps_restant)

    def annuler(self) -> None:
        """Réagit au bouton « Annuler » : même effet que la croix et Échap (reject)."""
        self.reject()

    def reject(self) -> None:
        """Demande l'annulation du traitement, une seule fois.

        Qt appelle reject pour la croix et pour Échap ; « Annuler » aussi (annuler). La
        fenêtre reste ouverte jusqu'à l'arrêt effectif du traitement (après l'appel à
        TAXREF en cours) ; le contrôleur la ferme alors (accept, dans
        terminer_traitement), comme à la fin normale, qui n'annule rien.
        """
        if self.annulation_en_cours:
            return
        self.annulation_en_cours = True
        self.texte_etape.setText("Annulation en cours…")
        self.texte_temps_restant.setText(
            "Le traitement s'arrête dès la fin de l'opération en cours."
        )
        self.bouton_annuler.setEnabled(False)
        # Le contrôleur, relié à ce signal, demande l'arrêt du traitement.
        self.demande_annulation.emit()


def premieres_valeurs(valeurs: Series, nombre: int = 5, longueur: int = 50) -> list[str]:
    """Renvoie les premières valeurs différentes et non vides d'une colonne, raccourcies.

    Elles aident à reconnaître le contenu de la colonne.

    Paramètres :
        valeurs : la colonne.
        nombre : le nombre maximal de valeurs renvoyées.
        longueur : le nombre maximal de caractères gardés par valeur.
    """
    textes = valeurs.dropna().astype(str).str.strip()
    return [texte[:longueur] for texte in dict.fromkeys(textes[textes != ""])][:nombre]


class FenetreChoixColonne(QDialog):
    """Fenêtre « Choix de la colonne » : colonne des taxons, son contenu, colonnes à recopier.

    Le contenu le plus probable, d'après les valeurs de la colonne, est coché d'avance ;
    il est proposé de nouveau à chaque changement de colonne.

    Attributs :
        choix : le libellé de chaque contenu possible, affiché à côté de son bouton.
        donnees : les données d'entrée, dont les colonnes sont proposées.
        colonne_choisie : la colonne des taxons choisie ; None avant la validation.
        type_entree : son contenu (TYPE_IDENTIFIANTS, TYPE_NOMS_SCIENTIFIQUES ou
            TYPE_NOMS_VERNACULAIRES) ; None avant la validation.
        colonnes_a_recopier : les noms des autres colonnes cochées.
        boutons : le contenu associé à chaque bouton de choix.
        cases : la colonne associée à chaque case à cocher.
        liste_colonnes, apercu, zone_defilement : la liste déroulante des colonnes,
            l'aperçu de leurs premières valeurs et la zone des cases à cocher.
    """

    choix: ClassVar[dict[str, str]] = {
        TYPE_IDENTIFIANTS: "Des identifiants TAXREF (CD_REF ou CD_NOM)",
        TYPE_NOMS_SCIENTIFIQUES: "Des noms scientifiques, avec ou sans auteur",
        TYPE_NOMS_VERNACULAIRES: "Des noms vernaculaires",
    }

    def __init__(self, donnees: DataFrame, parent: QWidget | None = None) -> None:
        """Prépare les réponses et construit la fenêtre, sans l'afficher.

        Paramètres :
            donnees : voir les attributs de la classe.
            parent : la fenêtre parente ; None pour une fenêtre indépendante.
        """
        super().__init__(parent)
        self.donnees = donnees
        self.colonne_choisie = None  # Variable pour stocker la colonne choisie
        self.type_entree = None  # Contenu de cette colonne
        self.colonnes_a_recopier = set()
        self.boutons = {}  # Pour stocker les QRadioButton et le contenu associé
        self.construire_fenetre()

    def construire_fenetre(self) -> None:
        """Place les éléments : liste des colonnes, aperçu, contenu, cases et « Valider »."""
        # Créer un layout vertical
        disposition = QVBoxLayout()

        # Ajouter un label
        titre_colonne = QLabel(
            "Colonne des taxons (CD_REF, CD_NOM, noms scientifiques ou vernaculaires) :"
        )
        titre_colonne.setWordWrap(True)
        disposition.addWidget(titre_colonne)

        # Ajouter une combobox avec les colonnes du DataFrame
        self.liste_colonnes = QComboBox()
        self.liste_colonnes.addItems(self.donnees.columns.tolist())
        disposition.addWidget(self.liste_colonnes)

        # Premières valeurs de la colonne choisie, mises à jour avec elle.
        self.apercu = QLabel()
        self.apercu.setWordWrap(True)
        disposition.addWidget(self.apercu)

        disposition.addWidget(QLabel("Que contient cette colonne ?"))
        # Boutons exclusifs : un seul contenu peut être choisi.
        for type_entree, libelle in self.choix.items():
            bouton = QRadioButton(libelle)
            self.boutons[bouton] = type_entree
            disposition.addWidget(bouton)

        remarque = QLabel(
            "Un nom scientifique peut porter son auteur, même abrégé (« Capra ibex L. ») ; "
            "un nom vernaculaire est cherché sans tenir compte des majuscules, des accents, "
            "des traits d'union ni de l'article (« Citron (Le) »)."
        )
        remarque.setWordWrap(True)
        disposition.addWidget(remarque)

        # Ajouter un label
        titre_autres_colonnes = QLabel(
            "Autres colonnes à recopier dans le fichier de sortie "
            "(seulement si les lignes d'origine sont gardées : "
            "choix dans la fenêtre suivante) :"
        )
        titre_autres_colonnes.setWordWrap(True)
        disposition.addWidget(titre_autres_colonnes)

        # Section des cases à cocher
        self.zone_defilement = QScrollArea()
        self.zone_defilement.setWidgetResizable(True)
        self.zone_defilement.setMinimumHeight(110)
        conteneur_cases = QWidget()
        disposition_cases = QGridLayout()

        self.cases = {}  # Pour stocker les QCheckBox et leurs noms associés
        for i, colonne in enumerate(self.donnees.columns):
            case = QCheckBox(colonne)
            case.setChecked(False)  # Décocher par défaut
            case.stateChanged.connect(self.mettre_a_jour_colonnes_a_recopier)
            self.cases[case] = colonne
            disposition_cases.addWidget(case, i // 2, i % 2)  # Deux colonnes

        conteneur_cases.setLayout(disposition_cases)
        self.zone_defilement.setWidget(conteneur_cases)
        disposition.addWidget(self.zone_defilement)

        # Ajouter un bouton de validation
        bouton_valider = QPushButton("Valider")
        bouton_valider.clicked.connect(self.valider)
        disposition.addWidget(bouton_valider)

        self.liste_colonnes.currentTextChanged.connect(self.afficher_contenu)
        self.afficher_contenu(self.liste_colonnes.currentText())

        # Configurer la fenêtre de dialogue
        self.setLayout(disposition)
        self.setWindowTitle("Choix de la colonne")
        self.setFixedWidth(500)  # Les textes longs passent à la ligne.

    def afficher_contenu(self, colonne: str) -> None:
        """Affiche les premières valeurs de la colonne et coche son contenu le plus probable.

        Paramètres :
            colonne : le nom de la colonne choisie dans la liste.
        """
        valeurs = self.donnees[colonne]
        exemples = premieres_valeurs(valeurs)
        self.apercu.setText(
            "Premières valeurs : " + " ; ".join(f"« {exemple} »" for exemple in exemples)
            if exemples
            else "Cette colonne est vide."
        )
        propose = proposer_type_entree(valeurs)
        for bouton, type_entree in self.boutons.items():
            if type_entree == propose:
                bouton.setChecked(True)  # décoche les autres boutons

    def mettre_a_jour_colonnes_a_recopier(self, etat: int) -> None:
        """Ajoute ou retire la colonne d'une case dans les colonnes à recopier.

        Appelée par Qt quand une case change d'état (signal stateChanged) ; la case est
        retrouvée par sender.

        Paramètres :
            etat : le nouvel état de la case (Qt.Checked si elle est cochée).
        """
        case = self.sender()
        colonne = self.cases[case]
        if etat == Qt.Checked:
            self.colonnes_a_recopier.add(colonne)
        else:
            self.colonnes_a_recopier.discard(colonne)

    def valider(self) -> None:
        """Garde la colonne choisie et son contenu, puis ferme la fenêtre.

        Un bouton de contenu est toujours coché.
        """
        self.colonne_choisie = self.liste_colonnes.currentText()
        self.type_entree = next(
            type_entree for bouton, type_entree in self.boutons.items() if bouton.isChecked()
        )
        self.accept()  # Ferme la boîte de dialogue et retourne `QDialog.Accepted`


class FenetreOptions(QDialog):
    """Fenêtre « Options du traitement » : région ou territoire, lignes d'origine et enjeux.

    Les options sont choisies avant que le traitement commence : il va ensuite jusqu'au
    bout sans rien demander. La case garde ou non les lignes d'origine. Les enjeux ne
    dépendent pas d'elle : ils sont calculés dans les deux cas si le barème a des règles
    pour le lieu choisi (métropole, ou territoire présent dans sa rubrique « outre_mer »),
    ce que dit l'explication sous la case. Les explications suivent le choix fait dans la
    liste. Sans barème, la fenêtre ne parle pas des enjeux.

    Attributs :
        regions : les anciennes régions de métropole proposées (NOUVELLES_REGIONS).
        territoires : les territoires d'outre-mer proposés après elles
            (TERRITOIRES_OUTRE_MER).
        bareme : le barème des enjeux (bareme.py) ; None sans fichier de barème.
        region_choisie : la région ou le territoire choisi ; None avant la validation.
        enjeux : vrai si la case est cochée (lignes d'origine gardées) ; None avant la
            validation. Nom d'avant le 16/12/2026, quand la case commandait aussi les
            enjeux.
        liste_regions, case_enjeux : la liste déroulante des régions et territoires, et la
            case des lignes d'origine.
        explication, explication_enjeux : les explications sous la liste et sous la case.
    """

    regions: ClassVar[list[str]] = [region for region in NOUVELLES_REGIONS]
    territoires: ClassVar[list[str]] = list(TERRITOIRES_OUTRE_MER)

    def __init__(
        self, bareme: Bareme | None, region_proposee: str = "", parent: QWidget | None = None
    ) -> None:
        """Prépare les réponses et construit la fenêtre, sans l'afficher.

        Paramètres :
            bareme : voir les attributs de la classe.
            region_proposee : la région ou le territoire sur lequel la liste s'ouvre ; la
                première région s'il est vide ou absent de la liste.
            parent : la fenêtre parente ; None pour une fenêtre indépendante.
        """
        super().__init__(parent)
        self.bareme = bareme
        self.region_choisie = None  # Variable pour stocker la région choisie
        self.enjeux = None  # Lignes d'origine gardées (état de la case)
        self.construire_fenetre()
        # Un nom vide désignerait le trait de séparation de la liste.
        if region_proposee and self.liste_regions.findText(region_proposee) >= 0:
            self.liste_regions.setCurrentText(region_proposee)

    def construire_fenetre(self) -> None:
        """Place la liste, les explications, la case des lignes d'origine et « Valider »."""
        # Créer un layout vertical
        disposition = QVBoxLayout()

        # Ajouter un label
        titre_region = QLabel(
            "Région ou territoire de l'étude (en métropole : régions d'avant la réforme de 2016) :"
        )
        titre_region.setWordWrap(True)
        disposition.addWidget(titre_region)

        # Les régions, un trait de séparation (qui ne peut pas être choisi), puis les
        # territoires d'outre-mer.
        self.liste_regions = QComboBox()
        self.liste_regions.addItems(self.regions)
        self.liste_regions.insertSeparator(len(self.regions))
        self.liste_regions.addItems(self.territoires)
        disposition.addWidget(self.liste_regions)

        # Ce que garde le filtre géographique (filtrer_par_region) ; texte selon le choix
        # (adapter_textes), comme ceux de la case et de son explication.
        self.explication = QLabel()
        self.explication.setWordWrap(True)
        disposition.addWidget(self.explication)

        # Case des lignes d'origine (nom d'avant le 16/12/2026, quand elle commandait aussi
        # les enjeux).
        self.case_enjeux = QCheckBox("Garder les lignes d'origine")
        self.case_enjeux.setChecked(True)  # Cocher par défaut
        disposition.addWidget(self.case_enjeux)

        self.explication_enjeux = QLabel()
        self.explication_enjeux.setWordWrap(True)
        disposition.addWidget(self.explication_enjeux)

        # Ajouter un bouton de validation
        bouton_valider = QPushButton("Valider")
        bouton_valider.clicked.connect(self.valider)
        disposition.addWidget(bouton_valider)

        # Configurer la fenêtre de dialogue
        self.setLayout(disposition)
        self.setWindowTitle("Options du traitement")
        self.setFixedWidth(460)  # Hauteur ajustée au texte, qui passe à la ligne.

        self.liste_regions.currentTextChanged.connect(self.adapter_textes)
        self.adapter_textes(self.liste_regions.currentText())

    def adapter_textes(self, choix: str) -> None:
        """Adapte les explications à la région ou au territoire.

        La phrase sur les enjeux dépend aussi du barème : absent (rien n'est dit), avec ou
        sans règles pour ce lieu. Le libellé et l'état de la case ne changent pas.

        Paramètres :
            choix : la région ou le territoire choisi dans la liste.
        """
        territoire = TERRITOIRES_OUTRE_MER.get(choix)
        if territoire is None:
            lieu = "la région"
            self.explication.setText(
                "Le programme garde les statuts qui s'appliquent à toute la France, à cette "
                "région, à la région actuelle qui la contient et aux départements de la "
                "région choisie."
            )
        else:
            lieu = "le territoire"
            colonnes = ", ".join(type_statut.nom for type_statut in territoire.types_statuts)
            self.explication.setText(
                "Le programme garde les statuts qui s'appliquent à toute la France et à ce "
                f"territoire. Colonnes du tableau, fixées pour ce territoire : {colonnes}."
            )

        texte = (
            "Coché : toutes les lignes de votre fichier, dans le même ordre, avec les "
            "colonnes choisies ; les statuts y sont ajoutés.\n"
            f"Non coché : une ligne par taxon, qu'il ait ou non un statut dans {lieu}, "
            "sans les autres colonnes de votre fichier.\n"
            "Les lignes d'origine ne sont gardées que si 500 taxons au plus ont un statut "
            f"dans {lieu} : au-delà, le programme fait automatiquement une ligne par taxon."
        )
        # Sans barème, la fenêtre ne parle pas des enjeux.
        if self.bareme is not None and self.bareme.pour_le_lieu(choix) is not None:
            texte += (
                "\nLes enjeux sont calculés dans les deux cas, d'après le fichier "
                f"{NOM_FICHIER} : les colonnes « Enjeux » et « Détail de l'enjeu » sont "
                "ajoutées."
            )
        elif self.bareme is not None:
            # Un barème sans règles pour ce lieu : le dire, pour qui a l'habitude des
            # enjeux ailleurs.
            lieu_et_rubrique = (
                "ce territoire (rubrique « outre_mer »"
                if territoire
                else "la métropole (rubrique « groupes »"
            )
            texte += (
                "\nLes enjeux ne sont pas calculés : le barème n'a pas de règles pour "
                f"{lieu_et_rubrique} du fichier {NOM_FICHIER})."
            )
        self.explication_enjeux.setText(texte)
        # La hauteur suit la longueur des textes, qui passent à la ligne. Elle est calculée
        # pour la largeur fixe de la fenêtre : sans cela, Qt la sous-estimait et coupait la
        # fin de la dernière explication (constaté sur les images de la fenêtre).
        self.setFixedHeight(self.heightForWidth(self.width()))

    def valider(self) -> None:
        """Garde la région ou le territoire et l'état de la case, puis ferme la fenêtre."""
        self.region_choisie = self.liste_regions.currentText()
        self.enjeux = self.case_enjeux.isChecked()
        self.accept()  # Ferme la boîte de dialogue et retourne `QDialog.Accepted`
