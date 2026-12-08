# Fase 3 — Referencia BTC y sensibilidad horaria

## Hito reportado por el operador (2026-12-08)

24/24 pruebas aprobadas. BLUR: 1.584 filas de features, 36 columnas cuantitativas, 864 retornos de 30 días no nulos. Métricas: 19.008 registros, 19.007 intervalos exactos de 300 segundos, sin huecos internos ni duplicados; esto no confirma disponibilidad histórica. Funding: predominio de intervalos cercanos a cuatro horas y algunos cercanos a una hora, con jitter de milisegundos. Debe estudiarse el intervalo reportado por liquidación; no asumir tasa fija de 8h.

Escenario explícito 2026-10-18T01:19:00+00:00, no hora confirmada de entrada: último cierre 0.01009, retornos 24h -4.45%, 7d -47.20%, 30d -42.44%; RSI simple 45.63, drawdown 7d -47.94%. Compatible con debilidad/continuación, no prueba de motivo. Se requiere comparación con BTC y después con el universo elegible. No usar estos resultados como evidencia de rentabilidad ni elegir parámetros a posteriori.

## Recolectar referencia exactamente alineada

~~~powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe benchmark-audit --audit reports/blur-full-audit.csv --output reports/btc-blur-audit.csv --online
.\.venv\Scripts\gravity.exe collect --audit reports/btc-blur-audit.csv --manifest reports/btc-blur-collect.csv
.\.venv\Scripts\gravity.exe normalize --manifest reports/btc-blur-collect.csv --output data/normalized/btc-blur-v1
.\.venv\Scripts\gravity.exe features --database data/normalized/btc-blur-v1/gravity.duckdb --output data/features/btc-blur-v1
.\.venv\Scripts\gravity.exe compare --database data/features/blur-v1/features.duckdb --benchmark-db data/features/btc-blur-v1/features.duckdb --symbol BLURUSDT --as-of "2026-10-18T01:19:00+00:00"
~~~

Se esperan 66 particiones diarias de velas BTC, no se garantiza disponibilidad hasta ejecutar. Se replican todas las particiones horarias del plan de BLUR, incluso si una hubiera estado ausente. No descargar métricas/funding BTC en este incremento. La comparación usa exactamente la misma hora de cierre, sin rellenar ausencias. Para cada horizonte reporta retorno del activo y benchmark (fracciones), diferencia en puntos porcentuales y rendimiento relativo geométrico (1+activo)/(1+BTC)-1. No es alfa ajustado por beta. No implica que BTC sea el único factor de mercado.

## Diagnóstico de zona horaria

~~~powershell
.\.venv\Scripts\gravity.exe timezone-scenarios --catalog data/trades.csv --database data/features/blur-v1/features.duckdb --symbol BLURUSDT --offset=+00:00 --offset=-05:00
~~~

Dos escenarios explícitos, UTC y offset de Colombia, elegidos solo para sensibilidad y no como candidatos confirmados. No se modifica el CSV ni se infiere una zona a partir del precio más cercano. El precio de entrada puede ser promedio de múltiples fills. La diferencia de precio es diagnóstica y no prueba identidad de timestamps. Cierres horarios no son fills. Se requiere confirmación independiente de plataforma, zona horaria y exchange.

## Pendiente

Validar cuatro pruebas nuevas y ejecución real en el PC. Auditar temporalidad de derivados y cobertura por fronteras. Ampliar a los otros activos, reconstruir universo histórico incluyendo delistings, calcular rankings transversales y controles. El sistema sigue marcado research_ready=false. No se ha descubierto una estrategia.
