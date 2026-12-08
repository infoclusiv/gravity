# Fase 3 — Reconciliación de cobertura

## Hito del operador, 2026-12-08

41/41 pruebas aprobadas en Windows. Journal inicializado con 4.388 objetos: 2.149 velas diarias de resolución horaria, 2.149 archivos diarios de métricas de cinco minutos y 90 archivos mensuales de funding. Piloto: 30 HEAD disponibles, 10 ZIP descargados, 20 disponibles pendientes de descarga, 4.358 pendientes de auditoría, cero errores reportados. No es una auditoría completa. El máximo teórico de filas de velas y métricas para el plan es 670.488, no una medición real. Los archivos mensuales de funding agregan filas adicionales.

## Completar el lote

No reinicializar ni borrar el journal. Después de actualizar y probar:

~~~powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe batch-audit --state data/batch/all-trades.sqlite3
.\.venv\Scripts\gravity.exe batch-collect --state data/batch/all-trades.sqlite3
.\.venv\Scripts\gravity.exe batch-status --state data/batch/all-trades.sqlite3
~~~

Se puede interrumpir y repetir o usar --limit 300. Revisar errores antes de continuar; usar --retry-errors solo cuando corresponda. Los 404 pueden corresponder a periodos anteriores al listado, retrasos de publicación u otros huecos; no clasificarlos automáticamente como fallos de mercado.

Cuando no haya pendientes:

~~~powershell
.\.venv\Scripts\gravity.exe batch-export --state data/batch/all-trades.sqlite3 --audit reports/all-trades-audit.csv --manifest reports/all-trades-collect.csv
.\.venv\Scripts\gravity.exe normalize --manifest reports/all-trades-collect.csv --output data/normalized/all-trades-v1
.\.venv\Scripts\gravity.exe reconcile --plan reports/all-trades-plan.csv --audit reports/all-trades-audit.csv --manifest reports/all-trades-collect.csv --database data/normalized/all-trades-v1/gravity.duckdb --output reports/all-trades-coverage-v1
~~~

Si normalización informa errores, conservar resultados parciales y ejecutar reconciliación para diagnóstico; no generar señales sobre esa base.

## Informe

coverage-files.csv registra cada objeto planificado, resultado de auditoría/colección, filas normalizadas, grilla esperada, timestamps distintos dentro de la grilla, filas faltantes, fuera de grilla, duplicados y discrepancias de procedencia. coverage-summary.json agrega por símbolo/dataset/intervalo y registra hashes de los cuatro insumos. No se modifican los ZIP, manifest ni DB.

La grilla es de calendario UTC, 24 barras horarias y 288 etiquetas de métricas por día en este plan. No asume que el contrato existía todo el día: la cobertura se mide contra el plan y no contra una vida útil confirmada. Un archivo mensual de funding no tiene un total esperado fijo; se marca como observado con cadencia no verificada. Los duplicados entre archivos se revisan adicionalmente mediante quality.json del normalizador. Las métricas con grilla completa siguen sin disponibilidad temporal verificada. Este diagnóstico no prueba cobertura de ejecución ni permite usar datos para predecir entradas.

Seis pruebas sintéticas nuevas verifican la clasificación por archivo; la consulta SQL agregada y el flujo real quedan pendientes de validación local. El proyecto sigue research_ready=false. Siguiente objetivo: expedientes comparables de las 28 posiciones, referencia BTC alineada para todas las ventanas y universo histórico incluyendo activos no seleccionados.
