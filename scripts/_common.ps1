# Funciones compartidas por los scripts de MEMORA. No se ejecuta directamente:
# cada script lo carga con  . "$PSScriptRoot\_common.ps1"
# Compatible con Windows PowerShell 5.1. Mensajes en ASCII a proposito:
# PowerShell 5.1 lee los .ps1 sin BOM como ANSI y romperia las tildes.

$RepoRoot    = Split-Path -Parent $PSScriptRoot
$BackendDir  = Join-Path $RepoRoot 'backend'
$DesktopDir  = Join-Path $RepoRoot 'desktop'
$DataDir     = Join-Path $RepoRoot 'data'
$VenvDir     = Join-Path $BackendDir '.venv'
$VenvPython  = Join-Path $VenvDir 'Scripts\python.exe'
$BackendHost = '127.0.0.1'
$BackendPort = 8765
$FrontendPort = 5173

function Write-Step([string]$Message) {
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Stop-WithError([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 1
}

function Assert-BackendDir {
    if (-not (Test-Path (Join-Path $BackendDir 'pyproject.toml'))) {
        Stop-WithError "No existe backend\pyproject.toml en $RepoRoot. Falta la carpeta backend/ (la crea P1 en el Sprint 0). Haz 'git pull' o espera al merge del scaffold."
    }
}

function Assert-DesktopDir {
    if (-not (Test-Path (Join-Path $DesktopDir 'package.json'))) {
        Stop-WithError "No existe desktop\package.json en $RepoRoot. Falta la carpeta desktop/ (la crea P2 en el Sprint 0). Haz 'git pull' o espera al merge del scaffold."
    }
}

function Assert-Venv {
    if (-not (Test-Path $VenvPython)) {
        Stop-WithError "No existe el entorno virtual backend\.venv. Ejecuta primero: .\scripts\setup.ps1"
    }
}

function Assert-Command([string]$Name, [string]$Hint) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Stop-WithError "No se encuentra '$Name' en el PATH. $Hint"
    }
}

# Los ejecutables nativos no lanzan excepciones: hay que mirar $LASTEXITCODE.
function Assert-LastExit([string]$What) {
    if ($LASTEXITCODE -ne 0) {
        Stop-WithError "$What fallo (codigo de salida $LASTEXITCODE)."
    }
}

function Test-PortOpen([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $client.Connect('127.0.0.1', $Port)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}
