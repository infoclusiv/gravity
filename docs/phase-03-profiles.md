# Fase 3 — Expedientes comparables

## Hito reportado por el operador, 2026-12-08

4.383/4.388 archivos recolectados y normalizados, cero errores de descarga tras reintentar tres errores transitorios, cero errores de normalización. Cinco 404 de AERGOUSDT: velas y métricas 24–25 julio 2026, funding mensual julio. Investigar deslistado y última sesión sin imputar valores. 51.528 velas, 617.683 métricas, 13.423 funding; total 682.634. Dos duplicados adicionales en métricas. Los 816 huecos de velas entre extremos pueden incluir intervalos no planificados; reconciliar. Disponibilidad real de métricas y funding desconocida. Normalización de aproximadamente 76 minutos reportada; no repetir esta base solo para generar expedientes.

## Ejecutar

~~~powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe reconcile --plan reports/all-trades-plan.csv --audit reports/all-trades-audit-v2.csv --manifest reports/all-trades-collect-v2.csv --database data/normalized/all-trades-v1/gravity.duckdb --output reports/all-trades-coverage-v1
.\.venv\Scripts\gravity.exe profiles --database data/normalized/all-trades-v1/gravity.duckdb --catalog data/trades.csv --offset=+00:00 --offset=-05:00 --output reports/trade-profiles-v1
~~~

El comando lee únicamente la base existente y calcula features sobre un prefijo de hasta 721 velas por escenario, sin materializar las 51.528 filas de features. Reporta progreso por observación. Los offsets son supuestos explícitos, no se selecciona el más rentable ni el más cercano al precio reportado.

- entry-features.csv: únicamente features de velas estrictamente anteriores, contexto BTC alineado al mismo cierre y metadatos de calidad; una fila por trade/offset. Si el último cierre es anterior por más de 1h, los valores quedan vacíos. Las ventanas con huecos no se rellenan. Retornos como fracciones, diferencias BTC en puntos porcentuales.
- derivatives-diagnostics.csv: OI/ratios por etiquetas retrospectivas, separados porque la disponibilidad real no está verificada. Cambios solo si grilla completa. No usar como predictores.
- observed-outcomes.csv: información reportada, comparación diagnóstica del precio promedio con cierre previo, financiación retrospectiva hipotética para posiciones cerradas; no PnL real ni datos de entrenamiento previos.
- profiles-summary.json: cobertura por escenario, hashes de entrada y estados de benchmark.

Por defecto se utiliza BTC de la misma base, que cubre solo ventanas seleccionadas por el catálogo; habrá referencias faltantes o insuficientes. El parámetro opcional --benchmark-db recibe otra base **normalizada**, no de features. Siguiente paso recolectar BTC para todas las fechas del plan y repetir con otra carpeta de salida. No sumar escenarios como observaciones independientes. Mantener posiciones de posible inicio de seguimiento identificadas, no usar para entrenamiento sin confirmación.

Cinco pruebas nuevas, pendientes de ejecución local. No se ha optimizado todavía la normalización masiva ni se ha reconstruido el universo histórico de control. research_ready=false.
