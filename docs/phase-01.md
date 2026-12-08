# Fase 1 — Catálogo y auditoría

Estado: primer incremento implementado, pendiente de ejecución y validación en entorno con acceso a Binance. No se ha descargado ningún ZIP ni verificado su contenido.

## Instalación (Windows PowerShell)

```powershell
git clone https://github.com/infoclusiv/gravity.git
cd gravity
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Python >=3.11. No dependencias de ejecución externas; instalar el paquete requiere setuptools. Alternativa sin instalación, desde la raíz: definir `$env:PYTHONPATH="src"` y ejecutar `py -3 -m gravity.cli`. En Linux/macOS usar python3, .venv/bin/python y export PYTHONPATH=src.

## Datos locales

Crear data y reports; colocar el CSV privado como data/trades.csv. No subirlo al repositorio público. El ejemplo examples/trades.synthetic.csv es inventado, no corresponde al trader. Columnas obligatorias, en orden:

| Campo | Semántica |
|---|---|
| trade_id | Identificador local estable |
| symbol | Símbolo mostrado, no identidad de contrato confirmada |
| side | long, short o unknown |
| status | open o closed |
| opened_local, closed_local | ISO 8601 sin offset, hora mostrada; cierre vacío si abierta |
| timezone, exchange | IANA / exchange confirmado; vacío si desconocido |
| entry_price | Precio reportado, posiblemente medio |
| quantity_reported | Magnitud de cantidad, no fills |
| notional_usd_reported | Magnitud en USD del panel, no necesariamente calculada a la entrada |
| size_kind | max, current o unknown |
| realized_pnl_usd, unrealized_pnl_usd | Valores reportados, no reconciliados; vacío si no disponible |
| source, source_row | Procedencia y orden del registro |
| flags | Indicadores de incertidumbre separados por punto y coma |

El catálogo real fue transcrito manualmente de dos imágenes: 23 cerradas, 5 abiertas. Requiere revisión de transcripción. No inferir el momento de primera ejecución ni la zona horaria. Cuatro aperturas simultáneas al inicio del historial pueden ser posiciones heredadas.

## Uso

```powershell
.\.venv\Scripts\gravity.exe catalog --input data/trades.csv
.\.venv\Scripts\gravity.exe audit --input data/trades.csv --symbol BLURUSDT --lookback 30 --output reports/blur-plan.csv
.\.venv\Scripts\gravity.exe audit --input data/trades.csv --symbol BLURUSDT --lookback 30 --limit 12 --online --output reports/blur-probe.csv
```

Sin --online no se conecta a internet. --limit permite acotar un piloto; el resumen distingue tamaño total del plan y filas auditadas. Repetir con un nombre de salida nuevo. Para reproducir fechas de particiones fijar --as-of 2026-12-08. Para analizar más historia usar --lookback 180 y --after 30. El programa siempre añade un día de margen a las fronteras locales y excluye el día UTC en curso; no hace conversión exacta de zona horaria. No usar este plan de particiones como dataset de señales.

## Cobertura

Se usa la convención del [archivo público Binance](https://github.com/binance/binance-public-data):
- klines diarios para resolución configurable (1h por defecto).
- metrics diarios (OI y ratios, contenido sujeto a validación).
- fundingRate mensual, únicamente meses terminados; el mes corriente queda pendiente de una futura integración REST.
- HEAD sin descargar ZIP: available = respuesta 2xx; not_found = 404; forbidden = 403; error = otra respuesta o fallo de red. Ninguno prueba por sí solo existencia de todas las filas, del contrato o exactitud de los datos.
- Los trabajos se deduplican entre posiciones. Límite piloto y pausas para evitar exceso de peticiones. Reintentos limitados; resultados parciales permanecen en CSV. El modo actual no reanuda automáticamente ni verifica checksums, contenido, publicación o timestamp de cada fila.

## Criterio de cierre de fase

1. Revisar las 28 transcripciones con imágenes/exportación.
2. Confirmar exchange, zona horaria, significado del precio y timestamps o registrar bloqueo explícito.
3. Ejecutar auditoría piloto y luego cobertura por símbolo/fecha. Registrar errores, ausencia y limitaciones.
4. Ampliar fuentes para huecos e incluir funding REST, mark/index y microestructura en las fases siguientes.
5. Descargar, comprobar hashes, leer ZIP y medir cobertura por filas en fase 2. No calcular señales todavía.

Las pruebas unitarias usan fixtures sintéticos y respuestas HTTP simuladas; no requieren internet.
