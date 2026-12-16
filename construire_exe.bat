@echo off
rem Fabrique l'exécutable dist\Statuthèque.exe à partir de main.py, puis
rem dist\Statuthèque.zip, à diffuser : l'exécutable, le mode d'emploi et les licences.
rem
rem Il utilise seulement les bibliothèques du dossier .venv (voir requirements.txt),
rem pour ne pas embarquer les bibliothèques inutiles installées dans le Python
rem principal de l'ordinateur (scipy, matplotlib...), qui alourdissaient l'exécutable.
rem
rem Utilisation : double-clic sur ce fichier, ou dans un terminal : construire_exe.bat

rem Affiche correctement les accents des messages ci-dessous.
chcp 65001 > nul
rem Se place dans le dossier de ce fichier, d'où qu'on le lance.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" goto pas_de_venv

echo Fabrication de dist\Statuthèque.exe : cela prend quelques minutes...
echo.
rem La recette (un seul fichier .exe, console, fichiers inutiles retirés)
rem est dans Statutheque.spec ; build : fichiers de travail, dist : exécutable produit.
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --distpath dist --workpath build Statutheque.spec
if errorlevel 1 goto echec

rem Réunit l'exécutable, le mode d'emploi et les licences dans le zip à diffuser.
".venv\Scripts\python.exe" -B outils\preparer_diffusion.py
if errorlevel 1 goto echec

echo.
echo Terminé : l'exécutable est dist\Statuthèque.exe
echo Pour le diffuser, donner dist\Statuthèque.zip : il contient aussi le mode d'emploi et les licences.
pause
exit /b 0

:pas_de_venv
echo Le dossier .venv est introuvable.
echo Pour le créer, ouvrez un terminal dans ce dossier et tapez :
echo     python -m venv .venv
echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
pause
exit /b 1

:echec
echo.
echo La fabrication a échoué : lisez les messages ci-dessus.
pause
exit /b 1
