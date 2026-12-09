# Gravity

Laboratorio local de investigación cuantitativa para inferir, contrastar y simular estrategias de trading a partir del historial observable de un trader de futuros perpetuos de criptomonedas.

**Estado:** fase 0 — planificación e inicialización. No hay una estrategia validada ni ejecución de órdenes reales.

## 1. Visión y problema

Gravity nace de la observación de un trader que mantiene principalmente posiciones short en altcoins, con operaciones de días a meses, tamaños variables, activos recurrentes y posibles entradas agrupadas. El objetivo no es copiar señales ni atribuir intenciones sin evidencia: queremos reconstruir el mercado disponible en cada decisión, identificar reglas plausibles y medir si pueden generalizar a decisiones futuras.

La pregunta principal es: ¿qué diferenciaba a los activos elegidos de los demás contratos disponibles en ese instante? Se investigarán por separado selección, momento de entrada, construcción y reducción de exposición, salida y gestión de cartera.

El producto final aspiracional es un laboratorio reproducible que permita viajar a una fecha histórica, inspeccionar cualquier contrato, generar explicaciones verificables, comparar estrategias candidatas y observar en paper trading si coinciden con nuevas decisiones del trader. La rentabilidad y el riesgo se evaluarán aparte de la similitud. No se presupone ventaja estadística.

## 2. Alcance y restricciones

- Investigación local-first, con Python y fuentes públicas gratuitas; sin hosting obligatorio, APIs de pago ni dependencia de una cuenta con permisos de trading. La red es necesaria para descargar fuentes.
- Binance USD-M será el primer candidato de datos; el exchange exacto del trader y la semántica del panel deben confirmarse antes de atribuir operaciones.
- No obtener información privada ni eludir restricciones de acceso. Respetar términos, límites de API y licencias; no redistribuir datos de terceros sin autorización.
- No publicar identificadores del trader, capturas originales, credenciales, archivos privados ni históricos sin revisar los derechos de publicación. Este repositorio es público.
- La primera versión se limita a investigación histórica y simulación; no envía órdenes, no copia operaciones ni requiere claves de exchange.
- Conservar incertidumbre, datos faltantes y procedencia; nunca sustituir ausencia por cero ni presentar hipótesis como hechos.
- Priorizar reglas interpretables, costes realistas y control del riesgo. Los shorts pueden sufrir pérdidas muy grandes, squeezes y liquidaciones.

## 3. Evidencia inicial y preguntas abiertas

Dos capturas facilitadas por el impulsor del proyecto muestran 23 posiciones cerradas y 5 abiertas; predominan shorts de altcoins. El panel reporta un win rate de 73,9%, profit factor 4,9 y duración mediana de 44 días y 12 horas. Son métricas reportadas, no auditadas ni necesariamente comparables con cálculos propios. La diferencia entre medianas de tamaño inicial y máximo sugiere investigar la construcción de exposición, no demuestra que cada operación se multiplique por el mismo factor. Se observan activos repetidos y agrupamientos temporales; varias aperturas con idéntica hora al inicio del historial podrían ser posiciones heredadas o un artefacto de seguimiento.

No conocemos todavía la zona horaria, la plataforma, la metodología de PnL, la secuencia de fills, el apalancamiento, el margen, los costes ni las posibles coberturas externas. Las fechas de apertura pueden representar la primera observación y no la primera ejecución. No convertirlas a UTC mediante una suposición silenciosa. Las posiciones abiertas son observaciones censuradas a la derecha; no equivalen a ganadoras cerradas. Los datos originales se mantienen fuera de Git hasta verificar permiso y procedencia.

## 4. Hipótesis iniciales (no confirmadas)

| ID | Hipótesis | Evidencia a buscar | Posible refutación |
|---|---|---|---|
| H01 | Reversión tras pump | Retorno anormal, volumen extremo, agotamiento, ruptura | Controles equivalentes presentan la misma señal |
| H02 | Dilución estructural | FDV/MC alto, unlocks anunciados, emisiones, baja demanda | Activos elegidos no difieren de pares por dilución |
| H03 | Exceso de posicionamiento long | OI creciente, funding positivo, prima, presión de compra | Entradas sin esas condiciones o señal no incremental |
| H04 | Debilidad relativa | Retorno residual frente a BTC/sector, tendencia bajista | Resultado explicado íntegramente por beta de mercado |
| H05 | Construcción escalonada | Fills, cambios de tamaño y precio medio ante movimientos | Sin aumentos o cambios explicados por valoración |
| H06 | Selección transversal / cesta | Entradas agrupadas, ranking compartido, exposición correlacionada | Agrupamientos son artefactos de captura |
| H07 | Eventos fundamentales | Listings, desbloqueos, deterioro, anuncios previos | Evento posterior o común a no seleccionados |
| H08 | Carry favorable | Funding esperable y coste acumulado neto | El trader paga funding sistemáticamente sin relación con selección |

Comparar hipótesis aisladas y combinaciones preregistradas. Una correlación no revela necesariamente el motivo real del trader. Registrar resultados negativos.

## 5. Método de investigación

1. Catalogar operaciones con identificador estable, fuente, símbolo exacto, dirección, fecha original, zona horaria, estado, precio, cantidades, tamaños, PnL y confianza. Solicitar exportaciones/fills autorizados; no fabricar campos desconocidos.
2. Auditar fuentes por símbolo, exchange, fecha y granularidad. Registrar disponibilidad, coste, licencia, límites, cobertura, huecos y versión.
3. Descargar y conservar datos brutos inmutables, checksums y manifiestos. Normalizar a UTC únicamente cuando el origen temporal esté confirmado.
4. Reconstruir el universo histórico de contratos elegibles en cada decisión, incluidos posteriormente deslistados; no usar el listado actual como sustituto.
5. Construir snapshots point-in-time: solo datos publicados y disponibles antes de la decisión. Una vela aún abierta no aporta su cierre futuro; un unlock conocido ex ante es distinto de la ejecución observada después. Mantener event_time, available_at y retrieved_at.
6. Comparar activos elegidos con activos elegibles no observados como elegidos, emparejados por fecha, liquidez, edad, tamaño y régimen cuando proceda. No asumir que lo no observado es un negativo confirmado.
7. Analizar retornos, percentiles transversales, cambios de OI, funding, fundamentales, eventos, régimen y sensibilidad a parámetros. Separar selección, timing, sizing y salida.
8. Generar reglas candidatas con análisis descriptivo y modelos simples regularizados. Evitar modelos de alta capacidad con pocas operaciones.
9. Simular en orden cronológico con funding, comisiones, spread, slippage, fills parciales, margen, liquidaciones, límites y cartera compartida. Reportar escenarios conservadores cuando falte microestructura.
10. Validar fuera de muestra y prospectivamente con decisiones nuevas; congelar reglas antes de observar resultados. Documentar el proceso de forma reproducible.

Ventanas iniciales propuestas: 180/90/30/7 días, 24/4/1 horas y 15 minutos previos; durante la operación y hasta 30 días después del cierre para evaluar gestión/salida. Si un contrato es nuevo, limitar la ventana al historial existente y marcar insuficiencia. No usar información posterior como predictor.

## 6. Inventario de información y fuentes candidatas

| Familia | Datos | Fuentes gratuitas o parcialmente gratuitas |
|---|---|---|
| Mercado spot y perps | OHLCV 1m/5m/15m/1h/4h/1d, trades, volumen quote, retornos, volatilidad, listings | [Binance Data Vision](https://data.binance.vision/), [Binance Public Data](https://github.com/binance/binance-public-data), [Bybit](https://bybit-exchange.github.io/docs/v5/market/kline), [OKX](https://www.okx.com/historical-data) |
| Derivados | funding efectivo y estimado, OI, ratios, mark/index/premium, liquidaciones | [Binance Futures API](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api), Data Vision metrics/fundingRate, Bybit, OKX, [CoinGlass](https://www.coinglass.com/) |
| Técnicos | RSI, EMA, MACD, ATR, Bollinger, VWAP, CVD, z-scores, estructura, fuerza relativa | Cálculos locales a partir de datos brutos |
| Tokenomics | capitalización, FDV, oferta, vesting, unlocks, emisiones, distribución, rondas privadas | [CoinGecko](https://www.coingecko.com/), [CoinMarketCap](https://coinmarketcap.com/), [Tokenomist](https://tokenomist.ai/), documentación oficial y archivos históricos |
| Fundamentales/on-chain | TVL, ingresos, comisiones, usuarios, flujos, holders, exchanges, DEX | [DeFiLlama](https://defillama.com/), [Dune](https://dune.com/), [Etherscan](https://etherscan.io/), Solscan, BscScan, exploradores propios |
| Noticias y sentimiento | listings/delistings, monitoring tags, incidentes, gobernanza, anuncios, publicaciones sociales, desarrollo | [Binance Announcements](https://www.binance.com/en/support/announcement), [GDELT](https://www.gdeltproject.org/data.html), X/Xense si el acceso lo permite, Google Trends, GitHub, Wayback Machine, fuentes oficiales |
| Régimen de mercado | BTC, ETH, ETH/BTC, dominancia, stablecoins, sectores, funding agregado, macro, ETF | Binance, CoinGecko, DeFiLlama, [FRED](https://fred.stlouisfed.org/), [ALFRED](https://alfred.stlouisfed.org/), [Fear & Greed](https://alternative.me/crypto/fear-and-greed-index/) |
| Ejecución | bid/ask, spread, profundidad, tamaños, staleness, impacto, tick/lot, comisiones, margen, límites | Archivos de Binance/OKX cuando existan, [Tardis.dev](https://tardis.dev/) muestras, captura prospectiva autorizada |

El acceso histórico completo no está garantizado. Las APIs gratuitas de terceros pueden limitar antigüedad, frecuencia, símbolos o volumen. La auditoría debe verificar URLs/formatos vigentes y cobertura concreta, no asumir que todos los datos de la tabla son gratuitos y descargables. Priorizar Binance Data Vision y alternativas oficiales; nunca contratar servicios automáticamente.

## 7. Arquitectura propuesta

Flujo: fuentes -> raw + manifiestos -> normalización y controles de calidad -> snapshots/universo histórico -> expedientes de operaciones -> comparación e hipótesis -> simulador -> informes y paper trading.

- Python 3.11+ como base propuesta; HTTPX/CCXT solo cuando sea útil; Polars, Parquet y DuckDB para datos locales. NumPy/SciPy/scikit-learn para investigación, Plotly/Streamlit para exploración. Incorporar dependencias solo cuando sean necesarias; fijar versiones y documentar instalación.
- Adaptadores de fuentes desacoplados, CLI idempotente, caché local, reintentos con backoff, límites de tráfico y registro de errores. No depender de scraping frágil como requisito del MVP.
- Separar datos brutos, normalizados, features, experimentos y resultados. La información de mercado masiva y privada queda fuera de Git.
- Cada dataset debe tener esquema, unidad, timezone, identificador de fuente, licencia/condición de uso, hash, versión y rango de cobertura.
- Usar claves exchange + market_type + instrument_id + timestamp; los tickers pueden migrar o representar activos distintos. Nunca unir spot y perpetuo sin identificar mercado.
- En simulación separar fills, movimientos de margen, funding, comisiones y valoración. Sin datos de orden no afirmar fills exactos.

Estructura objetivo (carpetas se crearán conforme se implementen):

```text
gravity/
  README.md
  docs/                 # planificación, fuentes, hipótesis, decisiones, metodología
  config/               # parámetros y fuentes versionados, sin secretos
  src/gravity/          # catálogo, ingestión, normalización, features, research, simulation
  tests/                # pruebas unitarias y fixtures sintéticos
  data/                 # local, no versionado (raw, normalized, features)
  reports/              # resultados reproducibles, privados por defecto
```

## 8. Roadmap y criterios de aceptación

| Fase | Entregable | Criterio de salida |
|---|---|---|
| 0 | Plan, repositorio, convenciones | Un colaborador puede entender el objetivo, alcance y próximos pasos |
| 1 | Catálogo y auditoría de datos | 28 registros observados o justificación de faltantes; zona horaria/exchange verificados o explícitamente bloqueados; matriz de cobertura por símbolo/fecha |
| 2 | Recolector de mercado y derivados | Descargas gratuitas reproducibles, hashes, esquema, UTC, pruebas de duplicados/huecos y reporte de cobertura |
| 3 | Universo histórico y snapshots | Contratos elegibles históricos, controles, joins as-of y test que impide leakage |
| 4 | Contexto fundamental y eventos | Evidencia fechada, disponibilidad temporal, procedencia, cobertura y faltantes explícitos |
| 5 | Expedientes y análisis de patrones | Comparación por activo/fecha, ganadoras/perdedoras, grupos y controles; hipótesis refutables |
| 6 | Reglas candidatas | Reglas versionadas e interpretables, baselines, evaluación cronológica y resultados negativos |
| 7 | Simulador de cartera | PnL neto reconciliado, funding, comisiones, slippage, margen, liquidez y estrés; pruebas de accounting |
| 8 | Validación prospectiva y UI | Registro inmutable de predicciones antes de operaciones nuevas, paper trading y dashboard local |

Métricas de réplica: precision@k, recall@k, ranking de activos seleccionados, error temporal, similitud de exposición y salida cuando exista evidencia. Métricas de rentabilidad: retorno neto, drawdown máximo, expectativa, profit factor, exposición, turnover, funding neto, costes y riesgo de liquidación. Reportar intervalos de incertidumbre, tamaños muestrales y sensibilidad; no fijar umbrales de rentabilidad después de mirar el test.

## 9. Diseño de validación y gestión de riesgo

- Baselines: short aleatorio entre elegibles, cesta equiponderada, ranking simple de debilidad/pump y comparación con BTC/sector. Igualar restricciones y costes.
- Separar cronológicamente train, validación y test; agrupar operaciones simultáneas y evitar solapamiento temporal entre etiquetas. Con solo 23 cierres iniciales, la inferencia será exploratoria; validar en nuevas decisiones antes de afirmar capacidad predictiva.
- Calcular MAE/MFE, drawdown y concentración de cartera; si no hay historial de fills, reportar estimaciones condicionadas, no métricas exactas del trader.
- Escenarios de spread/slippage, funding adverso, gaps, squeezes, liquidez reducida y caída del exchange. Si no es posible demostrar ejecutabilidad, marcar como no verificable.
- No optimizar solo el PnL ni confundir una buena réplica con una buena estrategia. Mantener dos líneas: A (réplica conductual) y B (estrategia independiente con control de riesgo).

## 10. Cómo colaborar

1. Leer este README y las decisiones/contratos de datos cuando estén disponibles.
2. Escoger una tarea del roadmap o de Issues; proponer un alcance y criterio de aceptación concreto.
3. Crear rama de trabajo, mantener cambios pequeños y usar commits descriptivos (docs:, feat:, fix:, test:).
4. Añadir pruebas y evidencias reproducibles; documentar nuevas fuentes, limitaciones y decisiones. No subir datasets privados, secretos ni resultados seleccionados únicamente por éxito.
5. Abrir PR describiendo qué cambió, cómo se probó, riesgos y trabajo pendiente.

El idioma inicial de documentación es español para facilitar la colaboración del equipo fundador; código, nombres de campos y commits preferentemente en inglés. Política de licencia de código pendiente de decisión del propietario; un repositorio público no implica automáticamente permiso de reutilización.

## 11. Próxima tarea concreta

Construir un catálogo local de operaciones (incluyendo flags de incertidumbre) y un auditor de cobertura de archivos públicos de Binance USD-M, comenzando por velas, funding y metrics. Probar con una pequeña muestra de posiciones de distinta duración y resultado; después ampliar a todas las observaciones y al universo histórico. Antes de interpretar entradas, verificar zona horaria, exchange y significado de los timestamps de la plataforma.

Este proyecto es de investigación, no asesoramiento financiero ni promesa de rentabilidad.

## Estado de implementación — fase 1

Primer incremento del catálogo CSV y auditor de archivos Binance Vision disponible en Python. Consulta [la guía de fase 1](docs/phase-01.md) para instalar, validar, crear el plan offline y probar una muestra online. El CSV real se mantiene local; el repositorio solo contiene ejemplos sintéticos. La cobertura efectiva y los resultados de pruebas siguen pendientes de verificación.

## Estado de implementación — fase 2 (incremento 1)

El operador confirmó instalación, 6/6 pruebas y 12/12 respuestas HEAD disponibles en el piloto BLUR. Se añade el recolector de ZIP con SHA-256 y manifiestos. Ver [fase 2](docs/phase-02.md). Pendientes: auditoría completa, nuevas pruebas, descarga piloto, normalización y cobertura efectiva. No hay todavía una estrategia inferida.

## Estado de implementación — fase 2 (incremento 2)

Validación reportada: 12/12 pruebas y 135/135 ZIP de BLUR disponibles y verificados. Se incorpora normalización a DuckDB/Parquet, control de calidad y procedencia; pendiente probar con archivos reales. Ver [normalización](docs/phase-02-normalization.md). Se preserva incertidumbre de disponibilidad temporal; ningún dataset se declara listo para señales.

## Estado de implementación — características exploratorias

Operador confirmó 18/18 pruebas y 135/135 archivos normalizados (21.195 filas). Primer motor de features de velas horarias con ventanas causales, snapshot con offset explícito y diagnóstico de cadencia. Ver [fase 3 — features](docs/phase-03-features.md). Pendientes validación, universo histórico, BTC y disponibilidad de derivados.

## Estado — referencia BTC

24/24 pruebas y 1.584 filas de features de BLUR verificadas por el operador. Se añade auditoría de velas BTC alineadas, comparación de retornos y sensibilidad horaria explícita. Ver [fase 3 — benchmark](docs/phase-03-benchmark.md). Pendientes ejecución, contexto transversal y confirmación del trader.

## Estado — diagnóstico de derivados

Operador confirmó 28/28 pruebas y 66/66 archivos BTC alineados con BLUR. Se añade diagnóstico retrospectivo de funding, OI y ratios con escenarios de offset explícitos; no son predictores point-in-time. Ver [fase 3 — derivados](docs/phase-03-derivatives.md). Próxima expansión: plan de todos los activos observados y recolección reanudable.

## Estado — recolección reanudable

35/35 pruebas y diagnóstico BLUR reportados por el operador. Plan de 4.388 archivos para activos observados. Se añade journal SQLite para auditoría/colección por lotes, reanudación y exportación. Ver [fase 3 — lotes](docs/phase-03-batch.md). Pendientes pruebas, piloto, cobertura efectiva y universo de control.

## Estado — reconciliación de cobertura

41/41 pruebas y piloto batch (30 auditados, 10 descargados) reportados por el operador. Se añade reconciliación offline de plan, auditoría, manifiesto y base normalizada. Ver [fase 3 — cobertura](docs/phase-03-coverage.md). Pendientes ejecución masiva, validación de nuevas pruebas y universo histórico.

## Estado — expedientes por posición

Operador confirmó 4.383 archivos normalizados sin errores (682.634 filas). Se agrega perfil por posición/offset desde base existente, con separación de features, derivados retrospectivos y resultados observados. Ver [fase 3 — expedientes](docs/phase-03-profiles.md). Pendientes pruebas locales, reconciliación y referencia BTC completa.

## Estado — inventario del universo histórico

52/52 pruebas y 56 escenarios reportados; perfiles v2 con 56 referencias BTC frescas. Se añade descubrimiento de candidatos por archivo histórico, exchangeInfo y catálogo, con captura de evidencia y sonda de frescura. Ver [fase 4 — universo](docs/phase-04-universe.md). Elegibilidad histórica, rankings y discrepancias de identidad siguen pendientes.

## Estado — velas diarias mensuales

57/57 pruebas e inventario inicial de 923 candidatos reportados. Se amplía compatibilidad de nombres y se añade plan mensual de velas 1d, con piloto y reconciliación. Ver [fase 4 — archivos mensuales](docs/phase-04-monthly.md). Pendiente validación y auditoría eficiente del universo completo.

## Estado — auditoría por índice del universo

63/63 pruebas reportadas, 943 candidatos y piloto 62/62 normalizado. Plan completo 16.974 ZIP. Se añade auditoría positiva por índice S3, con evidencia persistente y HEAD para ausencias. Ver [fase 4 — auditoría por índice](docs/phase-04-index.md). Pendiente piloto real y rankings.
