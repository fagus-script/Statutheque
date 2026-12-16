# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Erreurs propres au programme : TAXREF, démarrage du traitement, annulation (modèle)."""


class ErreurTaxref(Exception):
    """Erreur de TAXREF : service injoignable, réponse en erreur ou illisible.

    Attributs :
        code_http : le code HTTP de la réponse (404, 503…) ; None si TAXREF n'a pas
            répondu.
        texte_reponse : le texte de la réponse, ou une phrase qui explique l'erreur.
        attente_demandee : le délai demandé par TAXREF avant un nouvel essai (en-tête
            HTTP « Retry-After », en secondes ou sous forme de date) ; None sinon.
    """

    def __init__(
        self,
        code_http: int | None = None,
        texte_reponse: str | None = None,
        attente_demandee: str | None = None,
    ) -> None:
        """Garde les détails de l'erreur et prépare le message affiché à l'utilisateur.

        Le message cite le code HTTP et, s'il s'agit d'un texte simple, les 200 premiers
        caractères de la réponse. Une page web (HTML) n'est pas citée. Sans texte cité,
        une erreur du serveur (code 500 à 599) invite à réessayer plus tard.

        Paramètres :
            code_http, texte_reponse, attente_demandee : voir les attributs de la classe.
        """
        self.attente_demandee = attente_demandee
        self.code_http = code_http
        self.texte_reponse = texte_reponse
        message = "TAXREF n'a pas répondu correctement"
        if code_http is not None:
            message += f" (code HTTP {self.code_http})"
        message += "."
        # Le début d'une page web (HTML) n'apporte rien au lecteur : seul un texte simple
        # est cité, tronqué pour éviter trop de texte.
        texte_cite = bool(texte_reponse) and not texte_reponse.lstrip().startswith("<")
        if texte_cite:
            message += f" {self.texte_reponse[:200]}"
        elif code_http is not None and 500 <= code_http < 600:
            message += (
                " Le service est peut-être momentanément indisponible : réessayez plus tard."
            )
        super().__init__(message)  # Appelle Exception avec le message formaté


class ErreurInitialisation(Exception):
    """Erreur qui empêche de commencer le traitement (fichier sans ligne de données…).

    Attributs :
        code_http : un code ajouté entre parenthèses à la fin du message ; aucun appel
            actuel ne le donne.
        texte_reponse : la phrase affichée à l'utilisateur.
    """

    def __init__(self, code_http: int | None = None, texte_reponse: str | None = None) -> None:
        """Prépare le message : la phrase fournie, ou « Erreur d'initialisation » à défaut.

        Paramètres :
            code_http, texte_reponse : voir les attributs de la classe. Seuls les 200
                premiers caractères de texte_reponse sont gardés dans le message.
        """
        self.code_http = code_http
        self.texte_reponse = texte_reponse
        # Le texte fourni est la phrase affichée à l'utilisateur.
        message = self.texte_reponse[:200] if texte_reponse else "Erreur d'initialisation"
        if code_http is not None:
            message += f" ({self.code_http})"
        super().__init__(message)


class TraitementAnnule(Exception):
    """Arrêt voulu par l'utilisateur, ou dont la raison lui a déjà été expliquée.

    Levée quand une fenêtre de choix est annulée ou fermée, quand « Annuler » est cliqué
    pendant le traitement (annulation.py), ou quand une fenêtre a déjà expliqué l'arrêt :
    le programme s'arrête alors sans fenêtre d'erreur. Le message dit pourquoi.

    Attributs :
        deja_signale : vrai si une fenêtre a déjà expliqué l'arrêt (fichier illisible) ;
            la fenêtre « Traitement annulé » n'est alors pas affichée en plus.
    """

    def __init__(self, raison: str, deja_signale: bool = False) -> None:
        """Garde la raison de l'arrêt comme message.

        Paramètres :
            raison : la raison de l'arrêt, écrite dans le terminal (« Traitement annulé :
                … »).
            deja_signale : voir les attributs de la classe.
        """
        super().__init__(raison)
        self.deja_signale = deja_signale
