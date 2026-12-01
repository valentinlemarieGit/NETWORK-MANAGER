# Construit l'exécutable Windows de Network Manager avec PyInstaller.
#
#   .\build.ps1
#
# Résultat :
#   dist\NetworkManager\NetworkManager.exe       application prête à lancer (dossier complet)
#   dist\NetworkManager-<version>-windows.zip    archive à publier dans les Releases GitHub
#
# PyInstaller rassemble l'interpréteur Python, les bibliothèques (Qt…) et le code de
# l'application : l'utilisateur final n'a RIEN à installer.

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$version = (Select-String -Path pyproject.toml -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
Write-Host "Construction de Network Manager $version..." -ForegroundColor Cyan

uv sync --frozen

# --windowed       : pas de fenêtre de console noire derrière l'application
# --onedir         : un dossier (démarrage rapide) plutôt qu'un unique .exe à décompresser à chaque lancement
# --collect-data   : embarque les fichiers non Python du paquet (SQL, QSS, icônes, base OUI)
# --exclude-module : modules Qt inutiles, pour réduire la taille
uv run pyinstaller --noconfirm --clean --windowed --onedir `
    --name NetworkManager `
    --icon src\network_manager\resources\app.ico `
    --paths src `
    --collect-data network_manager `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.QtMultimedia `
    --exclude-module tkinter `
    src\network_manager\__main__.py

$archive = "dist\NetworkManager-$version-windows.zip"
if (Test-Path $archive) { Remove-Item $archive }
Compress-Archive -Path dist\NetworkManager -DestinationPath $archive

$size = [math]::Round((Get-Item $archive).Length / 1MB, 1)
Write-Host "Terminé : $archive ($size Mo)" -ForegroundColor Green
