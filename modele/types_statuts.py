# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Types de statuts de TAXREF recherchés par le programme (modèle).

Chaque type associe le code de TAXREF (statusTypeId) au nom que le programme lui donne :
ce nom sert de titre de colonne dans le fichier de résultats. TYPES_STATUTS est la liste
des types recherchés.
"""


class TypeStatut:
    """Un type de statut de TAXREF (protection nationale, liste rouge régionale…).

    Attributs :
        code_type : le code du type dans TAXREF (statusTypeId), par exemple « PN ».
        nom : le nom donné par le programme, titre de la colonne du fichier de résultats.
        niveau_administratif : « national » ou « régional ».
        groupe : la famille du type (« Protection », « Liste Rouge », « Directive »…), qui
            décide de ce qui est écrit dans ses cases (tableau_statuts.contenu_case_statut).
    """

    def __init__(self, code_type: str, nom: str, niveau_administratif: str, groupe: str) -> None:
        """Garde les caractéristiques du type.

        Paramètres :
            code_type, nom, niveau_administratif, groupe : voir les attributs de la classe.
        """
        self.code_type = code_type
        self.nom = nom
        self.niveau_administratif = niveau_administratif
        self.groupe = groupe

    def est_national(self) -> bool:
        """Vrai si le type est national.

        Appelée seulement par est_regional, que le programme actuel n'utilise pas.
        """
        return self.niveau_administratif == "national"

    def est_regional(self) -> bool:
        """Vrai si le type n'est pas national.

        Non utilisée par le programme actuel.
        """
        return not self.est_national()

    def est_directive(self) -> bool:
        """Vrai pour une directive européenne (Habitats, Oiseaux)."""
        return self.groupe == "Directive"

    def est_convention(self) -> bool:
        """Vrai pour une convention internationale (Berne, Bonn, Barcelone, OSPAR)."""
        return self.groupe == "Convention"

    def est_lutte(self) -> bool:
        """Vrai pour la lutte contre certaines espèces."""
        return self.groupe == "Lutte"

    def est_reglementation(self) -> bool:
        """Vrai pour une réglementation qui réunit plusieurs textes (REGL, REGLII, REGLSO)."""
        return self.groupe == "Réglementation"

    def est_liste_rouge(self) -> bool:
        """Vrai pour une liste rouge : mondiale, européenne, nationale ou régionale."""
        return self.groupe == "Liste Rouge"

    def est_protection(self) -> bool:
        """Vrai pour une protection nationale, régionale ou départementale."""
        return self.groupe == "Protection"

    def est_plan(self) -> bool:
        """Vrai pour un plan national d'action.

        Non utilisée par le programme actuel.
        """
        return self.groupe == "Plan"

    def est_priorite(self) -> bool:
        """Vrai pour la priorité d'action publique nationale.

        Non utilisée par le programme actuel ; ce type n'est d'ailleurs pas recherché (il
        est en commentaire dans TYPES_STATUTS).
        """
        return self.groupe == "Priorite"

    def est_znieff(self) -> bool:
        """Vrai pour la déterminance ZNIEFF."""
        return self.groupe == "ZNIEFF"


DIRECTIVE_HABITAT = TypeStatut(
    code_type="DH",
    nom="Directive Habitats",
    niveau_administratif="national",
    groupe="Directive",
)
DIRECTIVE_OISEAUX = TypeStatut(
    code_type="DO",
    nom="Directive Oiseaux",
    niveau_administratif="national",
    groupe="Directive",
)
# Conventions internationales, recherchées pour la métropole seulement (outre-mer : voir
# territoires_outre_mer.TYPES_TELECHARGES_OUTRE_MER). Noms des colonnes : ceux de TAXREF
# (/status/types, relevés le 12/12/2026).
CONVENTION_BERNE = TypeStatut(
    code_type="BERN",
    nom="Convention de Berne",
    niveau_administratif="national",
    groupe="Convention",
)
CONVENTION_BONN = TypeStatut(
    code_type="BONN",
    nom="Convention de Bonn",
    niveau_administratif="national",
    groupe="Convention",
)
CONVENTION_BARCELONE = TypeStatut(
    code_type="BARC",
    nom="Convention de Barcelone",
    niveau_administratif="national",
    groupe="Convention",
)
CONVENTION_OSPAR = TypeStatut(
    code_type="OSPAR",
    nom="Convention OSPAR",
    niveau_administratif="national",
    groupe="Convention",
)
PROTECTION_NATIONALE = TypeStatut(
    code_type="PN",
    nom="Protection Nationale",
    niveau_administratif="national",
    groupe="Protection",
)
PROTECTION_REGIONALE = TypeStatut(
    code_type="PR",
    nom="Protection Régionale",
    niveau_administratif="régional",
    groupe="Protection",
)
PROTECTION_DEPARTEMENTALE = TypeStatut(
    code_type="PD",
    nom="Protection départementale",
    niveau_administratif="régional",
    groupe="Protection",
)
# Protections propres à des collectivités d'outre-mer (Polynésie française, provinces de
# Nouvelle-Calédonie, Clipperton, Saint-Pierre-et-Miquelon). Recherché seulement pour
# ces territoires (territoires_outre_mer.py), pas pour la métropole.
PROTECTION_COM = TypeStatut(
    code_type="POM",
    nom="Protection COM",
    niveau_administratif="régional",
    groupe="Protection",
)
# Listes rouges mondiale et européenne de l'UICN, recherchées pour la métropole seulement.
# Leurs lignes sont rattachées aux lieux « Monde » et « Europe » (regions.LIEUX_EUROPE_MONDE).
# Le calcul des enjeux ne les lit pas.
LISTE_ROUGE_MONDIALE = TypeStatut(
    code_type="LRM",
    nom="Liste rouge mondiale",
    niveau_administratif="national",
    groupe="Liste Rouge",
)
LISTE_ROUGE_EUROPEENNE = TypeStatut(
    code_type="LRE",
    nom="Liste rouge européenne",
    niveau_administratif="national",
    groupe="Liste Rouge",
)
LISTE_ROUGE_NATIONALE = TypeStatut(
    code_type="LRN",
    nom="Liste rouge nationale",
    niveau_administratif="national",
    groupe="Liste Rouge",
)
LISTE_ROUGE_REGIONALE = TypeStatut(
    code_type="LRR",
    nom="Liste rouge régionale",
    niveau_administratif="régional",
    groupe="Liste Rouge",
)
PLAN_NATIONAL_ACTION = TypeStatut(
    code_type="PNA",
    nom="Plan National d'Action",
    niveau_administratif="national",
    groupe="Plan",
)
PRIORITE_ACTION_PUBLIQUE_NATIONALE = TypeStatut(
    code_type="PAPNAT",
    nom="Priorité Action Publique Nationale",
    niveau_administratif="national",
    groupe="Priorite",
)
DETERMINANT_ZNIEFF = TypeStatut(
    code_type="ZDET",
    nom="ZNIEFF Déterminantes",
    niveau_administratif="régional",
    groupe="ZNIEFF",
)
LUTTE_CONTRE_ESPECES = TypeStatut(
    code_type="REGLLUTTE",
    nom="Lutte contre certaines espèces",
    niveau_administratif="régional",
    groupe="Lutte",
)
# Réglementations qui réunissent plusieurs textes (CITES, gibier, liste CNPN…), recherchées
# pour la métropole seulement : chaque case donne l'intitulé complet de chaque texte. Les
# textes propres à l'outre-mer sont écartés en métropole (regions.CODES_HORS_METROPOLE).
INTERDICTION_INTRODUCTION = TypeStatut(
    code_type="REGLII",
    nom="Interdiction d'introduction",
    niveau_administratif="national",
    groupe="Réglementation",
)
REGLEMENTATION = TypeStatut(
    code_type="REGL",
    nom="Réglementation",
    niveau_administratif="national",
    groupe="Réglementation",
)
REGLEMENTATION_SANS_OBJET = TypeStatut(
    code_type="REGLSO",
    nom="Réglementation sans objet",
    niveau_administratif="national",
    groupe="Réglementation",
)


# L'ordre de cette liste est celui des colonnes du fichier de résultats (métropole). Les
# colonnes de saison de la liste rouge nationale (Hivernant, Nicheur, Visiteur) sont
# rangées juste après la liste rouge régionale (tableau_statuts.construire_tableau_statuts).
TYPES_STATUTS = [
    DIRECTIVE_HABITAT,
    DIRECTIVE_OISEAUX,
    PROTECTION_NATIONALE,
    PROTECTION_REGIONALE,
    PROTECTION_DEPARTEMENTALE,
    LISTE_ROUGE_MONDIALE,
    LISTE_ROUGE_EUROPEENNE,
    LISTE_ROUGE_NATIONALE,
    LISTE_ROUGE_REGIONALE,
    DETERMINANT_ZNIEFF,
    PLAN_NATIONAL_ACTION,  # PRIORITE_ACTION_PUBLIQUE_NATIONALE,
    LUTTE_CONTRE_ESPECES,
    INTERDICTION_INTRODUCTION,
    CONVENTION_BERNE,
    CONVENTION_BONN,
    CONVENTION_BARCELONE,
    CONVENTION_OSPAR,
    REGLEMENTATION,
    REGLEMENTATION_SANS_OBJET,
]
