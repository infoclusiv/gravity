# Fase 3 — Motor exploratorio de características (incremento inicial)

## Hito reportado por el operador, 2026-12-08

18/18 pruebas aprobadas. Normalización de BLUR: 135/135 ZIP, 0 errores; 1.584 velas horarias, 19.008 métricas y 603 registros de funding (21.195 filas). No hay duplicados por clave reportados. Velas: cero huecos internos. Una métrica de volumen taker es nula. Disponibilidad temporal desconocida en las 19.008 métricas y 603 tasas de funding. No se verifica aquí la exactitud de las transcripciones ni el exchange del trader. El resultado permanece research_ready=false.

## Ejecutar (Windows, instalación existente)

~~~powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe features --database data/normalized/blur-v1/gravity.duckdb --output data/features/blur-v1
~~~

No requiere red ni dependencias nuevas. La carpeta de salida debe ser nueva. Produce features.duckdb, features.parquet y features-quality.json. La base de origen se abre solo para lectura. Se registra su SHA-256 y se analiza la separación observada de timestamps en métricas y funding, sin convertirla en disponibilidad confirmada.

## Contrato de variables

Una fila por símbolo y cierre teórico de vela horaria (as_of_ms). Solo barras consecutivas; un hueco reinicia ventanas. No interpolar ni imputar. Cálculos:
- Retorno simple close(t)/close(t-h)-1 y volatilidad realizada no anualizada sqrt(sum(log-return^2)), horizontes 1,4,24,168,720 horas. Requieren h+1 cierres.
- High, low, suma de quote volume y proporción taker buy quote / quote volume, mismos horizontes, h barras.
- Z-score del volumen actual contra las 24 barras previas (desviación poblacional); NULL si no hay dispersión.
- RSI simple de 14 cambios (no Wilder); 50 si no hay cambios.
- Drawdown respecto al máximo intrabar de las últimas 168 horas.
- Valores faltantes permanecen NULL. Las ventanas tienen longitud fija en horas, no días de calendario local.

No se incluyen métricas de derivados ni funding en los features por incertidumbre de disponibilidad. Tampoco se incluye BTC, tokenomics, noticias o liquidez todavía. El snapshot solo utiliza cierres teóricos estrictamente anteriores al instante solicitado; el retraso real de publicación no ha sido medido. Una prueba de invariancia del prefijo comprueba que añadir velas futuras no cambia valores históricos.

## Ejemplo de snapshot hipotético

~~~powershell
.\.venv\Scripts\gravity.exe snapshot --database data/features/blur-v1/features.duckdb --symbol BLURUSDT --as-of "2026-10-18T01:19:00+00:00"
~~~

Este instante es un escenario explícito UTC, NO una entrada confirmada del trader. No sustituir la zona horaria desconocida por UTC. La consulta exige offset y devuelve la última fila estrictamente anterior, su antigüedad y flag stale. No interpretar como señal real ni calcular PnL todavía.

## Siguientes tareas

Verificar las seis pruebas nuevas y el resultado de features-quality.json en Windows. Medir cobertura contra el plan completo (incluidas fronteras y publicación), resolver semántica de timestamps de derivados, confirmar exchange y timezone de la fuente del trader. Recolectar BTC como referencia en ventanas idénticas y ampliar activos; reconstruir universo histórico elegible antes de evaluar selección. Esta fase es un incremento exploratorio, no una estrategia validada.
