# Fase 3 — Recolección reanudable de activos observados

## Validación reportada (2026-12-08)

35/35 pruebas aprobadas. Plan offline de 4.388 objetos para las 28 posiciones / 21 símbolos, lookback 30 días. No equivale a universo de contratos elegibles ni confirma disponibilidad. Diagnóstico BLUR (escenarios, no ejecución confirmada): 203 liquidaciones, todas con intervalo reportado 4h; 181 negativas y 22 positivas. Funding neto short bajo notional constante: -17,689367% UTC y -17,622121% con offset -05:00. No es PnL real. OI por etiquetas previas: +277,01% en unidades y +98,64% en valor en 7d UTC; -8,92% unidades en 24h. La disponibilidad temporal de métricas sigue desconocida. Registrar como evidencia exploratoria, no reglas.

## Uso

~~~powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe batch-init --plan reports/all-trades-plan.csv --state data/batch/all-trades.sqlite3
.\.venv\Scripts\gravity.exe batch-audit --state data/batch/all-trades.sqlite3 --limit 30
.\.venv\Scripts\gravity.exe batch-collect --state data/batch/all-trades.sqlite3 --limit 10
.\.venv\Scripts\gravity.exe batch-status --state data/batch/all-trades.sqlite3
~~~

Primero validar este piloto. Si funciona, ejecutar las siguientes órdenes sin límite o con --limit 300 para sesiones acotadas:

~~~powershell
.\.venv\Scripts\gravity.exe batch-audit --state data/batch/all-trades.sqlite3
.\.venv\Scripts\gravity.exe batch-collect --state data/batch/all-trades.sqlite3
.\.venv\Scripts\gravity.exe batch-status --state data/batch/all-trades.sqlite3
~~~

Ctrl+C interrumpe la sesión; repetir la orden usa el mismo journal. No borrar el archivo SQLite. Cada resultado se confirma en una transacción por objeto, los ZIP originales siguen en el mismo root. Si una descarga termina antes de confirmar su transacción, al retomar se revalida el ZIP local. Los archivos BLUR/BTC anteriores se verifican otra vez contra su checksum remoto si aparecen en este plan. No se importan automáticamente manifiestos anteriores. No hay hilos paralelos; no ejecutar varias sesiones deliberadamente. Pausa de 0,35 s por objeto además de latencia de red. No requiere nuevas dependencias.

Estados: pending, available, not_found (404), forbidden (403), error; colección: pending, downloaded, cached, error. Los errores/403 no se reintentan en la siguiente sesión salvo --retry-errors; 404 queda como ausencia observada, no prueba de inexistencia histórica. Los reintentos se limitan a una selección por invocación. El auditor conserva sus reintentos internos acotados. Revisar estados y no interpretar un pase terminado como cobertura completa.

~~~powershell
.\.venv\Scripts\gravity.exe batch-audit --state data/batch/all-trades.sqlite3 --retry-errors
.\.venv\Scripts\gravity.exe batch-collect --state data/batch/all-trades.sqlite3 --retry-errors
~~~

Cuando no queden pendientes, exportar:

~~~powershell
.\.venv\Scripts\gravity.exe batch-export --state data/batch/all-trades.sqlite3 --audit reports/all-trades-audit.csv --manifest reports/all-trades-collect.csv
~~~

Exporta todos los resultados del auditor y los intentos de colección de objetos disponibles, incluidos errores. No sobrescribe archivos. Revisar faltantes antes de normalizar; export no certifica completitud. Si una exportación se interrumpe, repetir con nombres nuevos. El journal fija hash del plan y ruta absoluta de raw; para cambiar plan o mover root se necesita otro journal. Mantener todo en local. Los estados guardados no verifican nuevamente archivos borrados o modificados después; normalización vuelve a comprobar SHA-256.

## Pendiente

Validar seis pruebas nuevas y piloto real. Completar auditoría y colección de activos observados. Medir cobertura por símbolo/dataset y fronteras, resolver esquemas no reconocidos, completar funding corriente mediante REST, extender lookback y benchmark a todas las ventanas, y reconstruir universo histórico antes de evaluar selección. No utilizar datos de derivados como predictores todavía. Ninguna estrategia validada.
