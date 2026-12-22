# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Simulateur hors ligne de l'API TAXREF des statuts, pour les tests.

Il reproduit les comportements relevés sur https://taxref.mnhn.fr/api en décembre 2026 :

- une recherche sans résultat répond HTTP 404 ;
- « totalElements » compte toutes les lignes du périmètre demandé ;
- dans une même page, les lignes qui partagent (taxon, type, territoire, source, code)
  sont fusionnées : une seule est renvoyée, les autres manquent ;
- l'ordre des lignes est stable pour une même requête, mais dépend de la taille de page.

Les « fusions tenaces » simulent des lignes qu'aucune relecture ne fait réapparaître.
"""

import hashlib
import json
import math
from urllib.parse import parse_qs, urlsplit

from modele.erreurs import ErreurTaxref


def type_de(ligne: dict) -> str:
    """Renvoie le code du type de statut d'une ligne (fin de son lien statusType)."""
    return ligne["_links"]["statusType"]["href"].rstrip("/").rsplit("/", 1)[-1]


def cle_fusion(ligne: dict) -> tuple:
    """Renvoie les champs sur lesquels le serveur TAXREF fusionne les lignes d'une page."""
    return (
        ligne["taxon"]["id"],
        type_de(ligne),
        ligne["locationId"],
        ligne["sourceId"],
        ligne["statusCode"],
    )


def fabriquer_ligne(
    cd_ref: int,
    code_type: str,
    code: str,
    remarque=None,
    lieu=("TERFXFR", "France métropolitaine", "Territoire"),
    source: int = 1,
    nom: str | None = None,
) -> dict:
    """Construit une ligne au format de /status/search/lines."""
    nom = nom or f"Taxon {cd_ref}"
    return {
        "taxon": {
            "id": cd_ref,
            "scientificName": nom,
            "fullNameHtml": f"<i>{nom}</i>",
            "referenceId": cd_ref,
            "parentId": 1,
            "referenceNameHtml": f"<i>{nom}</i>",
        },
        "statusTypeName": code_type,
        "statusTypeGroup": "Groupe",
        "statusCode": code,
        "statusName": f"Libellé {code}",
        "statusRemarks": remarque,
        "locationId": lieu[0],
        "locationName": lieu[1],
        "locationAdminLevel": lieu[2],
        "sourceId": source,
        "source": f"Source {source}",
        "requestedLocationId": None,
        "listedName": None,
        "_links": {
            "taxon": {"href": f"https://taxref.mnhn.fr/api/taxa/{cd_ref}"},
            "statusType": {"href": f"https://taxref.mnhn.fr/api/status/types/{code_type}"},
            "location": {"href": f"https://taxref.mnhn.fr/api/locations/{lieu[0]}"},
            "bibliographicResource": {"href": f"https://taxref.mnhn.fr/api/sources/{source}"},
        },
    }


class FauxTaxref:
    """Remplace ``charger_url`` : appeler l'instance avec une adresse renvoie le JSON."""

    def __init__(
        self,
        lignes: list[dict],
        fusions_tenaces=(),
        noms=None,
        types_toujours_vides=(),
        sources=None,
        classes=None,
    ):
        """Garde les lignes de la base simulée et les particularités du cas testé.

        fusions_tenaces : clés de fusion (cle_fusion) dont aucune relecture ne fait
        réapparaître les lignes ; noms : le nom vernaculaire de chaque identifiant connu
        des fiches (/taxa) ; types_toujours_vides : les codes de type pour lesquels la
        recherche répond toujours HTTP 404 ; sources : pour chaque identifiant de source
        (entier), la réponse de /sources/{id}, ou une erreur à lever (ErreurTaxref) ;
        classes : la classe (className) de chaque identifiant connu des fiches, None pour
        une fiche sans classe.
        """
        self.lignes = list(lignes)
        self.fusions_tenaces = set(fusions_tenaces)
        self.types_toujours_vides = set(types_toujours_vides)
        self.noms = dict(noms or {})
        self.sources = dict(sources or {})
        self.classes = dict(classes or {})
        self.adresses: list[str] = []

    @staticmethod
    def _cle(ligne: dict) -> str:
        return json.dumps(ligne, sort_keys=True)

    def _ordonner(self, lignes: list[dict], graine: str) -> list[dict]:
        return sorted(
            lignes,
            key=lambda ligne: hashlib.sha1((graine + self._cle(ligne)).encode()).hexdigest(),
        )

    def _sans_tenaces(self, lignes: list[dict]) -> list[dict]:
        """Une fusion tenace ne laisse jamais apparaître qu'un seul représentant."""
        gardees, vues = [], set()
        for ligne in sorted(lignes, key=self._cle):
            cle = cle_fusion(ligne)
            if cle in self.fusions_tenaces:
                if cle in vues:
                    continue
                vues.add(cle)
            gardees.append(ligne)
        return gardees

    @staticmethod
    def _fusionner(page: list[dict]) -> list[dict]:
        gardees, vues = [], set()
        for ligne in page:
            if cle_fusion(ligne) not in vues:
                vues.add(cle_fusion(ligne))
                gardees.append(ligne)
        return gardees

    def __call__(self, url: str):
        self.adresses.append(url)
        decoupe = urlsplit(url)
        parametres = parse_qs(decoupe.query)
        chemin = decoupe.path.rstrip("/")
        if chemin == "/api/status/search/lines":
            return self._recherche(parametres)
        if chemin == "/api/taxa":
            return self._taxons(parametres)
        if chemin.startswith("/api/sources/"):
            return self._source(chemin.rsplit("/", 1)[-1])
        raise ErreurTaxref(404, "<!doctype html><title>404 | Not Found</title>")

    def _source(self, identifiant: str) -> dict:
        """Fiche d'une source : celle donnée au simulateur ; une source inconnue répond 404."""
        reponse = self.sources.get(int(identifiant))
        if reponse is None:
            raise ErreurTaxref(404, "<!doctype html><title>404 | Not Found</title>")
        if isinstance(reponse, Exception):
            raise reponse
        return reponse

    def recherches(self) -> list[dict]:
        """Paramètres des recherches de statuts déjà reçues."""
        return [
            parse_qs(urlsplit(url).query)
            for url in self.adresses
            if urlsplit(url).path.rstrip("/") == "/api/status/search/lines"
        ]

    def _recherche(self, p: dict) -> dict:
        identifiants = {int(x) for x in p.get("taxrefId", [])}
        code_type = p.get("statusTypeId", [None])[0]
        numero = int(p.get("page", ["1"])[0])
        taille = int(p.get("size", ["10"])[0])
        perimetre = [
            ligne
            for ligne in self.lignes
            if {ligne["taxon"]["id"], ligne["taxon"]["referenceId"]} & identifiants
            and (code_type is None or type_de(ligne) == code_type)
        ]
        if code_type in self.types_toujours_vides:
            perimetre = []
        if not perimetre:
            raise ErreurTaxref(404, "<!doctype html><title>404 | Not Found</title>")
        graine = f"{sorted(identifiants)}|{code_type}|{taille}"
        ordonnees = self._ordonner(self._sans_tenaces(perimetre), graine)
        page = ordonnees[(numero - 1) * taille : numero * taille]
        return {
            "_embedded": {"status": self._fusionner(page)},
            "page": {
                "size": taille,
                "totalElements": len(perimetre),
                "totalPages": math.ceil(len(perimetre) / taille),
                "number": numero,
            },
        }

    def _taxons(self, p: dict) -> dict:
        identifiants = [int(x) for x in p.get("taxrefIds", [])]
        connus = [i for i in identifiants if i in self.noms or i in self.classes]
        fiches = []
        for i in connus:
            fiche = {"id": i}
            if i in self.noms:
                fiche["frenchVernacularName"] = self.noms[i]
            if i in self.classes:
                fiche["className"] = self.classes[i]
            fiches.append(fiche)
        return {
            "_embedded": {"taxa": fiches},
            "page": {"number": 1, "totalPages": 1 if connus else 0, "totalElements": len(connus)},
        }
