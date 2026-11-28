# CR-DMC 0.1 · 2011-2025

Climatología de referencia DMC para control de calidad (CR-DMC), versión preliminar.

Base para los controles diario, mensual y anual y para la pasada histórica. No es una normal OMM (30 años):
es una climatología de referencia de 15 años, 2011–2025, con datos limpios.

Fuente: SACLIM horaria (rama datos, saclim/<cod>/<año>/); si la estación no tiene, EMA cada 15 min (ema15/).
Limpieza: igual que series_normal (se quitan hallazgos nivel 2, PEGADO, SALTO, PICO de series_h.revisar_estacion; HR = 0).

Criterios:
- Horaria (Ts, Td, HR, QFE, QFF, ff) por mes y hora UTC: un año cuenta si tiene ≥ 15 datos en ese mes y hora;
  la celda vale si hay ≥ 8 años (MIN_AÑOS). Estadísticos: mediana, p01, p05, p95, p99, media, sd, sd robusta (RIC/1,349), n, años.
- Diaria por mes: TxPM (máxima) y TnAM (mínima) de SACLIM; lluvia diaria = suma de RRR6 del día UTC con 4 registros.
  Un año cuenta si tiene ≥ 20 días en el mes. Lluvia: fracción de días ≥ 0,1 mm, p50/p90/p99 de días con lluvia, máximo.
- Mensual: media mensual de Ts (meses con ≥ 20 días con ≥ 18 h) → media y sd entre años (base de anomalías).

Salida: <raiz>/clima_ref/2011-2025/<cod>.json, resumen.csv y LEEME.md.
Uso: python qc/clima_ref.py RAIZ_DATOS [--desde 2011 --hasta 2025] [--cods …]

Estaciones: 137. Generado 2026-11-28 14:29 UTC.
