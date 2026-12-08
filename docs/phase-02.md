# Fase 2 — Recolección histórica verificada (incremento 1)

## Validación previa reportada por el operador (2026-12-08)

Windows PowerShell, instalación editable 0.1.0 exitosa. Catálogo: 28 observaciones, 23 cerradas, 5 abiertas, 21 símbolos; 28 zonas horarias y exchanges desconocidos, 4 posibles posiciones heredadas. BLUR: 135 archivos planificados con lookback 30, 12/12 respuestas HEAD disponibles en muestra. 6/6 pruebas unitarias aprobadas. Esto verifica el piloto, no toda la cobertura ni la exactitud de las transcripciones. No se publican datos personales ni CSV privado.

## Objetivo del incremento

Descargar solamente objetos con status available de un informe auditado, comprobar SHA-256 contra .CHECKSUM de Binance, leer el CSV dentro del ZIP sin extraerlo, conservar bytes originales y registrar manifiesto de procedencia. Sin dependencias adicionales ni credenciales. El checksum comprueba integridad respecto al publicado, no autenticidad independiente ni calidad financiera.

## Ejecutar en la instalación existente

```powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

.\.venv\Scripts\gravity.exe collect --audit reports/blur-probe.csv --limit 3 --manifest reports/blur-collect-pilot.csv
```

Si el piloto funciona, auditar todos los 135 candidatos y descargar solo los disponibles:

```powershell
.\.venv\Scripts\gravity.exe audit --input data/trades.csv --symbol BLURUSDT --lookback 30 --as-of 2026-12-08 --online --output reports/blur-full-audit.csv
.\.venv\Scripts\gravity.exe collect --audit reports/blur-full-audit.csv --manifest reports/blur-full-collect.csv
```

Usar nombres nuevos para informes; el recolector no sobrescribe manifiestos. Los ZIP verificados se guardan bajo data/raw/binance/um, conservando la ruta de origen. Al repetir, los archivos ya existentes se comprueban contra el checksum remoto y se reutilizan; si difieren, se informa error y no se sobrescriben. No se guardan credenciales ni datos privados en Git.

El manifiesto registra URL, símbolo, dataset, periodo, SHA-256, tamaño, miembro CSV, número de registros no vacíos (incluye cabecera si existe), ruta relativa, instante UTC y estado downloaded/cached/error. Un fallo no detiene los demás objetos; la CLI devuelve código 1 si hubo errores. No se aceptan URLs arbitrarias de los CSV. Los errores requieren revisar el manifiesto y repetir con nombre nuevo; no hay reintentos automáticos en esta versión del recolector.

## Pendiente

- Validación de las seis nuevas pruebas y descarga piloto en el PC; no se ha ejecutado aún desde el asistente.
- Auditoría completa de todos los símbolos y confirmación de zona horaria/exchange; el catálogo sigue siendo evidencia no reconciliada.
- Normalización por esquema real de klines, metrics y fundingRate; timestamps, unidades, deduplicación, huecos, intervalos esperados, checks de OHLC y disponibilidad point-in-time.
- Parquet/DuckDB y reconciliación de fuentes. El contador de registros no es aún una medida de cobertura temporal. No se calculan indicadores ni señales.
- Funding del mes en curso vía REST y cobertura alternativa para archivos ausentes; riesgo de archivos corregidos posteriormente.
