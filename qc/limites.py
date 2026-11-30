"""Nivel 1a · Límites físicos (duros): tabla única para todo METOTEC.

Fuera de estos límites el valor es físicamente imposible (o el sensor está fuera de su rango) → erróneo.
Criterio: OMM (Guía del Sistema Mundial de Observación, 2012: «hard limits») ajustado a Chile y la Antártica chilena,
con margen sobre los récords conocidos para no marcar nunca un extremo real.
Los límites blandos (raro pero posible) están en pruebas.rango_zona (por zona) y pruebas.rango_clima (por estación, mes y hora).
"""

# variable: (mínimo, máximo, unidad, nombre)
FISICO = {
    "T":     (-50, 50, "°C", "temperatura del aire"),
    "Td":    (-70, 35, "°C", "punto de rocío"),
    "HR":    (1, 100, "%", "humedad relativa"),
    "P_est": (450, 1080, "hPa", "presión a nivel de la estación (QFE)"),
    "P_mar": (900, 1080, "hPa", "presión a nivel del mar (QFF/QNH)"),
    "ff":    (0, 150, "kt", "viento medio"),
    "fx":    (0, 200, "kt", "racha"),
    "dd":    (0, 360, "°", "dirección del viento"),
    "rr1m":  (0, 8, "mm", "lluvia en 1 minuto"),
    "rr6":   (0, 300, "mm", "lluvia en 6 horas"),
    "rr24":  (0, 500, "mm", "lluvia en 24 horas"),
    "Rad":   (0, 1600, "W/m²", "radiación solar global"),
}

# nombres de cada módulo → variable de la tabla
ALIAS = {"Ts": "T", "Tx": "T", "Tn": "T", "Tx12": "T", "Tn12": "T", "QFE": "P_est", "QFF": "P_mar", "QNH": "P_mar",
         "ff10": "ff", "ff2": "ff", "fx10": "fx", "dd10": "dd", "dd2": "dd", "RRR6": "rr6"}


def lim(v):
    """(mínimo, máximo) de la variable v, con cualquiera de sus nombres."""
    lo, hi, _, _ = FISICO[ALIAS.get(v, v)]
    return lo, hi


def con_unidad(v):
    lo, hi, u, _ = FISICO[ALIAS.get(v, v)]
    return lo, hi, u


def tabla(nombres):
    """{nombre: (mín, máx)} para los nombres que usa un módulo."""
    return {n: lim(n) for n in nombres}


# ======================================================================= Nivel 2 · comportamiento en el tiempo
# Umbrales únicos para todos los módulos (tiempo real, súper automático, observaciones y series).
# SALTO: cambio entre datos seguidos (≤ 10 min en las automáticas): (sospechoso, erróneo).
#   Pico  = se aleja y vuelve (anterior ≈ siguiente)  → sospechoso/erróneo (casi siempre sensor o digitación).
#   Escalón = se aleja y se queda                      → informativo (puede ser un frente, la brisa, un chubasco),
#             salvo que supere ESCALON_ERROR → erróneo.
SALTO = {"T": (5, 8), "Td": (6, 10), "HR": (30, 45), "P_est": (2, 4), "ff": (15, 25)}
ESCALON_ERROR = {"T": 12, "Td": 15, "HR": 60, "P_est": 6, "ff": 35}
# PICO_HORARIO: observaciones y series horarias (cambio en 1 h que vuelve a la hora siguiente)
PICO_HORARIO = {"T": 6, "Td": 8, "HR": 30, "P_est": 3, "P_mar": 3}
# PEGADO: horas sin ningún cambio. La HR saturada (≥ 97 %) con niebla o lluvia no cuenta.
PEGADO_H = {"T": 3, "Td": 3, "P_est": 3, "HR": 10}
HR_SATURADA = 97
# MESETA: escalón que vuelve al nivel de antes dentro de estas horas (tramo desplazado = falla, como un valor aislado largo)
MESETA_H = 6


def salto(v):
    return SALTO[ALIAS.get(v, v)]


def escalon_error(v):
    return ESCALON_ERROR[ALIAS.get(v, v)]


def pico_horario(v):
    return PICO_HORARIO[ALIAS.get(v, v)]
