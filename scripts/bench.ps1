<#
.SYNOPSIS
    Benchmark A/B/C reproducible de MEMORA (docs/07). Ejecuta el runner real del backend.
.DESCRIPTION
    Llama a `python -m memora.benchmark` con el venv del backend. El runner usa bases de datos
    temporales (nunca data\memora.sqlite3) y escribe JSON y CSV en benchmarks\results\.
    Las metricas solo salen del runner: este script no escribe ninguna cifra.
.PARAMETER TopK
    K para Precision@K y Recall@K (1-50). Por defecto 5.
.PARAMETER Strategies
    Modos a ejecutar separados por comas: A, B, C. Por defecto A,B,C.
.PARAMETER NoWrite
    No escribe archivos en benchmarks\results\; solo imprime la tabla.
.EXAMPLE
    .\scripts\bench.ps1
.EXAMPLE
    .\scripts\bench.ps1 -TopK 3 -Strategies B,C
#>
param(
    [int]$TopK = 5,
    [string]$Strategies = 'A,B,C',
    [switch]$NoWrite
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\_common.ps1"

Assert-BackendDir
Assert-Venv

$cliArgs = @('--top-k', "$TopK", '--strategies', $Strategies)
if ($NoWrite) { $cliArgs += '--no-write' }

Write-Step "Benchmark A/B/C (runner del backend), K=$TopK, modos=$Strategies"
$env:PYTHONPATH = Join-Path $BackendDir 'src'
Push-Location $BackendDir
try {
    & $VenvPython -m memora.benchmark @cliArgs
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}

if ($code -eq 0) {
    Write-Host "Benchmark terminado. Resultados en $(Join-Path $RepoRoot 'benchmarks\results')." -ForegroundColor Green
} else {
    Write-Host "El benchmark termino con codigo $code." -ForegroundColor Red
}
exit $code
