# Fase 4 — Plan de velas diarias mensuales

## Hito del operador

57/57 pruebas aprobadas, inventario v1: 923 candidatos compatibles, 918 con evidencia de archivo, 29 históricos ausentes de exchangeInfo, 21/21 activos observados encontrados. Índice BTC daily/1d actualizado al 7 de diciembre de 2026. 24 nombres no compatibles incluían bases de un carácter, caracteres chinos y contratos con vencimiento. No es universo elegible confirmado.

## Cambios

Se admite una base alfanumérica ASCII mayúscula o letras Unicode de categoría Lo, de 1–30 caracteres, seguida de USDT. Rutas se construyen de nuevo, URL percent-encoded UTF-8, checksum UTF-8, sin caracteres de ruta arbitrarios. Contratos con sufijo de vencimiento permanecen separados en el resumen. No se certifica tipo de contrato ni identidad por nombre. Reconciliación acepta grilla de todo el mes. Los ZIP existentes y las bases anteriores no se modifican.

El plan calcula la unión de días requeridos en las dos hipótesis horarias de entrada, con 31 cierres diarios para retorno 30d. Se usa cierre estrictamente anterior al cutoff. Para meses completos se solicita un ZIP mensual de velas 1d; para el mes de as-of se solicitan días anteriores a as-of únicamente. El contenido de un ZIP mensual puede incluir días posteriores al escenario; deberán excluirse en el ranking. No se usa fecha de listado actual para excluir candidatos. La ausencia de ZIP mensual puede requerir recuperación diaria posterior. No implica que un contrato existiera en cada mes.

## Piloto

~~~powershell
Set-Location "$HOME\Downloads\gravity\gravity"
git pull --ff-only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe universe-inventory --catalog data/trades.csv --as-of 2026-12-08 --output reports/universe-inventory-v2
.\.venv\Scripts\gravity.exe universe-plan --catalog data/trades.csv --candidates reports/universe-inventory-v2/candidates.csv --as-of 2026-12-08 --offset=+00:00 --offset=-05:00 --symbol BTCUSDT --symbol BLURUSDT --symbol AERGOUSDT --symbol AUSDT --output reports/universe-pilot-plan.csv
.\.venv\Scripts\gravity.exe batch-init --plan reports/universe-pilot-plan.csv --state data/batch/universe-pilot.sqlite3
.\.venv\Scripts\gravity.exe batch-audit --state data/batch/universe-pilot.sqlite3
.\.venv\Scripts\gravity.exe batch-collect --state data/batch/universe-pilot.sqlite3
.\.venv\Scripts\gravity.exe batch-status --state data/batch/universe-pilot.sqlite3
~~~

Piloto técnico, no muestra representativa. AUSDT comprueba nombre de una letra; AERGOUSDT comprueba archivo histórico de contrato ausente o deslistado. Si hay errores de colección, revisar/reintentar. 404 se conserva. Después:

~~~powershell
.\.venv\Scripts\gravity.exe batch-export --state data/batch/universe-pilot.sqlite3 --audit reports/universe-pilot-audit.csv --manifest reports/universe-pilot-collect.csv
.\.venv\Scripts\gravity.exe normalize --manifest reports/universe-pilot-collect.csv --output data/normalized/universe-pilot-v1
.\.venv\Scripts\gravity.exe reconcile --plan reports/universe-pilot-plan.csv --audit reports/universe-pilot-audit.csv --manifest reports/universe-pilot-collect.csv --database data/normalized/universe-pilot-v1/gravity.duckdb --output reports/universe-pilot-coverage-v1
~~~

Generar también el tamaño de plan completo offline (sin iniciar descargas):

~~~powershell
.\.venv\Scripts\gravity.exe universe-plan --catalog data/trades.csv --candidates reports/universe-inventory-v2/candidates.csv --as-of 2026-12-08 --offset=+00:00 --offset=-05:00 --output reports/universe-full-plan.csv
~~~

Pendiente: seis pruebas nuevas, verificación real de ZIP mensuales y nombres Unicode, estrategia de auditoría eficiente mediante índices por símbolo antes del lote completo, fallback diario para archivos ausentes, optimización de normalización y ranking con cobertura/actividad histórica. No ejecutar todavía el plan completo. research_ready=false.
