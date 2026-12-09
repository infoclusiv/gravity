# Fase 4 — Auditoría por índice

## Hito reportado

63/63 pruebas. Inventario v2: 943 candidatos (938 con archivos, 29 históricos ausentes de exchangeInfo), cuatro contratos con vencimiento separados. Piloto: 72 previstos, 62 descargados y normalizados, 10 HTTP 404, 1.442 velas, 62 grillas completas, cero duplicados y errores. Plan total: 16.974 archivos (12.259 mensuales + 4.715 diarios), 312 días requeridos. No se acredita elegibilidad.

## Ejecutar

~~~powershell
Set-Location "$HOME\Downloads\gravity\gravity"
git pull --ff-only origin main
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe batch-init --plan reports/universe-full-plan.csv --state data/batch/universe-full.sqlite3
.\.venv\Scripts\gravity.exe batch-index-audit --state data/batch/universe-full.sqlite3 --limit 10
~~~

El piloto usa el mismo journal del lote completo. No reiniciar ni borrar. Agrupa por prefijo de símbolo/partición; máximo 1.886 grupos para este plan, con paginación si hace falta. Solo los ZIP enumerados exactamente en una cadena completa se marcan available (sin código HTTP de HEAD). No se marca ausencia por índice negativo; quedan pendientes para HEAD. Los XML se conservan comprimidos en SQLite con URL, hash y fecha. Cada grupo se confirma de forma transaccional; interrupción revierte solo el grupo actual. Repetir comando sin límite para continuar. --retry-errors repite grupos fallidos, o usar auditoría normal para pendientes. No ejecutar dos procesos sobre el mismo journal simultáneamente.

Tras verificar piloto:

~~~powershell
.\.venv\Scripts\gravity.exe batch-index-audit --state data/batch/universe-full.sqlite3
.\.venv\Scripts\gravity.exe batch-audit --state data/batch/universe-full.sqlite3
~~~

La segunda operación usa HEAD solo para pendientes. Índice positivo no certifica descarga: el recolector mantiene verificación SHA256 y CRC. No usar datos de fechas posteriores al escenario al construir rankings. Plan completo puede tener numerosas ausencias por fechas de listado, deslistado o problemas de archivo; no confundir con contrato inexistente. La normalización masiva optimizada y ranking quedan pendientes. Cinco pruebas nuevas pendientes de ejecución local.
