@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py) || (set PY=python)
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python n'est pas installe. Telecharge-le sur https://www.python.org/downloads/
  echo et coche "Add Python to PATH" pendant l'installation.
  pause
  exit /b 1
)
if not exist venv\pret.txt (
  echo Premiere installation, quelques minutes...
  %PY% -m venv venv
  venv\Scripts\python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo L'installation a echoue. Verifie ta connexion Internet puis relance ce fichier.
    pause
    exit /b 1
  )
  echo ok> venv\pret.txt
)
venv\Scripts\python serveur.py
pause
