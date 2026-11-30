@echo off
REM Double-clic = installe tout ce qu'il faut pour developper FLUX sur ce poste.
REM   Python : backend\requirements-dev.txt (backend + tests + PyInstaller) dans le Python
REM            que FLUX_DEV.bat utilise (python du PATH). Jamais le Python d'un logiciel
REM            (Nuke, Houdini, Maya...) : usd-core casserait son pxr.
REM   Node   : npm ci (package-lock.json), puis le tampon lu par FLUX_DEV.bat.
REM   Kitsu  : Docker Desktop (winget, fenetre administrateur a accepter) puis l'image
REM            cgwire/cgwire dans le conteneur flux-kitsu (http://localhost:8080), pour
REM            tester le provider Kitsu contre un vrai Zou (PRODUCT_GOAL etape 3a).
REM Les parties sont independantes : un echec de l'une n'empeche pas les autres.
REM N'installe ni Python ni Node eux-memes : il dit quoi installer s'ils manquent.
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set "PY_OK=1"
set "NODE_OK=1"
set "KITSU_OK=1"
set "KITSU_IMAGE=cgwire/cgwire"
set "KITSU_NAME=flux-kitsu"
set "KITSU_PORT=8080"

echo ============================================
echo   FLUX Pipeline - INSTALL DEV
echo   dependances Python + Node + Kitsu local
echo ============================================

REM -- 1. Choisir le Python ---------------------------------------------------
set "PY="
set "PATH_PY="
for /f "delims=" %%P in ('where python 2^>nul') do (
    if not defined PATH_PY set "PATH_PY=%%P"
    if not defined PY call :try_python "%%P"
)
if not defined PY (
    for %%V in (-3.13 -3) do (
        if not defined PY (
            for /f "delims=" %%E in ('py %%V -c "import sys; print(sys.executable)" 2^>nul') do call :try_python "%%E"
        )
    )
)
if not defined PY (
    echo.
    echo [ERREUR] Aucun Python 3.11 ou plus avec pip, hors logiciel, trouve.
    echo          Installe Python 3.13 : winget install Python.Python.3.13
    echo          puis coche "Add python.exe to PATH" et relance ce script.
    set "PY_OK=0"
    goto :node
)
echo [python] !PY!
for /f "delims=" %%E in ('call "!PY!" -c "import sys; print(sys.executable, sys.version.split()[0])"') do echo [python] interpreteur reel : %%E
if /i not "!PY!"=="!PATH_PY!" (
    echo [ATTENTION] Le python du PATH est : !PATH_PY!
    echo             FLUX_DEV.bat lance le python du PATH : mets !PY!
    echo             en premier dans le PATH, sinon le backend ne demarrera pas.
)

REM -- 2. Dependances Python --------------------------------------------------
echo.
echo [python] pip install -r backend\requirements-dev.txt ...
"!PY!" -m pip install --upgrade pip
"!PY!" -m pip install -r "backend\requirements-dev.txt"
if errorlevel 1 (
    echo [ERREUR] pip a echoue, voir ci-dessus. On continue avec Node.
    set "PY_OK=0"
)

REM -- 3. Dependances Node ----------------------------------------------------
:node
echo.
where npm >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Node.js / npm introuvable.
    echo          Installe Node LTS : winget install OpenJS.NodeJS.LTS
    echo          puis relance ce script dans une nouvelle fenetre.
    set "NODE_OK=0"
    goto :kitsu
)
for /f "delims=" %%N in ('node --version 2^>nul') do echo [node] node %%N
echo [node] npm ci ...
call npm ci
if errorlevel 1 (
    echo [node] npm ci a echoue, essai avec npm install ...
    call npm install
    if errorlevel 1 (
        echo [ERREUR] npm install a echoue. FLUX tourne-t-il encore ? Ferme-le et relance.
        set "NODE_OK=0"
        goto :kitsu
    )
)
copy /y "package-lock.json" "node_modules\.flux_lock_stamp" >nul

REM -- 4. Kitsu local (Docker + cgwire/cgwire) ----------------------------------
:kitsu
echo.
where docker >nul 2>&1
if errorlevel 1 (
    echo [kitsu] Docker absent : installation de Docker Desktop ^(accepte la fenetre administrateur^) ...
    winget install --id Docker.DockerDesktop -e --source winget --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [ERREUR] Installation de Docker Desktop echouee ^(fenetre administrateur refusee ?^).
        set "KITSU_OK=0"
        goto :check
    )
    echo [kitsu] Docker Desktop installe. Redemarre la session Windows si on te le demande,
    echo         lance Docker Desktop une fois, puis relance ce script pour l'image Kitsu.
    set "KITSU_OK=0"
    goto :check
)
docker info >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Docker est installe mais le moteur ne repond pas : lance Docker Desktop,
    echo          attends "Engine running", puis relance ce script.
    set "KITSU_OK=0"
    goto :check
)
echo [kitsu] docker pull !KITSU_IMAGE! ...
docker pull !KITSU_IMAGE!
if errorlevel 1 (
    echo [ERREUR] docker pull a echoue, voir ci-dessus.
    set "KITSU_OK=0"
    goto :check
)
docker container inspect !KITSU_NAME! >nul 2>&1
if errorlevel 1 (
    echo [kitsu] creation du conteneur !KITSU_NAME! sur le port !KITSU_PORT! ...
    REM MAIL_CHECK_DELIVERABILITY=False : sans lui Zou refuse les emails de test, domaine example.com
    docker run -d --name !KITSU_NAME! -e MAIL_CHECK_DELIVERABILITY=False -p !KITSU_PORT!:80 !KITSU_IMAGE!
    if errorlevel 1 (
        echo [ERREUR] docker run a echoue ^(port !KITSU_PORT! deja pris ?^).
        set "KITSU_OK=0"
        goto :check
    )
) else (
    echo [kitsu] conteneur !KITSU_NAME! deja cree, demarrage ...
    docker start !KITSU_NAME! >nul
)
echo [kitsu] Kitsu : http://localhost:!KITSU_PORT! ^(identifiants par defaut : doc de l'image cgwire/cgwire^)

REM -- 5. Verification --------------------------------------------------------
:check
echo.
if "!PY_OK!"=="1" (
    echo [check] imports Python ...
    "!PY!" -c "import fastapi, uvicorn, yaml, pydantic, jsonschema, pxr, OpenImageIO, numpy, fast_simplification, PyInstaller; from fastapi.testclient import TestClient; print('ok')"
    if errorlevel 1 (
        echo [ERREUR] Un module Python manque, voir ci-dessus.
        set "PY_OK=0"
    )
)
if "!NODE_OK!"=="1" (
    echo [check] TypeScript ...
    call npx --no-install tsc --version
    if errorlevel 1 (
        echo [ERREUR] TypeScript absent de node_modules.
        set "NODE_OK=0"
    )
)

echo.
echo ============================================
if "!PY_OK!"=="1" (echo   Python : OK) else (echo   Python : ECHEC, voir les messages [ERREUR])
if "!NODE_OK!"=="1" (echo   Node   : OK) else (echo   Node   : ECHEC, voir les messages [ERREUR])
if "!KITSU_OK!"=="1" (echo   Kitsu  : OK, http://localhost:!KITSU_PORT!) else (echo   Kitsu  : A FINIR, voir les messages [kitsu]/[ERREUR] ^(facultatif pour FLUX natif^))
if "!PY_OK!!NODE_OK!"=="11" (
    echo   Installation terminee.
    echo   Lancer FLUX : FLUX_DEV.bat
    echo   Tests backend : cd backend puis python tests\run_tests.py
)
echo ============================================
echo Appuie sur une touche pour fermer.
pause >nul
if "!PY_OK!!NODE_OK!"=="11" exit /b 0
exit /b 1

REM -- %1 = python.exe candidat : garde-le si 3.11+, avec pip, et pas celui d'un logiciel --
:try_python
set "CAND=%~1"
echo "!CAND!" | findstr /i "Nuke Houdini Side.Effects Maya Autodesk Foundry Adobe Substance Blender Marvelous ZBrush Maxon Mari WindowsApps" >nul
if not errorlevel 1 (
    echo [python] ignore : !CAND! ^(Python d'un logiciel ou raccourci du Store^)
    exit /b 0
)
"!CAND!" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
    echo [python] ignore : !CAND! ^(version inferieure a 3.11^)
    exit /b 0
)
"!CAND!" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo [python] ignore : !CAND! ^(pas de pip, sans doute le venv d'un autre outil^)
    exit /b 0
)
set "PY=!CAND!"
exit /b 0
