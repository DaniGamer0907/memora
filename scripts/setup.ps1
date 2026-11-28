<#
.SYNOPSIS
    Prepara el entorno de desarrollo de MEMORA: venv + backend + frontend.
.DESCRIPTION
    Crea backend\.venv, instala el backend en modo editable (pip install -e .[dev])
    e instala las dependencias del frontend (npm install en desktop\).
    No instala software de sistema (Rust, Build Tools, Ollama): ver
    docs\09_GUIA_SPRINTS_EQUIPO.md.
.EXAMPLE
    .\scripts\setup.ps1
.EXAMPLE
    .\scripts\setup.ps1 -BackendOnly
#>
[CmdletBinding()]
param(
    [switch]$BackendOnly,
    [switch]$FrontendOnly
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\_common.ps1"

if ($BackendOnly -and $FrontendOnly) {
    Stop-WithError "Usa -BackendOnly o -FrontendOnly, no los dos."
}

$doBackend = -not $FrontendOnly
$doFrontend = -not $BackendOnly

# Se comprueba todo antes de instalar nada, para fallar pronto.
if ($doBackend) {
    Assert-BackendDir
    Assert-Command 'python' 'Instala Python 3.13 y reabre la terminal.'
}
if ($doFrontend) {
    Assert-DesktopDir
    Assert-Command 'npm' 'Instala Node.js 22 LTS y reabre la terminal.'
}

if (-not (Test-Path $DataDir)) {
    Write-Step "Creando carpeta data\ (la BD SQLite no se versiona)"
    New-Item -ItemType Directory -Path $DataDir | Out-Null
}

if ($doBackend) {
    if (Test-Path $VenvPython) {
        Write-Step "Ya existe backend\.venv, se reutiliza"
    } else {
        Write-Step "Creando entorno virtual en backend\.venv"
        python -m venv $VenvDir
        Assert-LastExit 'python -m venv'
    }

    Write-Step "Instalando backend: pip install -e .[dev]"
    Push-Location $BackendDir
    try {
        & $VenvPython -m pip install --upgrade pip
        Assert-LastExit 'La actualizacion de pip'
        & $VenvPython -m pip install -e '.[dev]'
        Assert-LastExit 'pip install -e .[dev]'
    } finally {
        Pop-Location
    }
}

if ($doFrontend) {
    Write-Step "Instalando frontend: npm install en desktop\"
    Push-Location $DesktopDir
    try {
        npm install
        Assert-LastExit 'npm install'
    } finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host "Setup terminado." -ForegroundColor Green
Write-Host "  Levantar todo : .\scripts\dev.ps1"
Write-Host "  Tests         : .\scripts\test.ps1"
