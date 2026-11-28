<#
.SYNOPSIS
    PLACEHOLDER del benchmark A/B/C de MEMORA. El runner llega en el Sprint 5.
.DESCRIPTION
    Este script todavia NO ejecuta ningun benchmark y NO imprime metricas.
    Las metricas (Precision@K, Recall@K, Irrelevant Rate, Update Accuracy,
    Persistence Success, latencia) solo pueden salir del runner real, que
    escribira JSON/CSV en benchmarks\results\. Nunca se escriben a mano.

    P3 sustituye este placeholder en el Sprint 5 por la llamada al runner
    (backend\src\memora\benchmark\runner.py).
#>

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\_common.ps1"

Assert-BackendDir

Write-Host "bench.ps1 es un placeholder: el runner del benchmark llega en el Sprint 5." -ForegroundColor Yellow
Write-Host "No se ha ejecutado ningun benchmark y no hay metricas que mostrar."
Write-Host "Cuando exista el runner, los resultados se generaran en benchmarks\results\ (JSON/CSV)."

$runner = Join-Path $BackendDir 'src\memora\benchmark\runner.py'
if (Test-Path $runner) {
    Write-Host "Nota: ya existe $runner, pero este script aun no lo invoca. P3: conectalo aqui." -ForegroundColor Yellow
}

# Codigo distinto de 0 para que nadie tome esto por una ejecucion valida.
exit 1
