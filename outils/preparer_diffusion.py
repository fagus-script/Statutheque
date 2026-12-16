# Statuthèque - Copyright (C) 2025-2026  Elisa Fage
# Licence GNU GPL, version 3 ou ultérieure, sans garantie : voir main.py et LICENSE.
"""Prépare dist/Statuthèque.zip, le fichier à diffuser.

Lancé par construire_exe.bat après la fabrication de l'exécutable. Le zip contient quatre
fichiers, et jamais autre chose :
    Statuthèque.exe ;
    LISEZ-MOI.txt : le mode d'emploi, en texte simple, lisible dans le Bloc-notes ;
    LICENSE.txt : la licence du programme ;
    LICENCES_BIBLIOTHEQUES.txt : les licences de Python et des bibliothèques embarquées,
        que leurs auteurs demandent de joindre au programme.

Les bibliothèques sont retrouvées d'après le contenu de l'exécutable. Si l'une d'elles est
inconnue ou n'a pas de texte de licence, aucun zip n'est créé et un message l'explique.
"""

import platform
import sys
import zipfile
from importlib.metadata import Distribution, distribution, packages_distributions
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader

RACINE = Path(__file__).resolve().parent.parent
EXECUTABLE = RACINE / "dist" / "Statuthèque.exe"
ZIP = RACINE / "dist" / "Statuthèque.zip"
LISEZ_MOI = RACINE / "LISEZ-MOI.txt"
LICENCE_PROGRAMME = RACINE / "LICENSE"
LICENCE_PYTHON = Path(sys.base_prefix) / "LICENSE.txt"

# Présents dans l'exécutable sans être des bibliothèques à citer : les dossiers du
# programme (ressources : l'icône des fenêtres), et un fichier de PyInstaller (dont la
# licence permet de le distribuer ainsi).
SANS_LICENCE_A_JOINDRE = {"controleur", "main", "modele", "ressources", "vue", "_pyi_rth_utils"}

# Début du nom des fichiers de licence, dans les informations de chaque bibliothèque.
NOMS_LICENCES = ("LICENSE", "LICENCE", "COPYING", "NOTICE", "AUTHORS")

# Bibliothèques installées sans leur texte de licence : où le trouver.
LICENCES_SANS_FICHIER = {
    "PyQt5": (
        "PyQt5 est distribué par Riverbank Computing Limited selon la licence GNU GPL, "
        "version 3.\nTexte complet : fichier LICENSE.txt, joint."
    ),
}

# Code source, quand il n'est pas sur la page PyPI de la bibliothèque.
SOURCES = {"PyQt5-Qt5": "https://download.qt.io/archive/qt/5.15/5.15.2/single/"}

SEPARATION = "=" * 80


def contenu_executable(executable: Path) -> set[str]:
    """Liste les modules et dossiers de premier niveau embarqués dans l'exécutable.

    Paramètres :
        executable : le fichier .exe fabriqué par PyInstaller.

    Renvoie :
        Les noms de premier niveau (« pandas » pour pandas.core et pandas.libs).
    """
    archive = CArchiveReader(str(executable))
    noms = set()
    for nom in archive.toc:
        if nom.lower().endswith(".pyz"):  # les modules Python, réunis dans une archive
            noms.update(archive.open_embedded_archive(nom).toc)
        elif "\\" in nom or "/" in nom:
            noms.add(nom.replace("/", "\\").split("\\")[0])
    return {nom.split(".")[0] for nom in noms}


def bibliotheques_embarquees(noms: set[str]) -> list[Distribution]:
    """Retrouve les bibliothèques installées qui correspondent au contenu de l'exécutable.

    Paramètres :
        noms : les noms de premier niveau (contenu_executable).

    Renvoie :
        Les bibliothèques, par ordre alphabétique, sans la bibliothèque standard de Python.

    Lève :
        ValueError : un nom ne correspond à aucune bibliothèque installée.
    """
    installees = packages_distributions()
    a_citer = noms - set(sys.stdlib_module_names) - SANS_LICENCE_A_JOINDRE
    inconnus = sorted(nom for nom in a_citer if nom not in installees)
    if inconnus:
        raise ValueError(
            f"Contenu de l'exécutable sans bibliothèque connue : {', '.join(inconnus)}."
        )
    trouvees = {bibliotheque for nom in a_citer for bibliotheque in installees[nom]}
    return [distribution(nom) for nom in sorted(trouvees, key=str.lower)]


def licence_bibliotheque(bibliotheque: Distribution) -> str:
    """Renvoie le texte de licence d'une bibliothèque, lu dans ses fichiers installés.

    Lève :
        ValueError : aucun texte de licence n'a été trouvé.
    """
    nom = bibliotheque.metadata["Name"]
    textes = [
        fichier.locate().read_text(encoding="utf-8", errors="replace").strip()
        for fichier in bibliotheque.files or []
        # Seulement ses informations (.dist-info) : le reste répète la même licence.
        if ".dist-info" in fichier.parts[0] and fichier.name.upper().startswith(NOMS_LICENCES)
    ]
    if not textes and nom in LICENCES_SANS_FICHIER:
        textes = [LICENCES_SANS_FICHIER[nom]]
    if not any(textes):
        raise ValueError(f"Aucun texte de licence trouvé pour la bibliothèque {nom}.")
    return "\n\n".join(textes)


def partie(nom: str, version: str, source: str, licence: str) -> str:
    """Met en forme la licence d'une bibliothèque, sous un titre encadré."""
    titre = f"{SEPARATION}\n{nom} {version}\nCode source : {source}\n{SEPARATION}"
    return f"{titre}\n\n{licence.strip()}"


def texte_licences(bibliotheques: list[Distribution], licence_python: str) -> str:
    """Réunit les licences de Python et des bibliothèques en un seul texte.

    Paramètres :
        bibliotheques : les bibliothèques embarquées (bibliotheques_embarquees).
        licence_python : le texte de licence de Python.
    """
    presentation = (
        f"Licences de Python et des bibliothèques contenues dans {EXECUTABLE.name}.\n"
        "La licence du programme lui-même est dans LICENSE.txt.\n"
        "Chaque partie indique où trouver le code source."
    )
    source_python = "https://www.python.org/downloads/source/"
    parties = [presentation]
    parties.append(partie("Python", platform.python_version(), source_python, licence_python))
    for bibliotheque in bibliotheques:
        nom, version = bibliotheque.metadata["Name"], bibliotheque.version
        source = SOURCES.get(nom, f"https://pypi.org/project/{nom}/{version}/")
        parties.append(partie(nom, version, source, licence_bibliotheque(bibliotheque)))
    return "\n\n\n".join(parties) + "\n"


def creer_zip(
    chemin_zip: Path, executable: Path, lisez_moi: Path, licence: Path, licences: str
) -> None:
    """Crée le zip à diffuser, avec quatre fichiers désignés un par un.

    Aucun dossier n'est copié : un fichier posé à côté de l'exécutable, comme
    bareme_enjeux.json, ne peut pas s'y retrouver.

    Paramètres :
        chemin_zip : le zip à créer ; un zip du même nom est remplacé.
        executable : l'exécutable.
        lisez_moi : le mode d'emploi (LISEZ-MOI.txt), copié tel quel.
        licence : le fichier de licence du programme.
        licences : le texte des licences des bibliothèques (texte_licences).
    """
    with zipfile.ZipFile(chemin_zip, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(executable, executable.name)
        archive.write(lisez_moi, "LISEZ-MOI.txt")
        archive.write(licence, "LICENSE.txt")
        # Fins de ligne Windows : lisible dans le Bloc-notes, même ancien.
        archive.writestr("LICENCES_BIBLIOTHEQUES.txt", "\r\n".join(licences.splitlines()))


def main() -> None:
    """Crée dist/Statuthèque.zip à partir de l'exécutable qui vient d'être fabriqué."""
    # Un ancien zip ne doit pas passer pour le nouveau si la préparation échoue.
    ZIP.unlink(missing_ok=True)
    bibliotheques = bibliotheques_embarquees(contenu_executable(EXECUTABLE))
    licences = texte_licences(bibliotheques, LICENCE_PYTHON.read_text(encoding="utf-8"))
    creer_zip(ZIP, EXECUTABLE, LISEZ_MOI, LICENCE_PROGRAMME, licences)
    print(f"Licences jointes : Python et {len(bibliotheques)} bibliothèques.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as erreur:
        sys.exit(f"Le fichier à diffuser n'a pas été créé. {erreur}")
