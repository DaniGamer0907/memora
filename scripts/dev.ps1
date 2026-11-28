<#
.SYNOPSIS
    Levanta backend (uvicorn, 127.0.0.1:8765) y frontend (Vite, 5173), cada uno
    en su propia ventana de PowerShell, y comprueba /health.
.DESCRIPTION
    El backend se lanza desde la raiz del repo para que las rutas relativas
    (.env, ./data/memora.sqlite3) se resuelvan ahi. Para parar, cierra las
    ventanas o pulsa Ctrl+C en cada una.
.EXAMPLE
    .\scripts\dev.ps1
.EXAMPLE
    .\scripts\dev.ps1 -BackendOnly -Reload
#>
[CmdletBinding()]
param(
    [switch]$BackendOnly,
    [switch]$FrontendOnly,
    # Anade --reload a uvicorn (recarga al guardar archivos .py).
    [switch]$Reload,
    # Segundos maximos esperando a que /health responda.
    [int]$HealthTimeoutSec = 30
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\_common.ps1"

if ($BackendOnly -and $FrontendOnly) {
    Stop-WithError "Usa -BackendOnly o -FrontendOnly, no los dos."
}

$doBackend = -not $FrontendOnly
$doFrontend = -not $BackendOnly

if ($doBackend) {
    Assert-BackendDir
    Assert-Venv
}
if ($doFrontend) {
    Assert-DesktopDir
    Assert-Command 'npm' 'Instala Node.js 22 LTS y reabre la terminal.'
    if (-not (Test-Path (Join-Path $DesktopDir 'node_modules'))) {
        Stop-WithError "No existe desktop\node_modules. Ejecuta primero: .\scripts\setup.ps1"
    }
}

# Abre una ventana nueva de PowerShell que ejecuta $Command y se queda abierta.
# Se usa -EncodedCommand para no pelear con comillas ni rutas con espacios.
function Start-DevWindow([string]$Title, [string]$WorkingDir, [string]$Command) {
    $full = "`$Host.UI.RawUI.WindowTitle = '$Title'; $Command"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($full))
    Start-Process -FilePath 'powershell.exe' -WorkingDirectory $WorkingDir `
        -ArgumentList @('-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encoded) | Out-Null
}

$healthUrl = "http://${BackendHost}:${BackendPort}/health"
$backendOk = $true

if ($doBackend) {
    if (Test-PortOpen $BackendPort) {
        # Puede ser un backend de MEMORA ya levantado, o un proceso ajeno.
        $isMemora = $false
        try {
            $probe = Invoke-WebRequest -Uri $healthUrl -UseBasicParsing -TimeoutSec 3
            $isMemora = ($probe.StatusCode -eq 200)
        } catch {
            $isMemora = $false
        }
        if ($isMemora) {
            Write-Host "AVISO: ya hay un backend respondiendo en el puerto $BackendPort; no se lanza otro." -ForegroundColor Yellow
        } else {
            $owner = 'desconocido'
            $conn = Get-NetTCPConnection -LocalPort $BackendPort -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($conn) {
                $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($conn.OwningProcess)" -ErrorAction SilentlyContinue
                if ($proc) {
                    $owner = "PID $($conn.OwningProcess) -> $($proc.CommandLine)"
                } else {
                    $owner = "PID $($conn.OwningProcess)"
                }
            }
            Stop-WithError "El puerto $BackendPort esta ocupado por otro proceso que no es MEMORA (/health no responde 200). Proceso: $owner. Cierralo y vuelve a ejecutar dev.ps1."
        }
    } else {
        if (-not (Test-Path $DataDir)) {
            New-Item -ItemType Directory -Path $DataDir | Out-Null
        }
        # Ruta absoluta de la BD para que no dependa del directorio de trabajo.
        # Solo si nadie la ha definido ya en el entorno.
        if (-not $env:MEMORA_DATABASE_PATH) {
            $env:MEMORA_DATABASE_PATH = Join-Path $DataDir 'memora.sqlite3'
        }

        $pythonQuoted = $VenvPython.Replace("'", "''")
        $uvicorn = "& '$pythonQuoted' -m uvicorn memora.main:app --host $BackendHost --port $BackendPort --no-access-log"
        if ($Reload) {
            $uvicorn = "$uvicorn --reload"
        }
        Write-Step "Lanzando backend en ventana nueva: uvicorn memora.main:app ($BackendHost`:$BackendPort)"
        Start-DevWindow 'MEMORA backend' $RepoRoot $uvicorn
    }

    Write-Step "Esperando a $healthUrl (maximo $HealthTimeoutSec s)"
    $backendOk = $false
    $deadline = (Get-Date).AddSeconds($HealthTimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $healthUrl -UseBasicParsing -TimeoutSec 3
            if ($resp.StatusCode -eq 200) {
                $backendOk = $true
                Write-Host "Backend OK: /health respondio 200 -> $($resp.Content)" -ForegroundColor Green
                break
            }
        } catch {
            Start-Sleep -Milliseconds 700
        }
    }
    if (-not $backendOk) {
        Write-Host "ERROR: /health no respondio 200 en $HealthTimeoutSec s. Mira el error en la ventana 'MEMORA backend'." -ForegroundColor Red
    }
}

if ($doFrontend) {
    if (Test-PortOpen $FrontendPort) {
        Write-Host "AVISO: el puerto $FrontendPort ya esta en uso; no se lanza otro Vite." -ForegroundColor Yellow
    } else {
        Write-Step "Lanzando frontend en ventana nueva: npm run dev (puerto $FrontendPort)"
        Start-DevWindow 'MEMORA frontend' $DesktopDir 'npm run dev'
    }
}

Write-Host ""
if ($doBackend) {
    Write-Host "  Backend  : http://${BackendHost}:${BackendPort}/docs"
}
if ($doFrontend) {
    Write-Host "  Frontend : http://localhost:$FrontendPort"
}
Write-Host "  Para parar: cierra las ventanas 'MEMORA backend' y 'MEMORA frontend'."

if (-not $backendOk) {
    exit 1
}
