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
