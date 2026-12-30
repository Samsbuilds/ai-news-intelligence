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
fc /b requirements.txt venv\pret.txt >nul 2>nul
if errorlevel 1 (
  echo Installation, quelques minutes...
  %PY% -m venv venv
  venv\Scripts\python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo L'installation a echoue. Verifie ta connexion Internet puis relance ce fichier.
    pause
    exit /b 1
  )
  copy /y requirements.txt venv\pret.txt >nul
)
venv\Scripts\python serveur.py
pause
