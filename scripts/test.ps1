<#
.SYNOPSIS
    Ejecuta los tests del backend con pytest (backend\tests).
.DESCRIPTION
    Los argumentos extra se pasan tal cual a pytest. El codigo de salida es el
    de pytest, para poder usarlo como criterio de "hecho" de cada sprint.
.EXAMPLE
    .\scripts\test.ps1
.EXAMPLE
    .\scripts\test.ps1 -k policy -x
.EXAMPLE
    .\scripts\test.ps1 tests\test_demo_scenarios.py -v
#>

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\_common.ps1"

Assert-BackendDir
Assert-Venv

if (-not (Test-Path (Join-Path $BackendDir 'tests'))) {
    Stop-WithError "No existe backend\tests. Aun no hay tests que ejecutar."
}

Write-Step "pytest en backend\ $args"
Push-Location $BackendDir
try {
    & $VenvPython -m pytest @args
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}

if ($code -eq 0) {
    Write-Host "Tests en verde." -ForegroundColor Green
} else {
    Write-Host "pytest termino con codigo $code (5 = no se recogio ningun test)." -ForegroundColor Red
}
exit $code
