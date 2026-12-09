# Fase 4 — Inventario de candidatos históricos

El inventario es descubrimiento retrospectivo, no una lista confirmada de contratos operables en una fecha. No se seleccionan controles por rentabilidad futura ni se excluye un contrato por haber sido deslistado.

## Hitos reportados

52/52 pruebas aprobadas. Reconciliación: 4.249 archivos con grilla completa, 45 con anomalías, 89 mensuales de funding observados con cadencia no verificada, cinco 404. Los 56 escenarios de perfil tienen snapshots recientes y retornos propios de 1h/4h/24h/7d/30d. El ZIP de perfiles v2 confirma 56 referencias BTC frescas; eso no verifica por sí solo cada horizonte de la referencia. Cuatro posiciones tienen posible inicio de seguimiento. Las hipótesis sobre debilidad relativa y retornos negativos de 30 días son exploratorias, no inferencia de selección; se requiere universo de control e identidad de instrumentos.

## Ejecutar inventario

~~~powershell
Set-Location "$HOME\Downloads\gravity\gravity"
git pull --ff-only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\gravity.exe universe-inventory --catalog data/trades.csv --as-of 2026-12-08 --output reports/universe-inventory-v1
~~~

Sin dependencias nuevas, sin API key, sin descargar velas. Consulta los prefijos daily/monthly de USD-M en S3 mediante ListObjectsV2 con paginación, el endpoint público exchangeInfo y una sonda de frescura BTCUSDT daily/1d de los 60 días anteriores. Los XML/JSON originales, URL, fecha de captura y hash se preservan en raw/ y en inventory-summary.json. Si una fuente falla, el resumen marca el error, conserva las fuentes exitosas y el comando sale con código 1. El listado incompleto no se presenta como completo. El CSV de candidatos incluye la unión de fuentes y los símbolos observados, incluso los ausentes de exchangeInfo. No se filtra por estado o tipo de contrato actual. Los nombres incompatibles con el parser ASCII existente quedan listados explícitamente en el resumen.

El índice S3 puede ser incompleto o antiguo, incluso si el CDN contiene objetos más recientes. La sonda BTC solo comprueba un prefijo y no certifica la totalidad del mercado. No interpretar una ausencia del índice como deslistado. exchangeInfo es una captura actual, no un historial; no retroproyectar sus campos. El sufijo USDT es un filtro preliminar, no prueba de contrato perpetuo, cripto subyacente, liquidez o elegibilidad histórica.

## Próximos pasos

1. Verificar resultado de inventario y fuentes; complementar con anuncios de listados/deslistados y fuentes alternativas si la cobertura no basta.
2. Planificar archivos mensuales de velas diarias para ventanas de 30 días anteriores a cada escenario, evitando multiplicar las descargas por días. Implementar soporte específico: el colector actual no admite klines mensuales.
3. Determinar actividad histórica con velas estrictamente anteriores a cada instante y registrar fecha de alta/baja y tipo de contrato cuando exista evidencia contemporánea. No usar disponibilidad de velas posteriores como condición de selección.
4. Comparar retornos 7d/30d en ventanas diarias uniformes tanto para seleccionados como controles; después refinar con velas horarias cuando sea necesario. No comparar horizontes diarios con horarios como si fueran iguales.
5. Publicar denominadores, cobertura, percentiles, valores faltantes, sensibilidad a liquidez y a fechas inciertas. Mantener controles y escenarios temporales separados. Liquidez de velas no equivale a ejecutabilidad.
6. Verificar discrepancias de identidad/precio con fuentes originales, incluyendo cambios de denominación. Investigar fundamentales, dilución, noticias y costes antes de simular.

No se ha validado una estrategia rentable. research_ready=false. Cinco pruebas sintéticas nuevas y conectividad real pendientes.
