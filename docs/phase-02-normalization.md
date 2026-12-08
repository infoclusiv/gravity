# Fase 2 — Normalización y control de calidad

## Hito verificado por el operador

2026-12-08: 12/12 pruebas superadas en Windows. BLURUSDT: 135/135 archivos disponibles por HEAD; 3 ZIP del piloto reutilizados y 132 descargados posteriormente, sin errores reportados. Los 135 corresponden al plan de 30 días de contexto previo más la duración de la operación y márgenes de calendario. No equivalen a cobertura completa de toda la historia ni de todos los registros.

## Ejecutar

~~~powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe normalize --manifest reports/blur-full-collect.csv --output data/normalized/blur-v1
~~~

La carpeta de salida debe ser nueva; para repetir usar blur-v2. La normalización no usa internet. DuckDB 1.4.3 es la primera dependencia externa de ejecución, propuesta y fijada para reproducibilidad. El normalizador revalida SHA-256 de los ZIP, usa transacciones por archivo y conserva datos brutos originales.

## Contrato

Tres tablas y sus equivalentes Parquet: klines, metrics y fundingRate. Se conservan symbol, event_ms (UTC epoch ms), available_ms (nullable), source_url, source_sha256 y source_row (ordinal CSV). Los precios, volúmenes, ratios y tasas se almacenan como DOUBLE analítico, no como contabilidad exacta. Funding se expresa como fracción, no porcentaje. Los encabezados no reconocidos producen error por archivo, sin adivinar columnas.

- klines: OHLCV, quote volume, número de trades, volumen taker comprador, intervalo y cierre. available_ms es el límite teórico más temprano de finalización de vela, no prueba de recepción efectiva. Nunca usar la vela abierta.
- metrics: preserva campos originales, incluido create_time como event_ms. La hora de disponibilidad queda NULL: existe un reporte comunitario de cambio de etiquetado en 2026-06-25, no confirmado independientemente por Gravity. Ver https://github.com/binance/binance-public-data/issues/491. No utilizar metrics en señales point-in-time hasta auditar semántica, retrasos y duplicados.
- fundingRate: preserva calc_time (incluido jitter) y funding_interval_hours. available_ms NULL; tasa de liquidación realizada, no predicción. No anticipar el funding futuro.
- Fuente de formatos: https://github.com/binance/binance-public-data y referencia comunitaria https://github.com/ltftf/binance-historical-data/blob/main/headers.json. Probar con archivos reales; algunos esquemas pueden variar.

quality.json documenta archivos correctos/fallidos, duplicados por clave lógica, nulos en métricas, extremos temporales y huecos internos de velas. No elimina duplicados ni rellena ausencias. No mide aún huecos en fronteras del plan, funding esperado o cadencia de metrics; tampoco identifica revisiones retroactivas de los archivos. La CLI devuelve código no cero si hay errores de normalización o filas fallidas del manifiesto. Todos los resultados llevan research_ready=false hasta resolver cobertura, disponibilidad y catálogo.

## Inspección local

~~~powershell
.\.venv\Scripts\python.exe -c "import duckdb; c=duckdb.connect('data/normalized/blur-v1/gravity.duckdb',read_only=True); print(c.sql('SELECT symbol, count(*) AS n, min(event_ms), max(event_ms) FROM klines GROUP BY symbol').fetchall())"
~~~

## Pendiente

Validar las seis pruebas nuevas y el esquema real del piloto. Si quality.json muestra errores o duplicados, inspeccionar antes de usar. Confirmar zona horaria y venue del trader, reconstruir cobertura de las 21 monedas, incluir funding REST del mes corriente, auditar disponibilidad histórica de metrics, resolver duplicados y construir snapshots sin leakage. Todavía no se ha inferido ninguna señal.
