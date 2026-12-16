# -*- mode: python ; coding: utf-8 -*-
# Recette de fabrication de l'exécutable dist\Statuthèque.exe.
# Lancée par construire_exe.bat ; PyInstaller lit ce fichier comme un script Python.
import os
import sys

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct,
    VSVersionInfo,
)

sys.path.insert(0, SPECPATH)  # dossier de ce fichier, pour lire modele/version.py
from modele.version import VERSION

# Fichiers de Qt (PyQt5) inutiles au programme, qui n'affiche que des fenêtres
# classiques. PyInstaller les embarque par défaut ; les retirer allège l'exécutable.
# Si une fenêtre ne s'affiche plus, ou si un fichier .dll est signalé manquant,
# retirer son nom de cette liste et refabriquer l'exécutable.
FICHIERS_QT_INUTILES = {
    # Rendu 3D (OpenGL), dont un moteur de secours de 20 Mo
    "opengl32sw.dll", "d3dcompiler_47.dll", "libglesv2.dll", "libegl.dll",
    # Affichage du programme dans un navigateur web (qwebgl) et ce qu'il entraîne
    "qwebgl.dll", "qt5quick.dll", "qt5qml.dll", "qt5qmlmodels.dll",
    "qt5websockets.dll", "qt5network.dll",
    # Linux, et écrans tactiles en réseau
    "qxdgdesktopportal.dll", "qt5dbus.dll", "qtuiotouchplugin.dll",
    # Affichage sans écran
    "qminimal.dll", "qoffscreen.dll",
    # Lecture d'images : les fenêtres du programme n'en contiennent pas. qico.dll est
    # gardé : il lit l'icône des fenêtres (ressources/statutheque.ico, voir main.py).
    "qgif.dll", "qicns.dll", "qjpeg.dll", "qsvg.dll", "qtga.dll",
    "qtiff.dll", "qwbmp.dll", "qwebp.dll", "qsvgicon.dll", "qt5svg.dll",
}
# Traductions de Qt : jamais chargées par le programme.
DOSSIER_TRADUCTIONS_QT = os.path.join("Qt5", "translations")
# Données des fuseaux horaires, embarquées avec pandas : le programme n'en utilise pas.
FUSEAUX_HORAIRES = (os.path.join("pytz", "zoneinfo"), os.path.join("tzdata", "zoneinfo"))


def garder(fichier):
    """Vrai si ce fichier doit être mis dans l'exécutable."""
    chemin_dans_exe = os.path.normpath(fichier[0])
    return (os.path.basename(chemin_dans_exe).lower() not in FICHIERS_QT_INUTILES
            and DOSSIER_TRADUCTIONS_QT not in chemin_dans_exe
            and not chemin_dans_exe.startswith(FUSEAUX_HORAIRES))


# Propriétés de l'exécutable (clic droit, Propriétés, Détails). Windows attend une version
# en quatre nombres (1.0.0.0) ; 040C et 04B0 : français, texte Unicode.
NUMERO_VERSION = (*(int(nombre) for nombre in VERSION.split(".")), 0, 0, 0)[:4]
PROPRIETES = VSVersionInfo(
    ffi=FixedFileInfo(filevers=NUMERO_VERSION, prodvers=NUMERO_VERSION),
    kids=[
        StringFileInfo([StringTable("040C04B0", [
            StringStruct("FileDescription", "Statuthèque"),
            StringStruct("FileVersion", VERSION),
            StringStruct("LegalCopyright",
                         "Copyright (C) 2025-2026 Elisa Fage - Licence GNU GPL v3 ou ultérieure"),
            StringStruct("OriginalFilename", "Statuthèque.exe"),
            StringStruct("ProductName", "Statuthèque"),
            StringStruct("ProductVersion", VERSION),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x040C, 0x04B0])]),
    ],
)

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    # Icône des fenêtres, lue par main.py ; celle du fichier .exe est donnée par icon=.
    datas=[(os.path.join(SPECPATH, "ressources", "statutheque.ico"), "ressources")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # tkinter, matplotlib, scipy : sécurité, au cas où elles seraient installées.
    # sqlite3 (base de données) et pydoc_data (aide de Python) : inutiles au programme.
    excludes=['tkinter', 'matplotlib', 'scipy', 'sqlite3', '_sqlite3', 'pydoc_data'],
    noarchive=False,
    optimize=0,
)
a.binaries = [f for f in a.binaries if garder(f)]
a.datas = [f for f in a.datas if garder(f)]
pyz = PYZ(a.pure)

# Un seul fichier .exe, avec la console qui affiche les étapes du traitement.
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Statuthèque',
    icon=os.path.join(SPECPATH, "ressources", "statutheque.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # Pas de compression UPX : elle provoque souvent de fausses alertes antivirus.
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=PROPRIETES,
)
