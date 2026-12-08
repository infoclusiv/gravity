# Fase 3 — Diagnóstico retrospectivo de derivados

## Hito del operador (2026-12-08)

28/28 pruebas aprobadas. BTC: 66/66 ZIP disponibles, descargados y normalizados; 1.584 velas horarias sin huecos internos ni duplicados, alineadas con BLUR. En el escenario UTC del 18 de octubre a las 01:19, BLUR cayó 47,20% en 7 días frente a -1,70% de BTC y 42,44% en 30 días frente a +6,48% de BTC. Diferencias de -45,50 y -48,92 puntos porcentuales. En el escenario -05:00, BLUR cayó 47,00% en 7 días y 43,94% en 30 días. Ninguno confirma el instante real; el precio reportado difiere de ambos cierres previos. No es atribución causal ni evidencia de una regla general.

## Uso

~~~powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe derivatives --database data/normalized/blur-v1/gravity.duckdb --catalog data/trades.csv --trade-id closed-04 --offset=+00:00 --output reports/blur-derivatives-utc.json
.\.venv\Scripts\gravity.exe derivatives --database data/normalized/blur-v1/gravity.duckdb --catalog data/trades.csv --trade-id closed-04 --offset=-05:00 --output reports/blur-derivatives-colombia.json
~~~

No hay dependencias nuevas ni descargas. Los informes se mantienen locales y no se sobrescriben. El comando admite posiciones cerradas con dirección conocida y escenarios de offset explícito.

## Funding

Cuenta liquidaciones con calc_time estrictamente dentro de la ventana hipotética y excluye las situadas a un segundo o menos de sus límites para evitar atribución dudosa (tolerancia diagnóstica, no regla de exchange). Conserva signo, suma de tasas y distribución del intervalo reportado. Distingue financiación recibida/pagada para una exposición nominal hipotética constante. Para short, funding positivo se recibe; para long se paga. No multiplica por el tamaño máximo ni supone que el trader mantuvo notional constante.

Mide separaciones inesperadas comparando con los intervalos reportados adyacentes, tolerancia de 1s. Es heurística: no certifica liquidaciones ausentes ni calendarios de cambios. Reporta distancia a primera/última liquidación y observaciones anterior/posterior para inspección; la cobertura de fronteras sigue incierta. Un conjunto vacío da NULL, no cero. Las tasas realizadas durante la operación son retrospectivas y jamás deben entrar como predictores previos.

## Open interest y ratios

Ventanas de 1h, 4h, 24h y 7d anteriores al instante supuesto; según etiquetas originales del archivo, no según disponibilidad real. Reporta primeros/últimos valores, nulos, cobertura de grilla de cinco minutos y variaciones relativas solo cuando la grilla esté completa y los extremos sean válidos. Una grilla completa no resuelve si la etiqueta representa inicio o fin de intervalo ni retraso de publicación. Ninguna de estas variables se incorpora al motor de features. No inferir intención del trader ni causalidad del OI.

## Escalar cobertura

Primero generar offline el plan de los 21 símbolos observados, sin volver a descargar todavía:

~~~powershell
.\.venv\Scripts\gravity.exe audit --input data/trades.csv --lookback 30 --as-of 2026-12-08 --output reports/all-trades-plan.csv
~~~

Este plan incluye candidatos por posición y periodos solapados deduplicados; no representa el universo histórico de contratos elegibles. Revisar su tamaño antes de realizar consultas masivas. Funding del mes corriente sigue fuera del plan mensual. Siguiente incremento: ejecución reanudable, auditoría de cobertura de frontera y universo histórico, además de fuentes fundamentales. Mantener research_ready=false hasta resolver tiempo y procedencia.
