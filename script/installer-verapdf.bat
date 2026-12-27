@echo off
REM ============================================================================
REM  Installation de veraPDF pour TagWright (Java deja installe)
REM  ---------------------------------------------------------------------------
REM  Telecharge veraPDF, le decompresse et l'installe sans fenetre graphique,
REM  dans C:\veraPDF.
REM ============================================================================

setlocal enabledelayedexpansion
chcp 65001 >nul

echo.
echo ====================================================
echo   Installation de veraPDF pour TagWright
echo ====================================================
echo.

REM --- Verification rapide de Java -------------------------------------------
echo [1/4] Verification de Java...
java -version >nul 2>&1
if errorlevel 1 (
    echo.
    echo   ATTENTION : Java ne repond pas dans cette fenetre.
    echo   Si vous venez de l'installer, FERMEZ cette fenetre et ouvrez-en
    echo   une nouvelle, puis relancez ce script.
    echo.
    pause
    exit /b 1
)
echo       Java repond. OK.

REM --- Preparer les dossiers -------------------------------------------------
set "DOSSIER_TRAVAIL=%TEMP%\verapdf-setup"
set "DOSSIER_INSTALL=C:\veraPDF"
if exist "%DOSSIER_TRAVAIL%" rmdir /s /q "%DOSSIER_TRAVAIL%"
mkdir "%DOSSIER_TRAVAIL%"

REM --- Telecharger l'installateur --------------------------------------------
echo [2/4] Telechargement de veraPDF (peut prendre une minute)...
set "ZIP=%DOSSIER_TRAVAIL%\verapdf-installer.zip"
curl -L -o "%ZIP%" "https://software.verapdf.org/releases/verapdf-installer.zip"
if errorlevel 1 (
    echo   ERREUR : le telechargement a echoue. Verifiez votre connexion.
    pause
    exit /b 1
)
echo       Telecharge. OK.

REM --- Decompresser -----------------------------------------------------------
echo [3/4] Decompression...
powershell -NoProfile -Command "Expand-Archive -Force -LiteralPath '%ZIP%' -DestinationPath '%DOSSIER_TRAVAIL%'"
if errorlevel 1 (
    echo   ERREUR : la decompression a echoue.
    pause
    exit /b 1
)

REM  Trouver le jar de l'installateur (le nom contient le numero de version).
set "JAR="
for /r "%DOSSIER_TRAVAIL%" %%F in (verapdf-izpack-installer-*.jar) do set "JAR=%%F"
if "!JAR!"=="" (
    echo   ERREUR : installateur veraPDF introuvable apres decompression.
    pause
    exit /b 1
)
echo       Decompresse. OK.

REM --- Creer le fichier de configuration automatique -------------------------
set "CONFIG=%DOSSIER_TRAVAIL%\auto-install.xml"
(
echo ^<?xml version="1.0" encoding="UTF-8" standalone="no"?^>
echo ^<AutomatedInstallation langpack="eng"^>
echo     ^<com.izforge.izpack.panels.htmlhello.HTMLHelloPanel id="welcome"/^>
echo     ^<com.izforge.izpack.panels.target.TargetPanel id="install_dir"^>
echo         ^<installpath^>%DOSSIER_INSTALL%^</installpath^>
echo     ^</com.izforge.izpack.panels.target.TargetPanel^>
echo     ^<com.izforge.izpack.panels.packs.PacksPanel id="sdk_pack_select"^>
echo         ^<pack index="0" name="veraPDF GUI" selected="true"/^>
echo         ^<pack index="1" name="veraPDF Mac and *nix Scripts" selected="true"/^>
echo         ^<pack index="2" name="veraPDF Validation model" selected="false"/^>
echo         ^<pack index="3" name="veraPDF Documentation" selected="true"/^>
echo         ^<pack index="4" name="veraPDF Sample Plugins" selected="false"/^>
echo     ^</com.izforge.izpack.panels.packs.PacksPanel^>
echo     ^<com.izforge.izpack.panels.install.InstallPanel id="install"/^>
echo     ^<com.izforge.izpack.panels.finish.FinishPanel id="finish"/^>
echo ^</AutomatedInstallation^>
) > "%CONFIG%"

REM --- Lancer l'installation silencieuse -------------------------------------
echo [4/4] Installation de veraPDF dans %DOSSIER_INSTALL%...
java -jar "!JAR!" "%CONFIG%"
if errorlevel 1 (
    echo   ERREUR : l'installation a echoue.
    pause
    exit /b 1
)

echo.
echo ====================================================
echo   veraPDF est installe !
echo ====================================================
echo.
echo   L'executable a indiquer dans TagWright est :
echo.
echo       %DOSSIER_INSTALL%\verapdf.bat
echo.
echo   Dans TagWright, onglet "Validation PDF/UA" (touche F9), cliquez
echo   sur "Indiquer l'emplacement de veraPDF" et choisissez ce fichier.
echo.

REM  Verification finale : tester que verapdf repond.
if exist "%DOSSIER_INSTALL%\verapdf.bat" (
    echo   Verification : test de veraPDF...
    call "%DOSSIER_INSTALL%\verapdf.bat" --version
) else (
    echo   ATTENTION : verapdf.bat introuvable dans %DOSSIER_INSTALL%.
    echo   Verifiez le dossier d'installation.
)

echo.
pause
endlocal
