"""Pruebas fijas: casos ya corregidos que no deben volver a alertar (y sus contrapartes que sí).

Se corren antes de publicar (y en cada pasada de qc.yml):  python qc/casos.py
Para agregar un caso: una función prueba_* que arme la observación y use no_alerta / si_alerta.
"""
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import sensorial as S


# ----------------------------------------------------------------- ayudas
def obs(ww=None, metar=(), CL=None, capas=(), N=None, VV=None, rr6=None, traza=None, W=None, **otros):
    """Observación mínima en el formato de sensorial.leer. metar: códigos FEN (2 RA, 9 BR, 10 FG…).
    capas: [(octas, tipo C, altura m)]."""
    o = {}
    if ww is not None:
        o["WWSINOP"] = {"ww": ww}
    if VV is not None:
        o["VVSINOP"] = {"VV": VV}
    if N is not None:
        o["N"] = {"N": N}
    if CL is not None:
        o["Nubes"] = {"Cl": CL, "Cm": 0, "Ch": 0, "Nh": capas[0][0] if capas else 0}
    if metar:
        o["WWMETAR"] = dict(zip(("FEN1", "FEN2", "FEN3"), metar))
    if capas:
        o["CapaNube"] = {}
        for i, (n, c, h) in enumerate(capas):
            s = "" if i == 0 else str(i + 1)
            o["CapaNube"].update({f"Ns{s}": n, f"C{s}": c, f"hshshs{s}": h})
    if rr6 is not None or traza is not None:
        o["RRR6"] = {"RRR6": rr6 if rr6 is not None else 0, "Traza": traza or 0}
    if W is not None:
        o["W1W2"] = {"W1": W[0], "W2": W[1]}
    for k, x in otros.items():            # QFF=1001, Ts=15.2, VTO=(dd, ff)
        o[k] = {"dd": x[0], "ff": x[1]} if k == "VTO" else {k: x}
    return o


def minutario(t, horas=6, lluvia=None, **cols):
    """Minutario de la automática: horas previas a t, sin lluvia salvo {minuto (Timestamp): mm}; cols: valor fijo (P_mar=1001.2)."""
    m = pd.date_range(t - pd.Timedelta(hours=horas) + pd.Timedelta(minutes=1), t, freq="1min")
    A = pd.DataFrame({"momento": m, "rr1m": 0.0, **cols})
    for k, mm in (lluvia or {}).items():
        A.loc[A["momento"] == k, "rr1m"] = mm
    return A


def reglas(lista, cod):
    return [x for x in lista if x[1] == cod]


FALLAS = []


def no_alerta(lista, cod, caso):
    if reglas(lista, cod):
        FALLAS.append(f"{caso}: alertó {cod} y no debía → {reglas(lista, cod)}")


def si_alerta(lista, cod, caso, nivel=None):
    r = reglas(lista, cod)
    if not r or (nivel is not None and all(x[2] != nivel for x in r)):
        FALLAS.append(f"{caso}: debía alertar {cod}" + (f" nivel {nivel}" if nivel else "") + f" → {r}")


T = pd.Timestamp("2026-11-10 12:00")


# ----------------------------------------------------------------- casos
def prueba_vina_goteo_neblina():
    """Viña: un pulso de 0.1 mm con neblina (BR) = goteo en el embudo, no se exige precipitación."""
    A = minutario(T, lluvia={T - pd.Timedelta(minutes=5): 0.1})
    r = S.precipitacion_hora(T, obs(ww=10, metar=(9,), VV=4000, CL=7, capas=[(8, 7, 300)], N=8), A)
    no_alerta([x for x in r if x[2] == 2], "SPRE", "Viña goteo de neblina (nivel 2)")
    # contraparte: 0.4 mm sin precipitación informada sí es alerta fuerte
    A2 = minutario(T, lluvia={T - pd.Timedelta(minutes=k): 0.1 for k in (3, 6, 9, 12)})
    si_alerta(S.precipitacion_hora(T, obs(ww=10, metar=(9,), VV=4000, N=8), A2), "SPRE", "lluvia real sin ww", nivel=2)


def prueba_e13_solo_metar():
    """Tobalaba / Peldehue: estación sin SYNOP (solo METAR); RRR6 > 0 con el pluviómetro marcando → no E13."""
    hist = {T - pd.Timedelta(hours=k): obs(metar=(), N=6, CL=6, capas=[(6, 6, 900)]) for k in range(1, 6)}
    o = obs(N=6, CL=6, capas=[(6, 6, 900)], rr6=1.2)
    hist[T] = o
    A = minutario(T, lluvia={T - pd.Timedelta(hours=3, minutes=k): 0.2 for k in range(6)})
    no_alerta(S.evolucion(T, o, hist, A), "E13", "Tobalaba/Peldehue E13")
    # contraparte: el pluviómetro en 0 → el RRR6 está mal
    si_alerta(S.evolucion(T, o, hist, minutario(T)), "E13", "RRR6 sin lluvia en pluviómetro", nivel=2)


def prueba_chubasco_con_sc():
    """Chubasco (ww 80) con solo Sc: el Sc también da chubascos → no C10."""
    no_alerta(S.codificacion(obs(ww=80, CL=5, N=7, VV=8000, capas=[(7, 6, 900)])), "C10", "chubasco con Sc")
    si_alerta(S.codificacion(obs(ww=80, CL=7, N=7, VV=8000, capas=[(7, 7, 300)])), "C10", "chubasco con solo St")


def prueba_c36_lluvia_con_fg():
    """ww 60 (lluvia) con FG en el METAR: la precipitación tiene prioridad sobre la niebla → no C36."""
    no_alerta(S.codificacion(obs(ww=60, metar=(2, 10), VV=800, N=8, CL=7, capas=[(8, 7, 200)])), "C36", "C36 ww 60 con FG")
    si_alerta(S.codificacion(obs(ww=2, metar=(10,), VV=800, N=8, CL=7, capas=[(8, 7, 200)])), "C36", "FG con ww 02")


def prueba_cl8_solo_sc():
    """CL 8 (Cu y Sc a distinta altura) con solo la capa de Sc en los grupos 8 → no C40."""
    no_alerta(S.codificacion(obs(CL=8, N=5, capas=[(5, 6, 1200)])), "C40", "CL 8 con solo Sc")
    si_alerta(S.codificacion(obs(CL=8, N=5, capas=[(5, 3, 3000)])), "C40", "CL 8 sin Cu ni Sc")


# ----------------------------------------------------------------- etapa 1 (menos ruido)
def _serie(el, valores, **kw):
    """Horas t-k … t+k con los valores dados (el del medio es la hora revisada)."""
    n = len(valores) // 2
    return {T + pd.Timedelta(hours=i - n): obs(**{el: x}, **kw) for i, x in enumerate(valores)}


def prueba_digitacion_presion():
    """1001, 1001, 1010, 1001 → probable 1001; si el sensor también marcó 1010, fue real."""
    h = _serie("QFF", [1001.0, 1001.2, 1001.1, 1001.0, 1010.0, 1001.0, 1001.1, 1001.2, 1001.0])
    si_alerta(S.digitacion(T, h[T], h, minutario(T, P_mar=1001.1)), "E20", "QFF 1010 entre 1001", nivel=2)
    no_alerta(S.digitacion(T, h[T], h, minutario(T, P_mar=1010.0)), "E20", "QFF 1010 que el sensor confirma")


def prueba_digitacion_direccion():
    h = {T + pd.Timedelta(hours=k): obs(VTO=(200, 12)) for k in (-2, -1, 1, 2)}
    h[T] = obs(VTO=(20, 12))
    si_alerta(S.evolucion(T, h[T], h, minutario(T, dd10=200.0, ff10=12.0)), "E20", "dirección 020 entre 200")
    no_alerta(S.evolucion(T, h[T], h, minutario(T, dd10=20.0, ff10=12.0)), "E20", "giro que el sensor confirma")


def prueba_frente_sensor_solo_grande():
    A = minutario(T, P_mar=1001.0, T=15.0)
    no_alerta(S.frente_sensor(T, obs(QFF=1002.5), A, {"QFF": 0.0}), "SQFF", "QFF 1.5 hPa sobre el sensor")
    si_alerta(S.frente_sensor(T, obs(QFF=1004.0), A, {"QFF": 0.0}), "SQFF", "QFF 3 hPa sobre el sensor")
    no_alerta(S.frente_sensor(T, obs(QFF=1004.0), A, {"QFF": 3.0}), "SQFF", "QFF con diferencia propia de 3 hPa")
    no_alerta(S.frente_sensor(T, obs(Ts=16.2), A), "STs", "Ts 1.2 °C sobre el sensor")
    si_alerta(S.frente_sensor(T, obs(Ts=18), A), "STs", "Ts entera 3 °C sobre el sensor", nivel=1)
    # valor que aparece en algún minuto de la hora previa
    A2 = A.copy(); A2.loc[A2["momento"] == T - pd.Timedelta(minutes=40), "T"] = 18.4
    no_alerta(S.frente_sensor(T, obs(Ts=18.4), A2), "STs", "Ts que marcó el sensor a los 40 min")


def prueba_viento_kmh():
    A = minutario(T, ff10=10.0, dd10=180.0)
    si_alerta(S.frente_sensor(T, obs(VTO=(180, 19)), A), "Sffkmh", "19 km/h con 10 kt en el sensor")
    no_alerta(S.frente_sensor(T, obs(VTO=(180, 12)), A), "Sffkmh", "12 kt con 10 kt en el sensor")
    no_alerta(S.frente_sensor(T, obs(VTO=(180, 18)), A), "Sff", "8 kt de diferencia")


def prueba_visibilidad_y_nubes():
    no_alerta(S.codificacion(obs(ww=10, VV=7000, N=0)), "C02", "neblina con 7 km")
    si_alerta(S.codificacion(obs(ww=5, VV=10000, N=0)), "C03", "calima con 10 km")
    no_alerta(S.codificacion(obs(CL=1, N=3, capas=[(3, 7, 400)])), "C40", "CL 1 con capa de St")


def prueba_traza():
    si_alerta(S.codificacion(obs(N=0, rr6=0.4, traza=1)), "C42", "traza con RRR6 0.4", nivel=1)
    A = minutario(T, lluvia={T - pd.Timedelta(hours=2, minutes=k): 0.1 for k in range(3)})
    si_alerta(S.frente_sensor(T, obs(N=0, rr6=0, traza=1), A), "SRRR6", "traza con 0.3 mm en el pluviómetro", nivel=1)
    h = {T - pd.Timedelta(hours=k): obs(ww=2, N=2) for k in range(1, 6)}
    h[T] = obs(ww=2, N=2, rr6=0, traza=1)
    si_alerta(S.evolucion(T, h[T], h, minutario(T)), "E21", "traza sin fenómenos", nivel=0)


def prueba_extremas_oficiales():
    """La extrema y su hora oficiales (resumen diario) mandan sobre el minutario."""
    import dmc
    # formato real (Frei, 13-11-2026): el lector no debe tomar la dirección del viento ni los «datos» de maxima06
    js = {"datos": {"vientoMaxino": {"10-11-2026": {"maxima": {"direccion": "322", "intensidad": "30.52", "momento": "2026-11-10 09:36:00"}}},
                    "extremas6Horas": {"viento": {"datos": 354, "maxima": {"direccion": "322", "intensidad": "30.52", "momento": "2026-11-10 09:36:00"}}},
                    "temperaturaExtremas": {"10-11-2026": {"maxima06": {"datos": 360, "valor": "0.2", "momento": "2026-11-09 21:05:00"}, "datos": 765,
                                                           "minima": {"valor": "3.37", "momento": "2026-11-10 06:41:00"},
                                                           "maxima": {"valor": "21.84", "momento": "2026-11-10 19:02:00"}}}}}
    of = dmc.extremas_oficiales(js)
    if sorted((x["tipo"], x["valor"]) for x in of) != [("max", 21.84), ("min", 3.37)]:
        FALLAS.append(f"lector del resumen diario → {of}")
    A = minutario(T, horas=13, T=5.0)
    A.loc[A["momento"] == pd.Timestamp("2026-11-10 09:41"), "T"] = 3.4
    bien = {"TnAM": {"TnAM": 3.4, "FechaHora": "2026-11-10 06:41:00"}}        # resumen y observador en hora local (06:41 = 09:41 UTC)
    no_alerta(S.extremas(T, bien, A, "330020", None, of), "SEXT", "TnAM igual a la oficial")
    no_alerta(S.extremas(T, bien, A, "330020", None, of), "SEXH", "TnAM a la hora oficial")
    mala = {"TnAM": {"TnAM": 3.4, "FechaHora": "2026-11-10 05:10:00"}}
    si_alerta(S.extremas(T, mala, A, "330020", None, of), "SEXH", "TnAM con hora distinta de la oficial")
    # mismo valor repetido a la hora que anotó el observador: no es error
    A.loc[A["momento"] == pd.Timestamp("2026-11-10 08:10"), "T"] = 3.4
    no_alerta(S.extremas(T, mala, A, "330020", None, of), "SEXH", "TnAM repetida a la hora anotada")


def prueba_sexf_y_resumen():
    """SEXF: solo avisa si la máxima AM no se ingresó; el resumen diario con 322 °C se descarta y se informa aparte."""
    import dmc
    t0 = pd.Timestamp("2026-11-10 00:00")
    m = pd.date_range(t0 - pd.Timedelta(hours=26) + pd.Timedelta(minutes=1), t0, freq="1min")
    A = pd.DataFrame({"momento": m, "T": 15.0, "rr1m": 0.0})
    A.loc[A["momento"] == pd.Timestamp("2026-11-09 05:30"), "T"] = 25.0       # máxima AM (00–12 UTC del 9)
    A.loc[A["momento"] == pd.Timestamp("2026-11-09 20:00"), "T"] = 20.0       # máxima PM, más baja
    t12 = t0 - pd.Timedelta(hours=12)
    con = {t12: {"TxAM": {"TxAM": 25.0, "FechaHora": "2026-11-09 02:30:00"}}, t0: {}}
    no_alerta(S.extremas(t0, con[t0], A, "330020", con, None), "SEXF", "Tmax AM ya reportada en su bloque")
    sin = {t12: {}, t0: {}}
    r = reglas(S.extremas(t0, sin[t0], A, "330020", sin, None), "SEXF")
    if not r or "Tmax AM" not in r[0][3] or "TxAM" in r[0][3]:
        FALLAS.append(f"SEXF sin ingresar debía avisar con «Tmax AM» → {r}")
    js = {"datos": {"temperaturaExtremas": {"10-11-2026": {"maxima": {"valor": "322.0", "momento": "2026-11-09 05:30:00"},
                                                          "minima": {"valor": "14.0", "momento": "2026-11-09 03:00:00"}}}}}
    ok, mal = dmc.validar_extremas(dmc.extremas_oficiales(js), A)
    if [x["tipo"] for x in mal] != ["max"] or [x["tipo"] for x in ok] != ["min"]:
        FALLAS.append(f"resumen diario: 322 °C debía descartarse → ok={ok} mal={mal}")


def prueba_columnas_ingresado_y_c41():
    """Las alertas traen «ingresado» y «deberia»; C41 usa el nombre según el caso (Td > Ts / HR que no calza)."""
    t = pd.Timestamp("2026-11-12 18:00")
    A = minutario(t, horas=2, T=10.0, Td=8.0, HR=87.0)
    h = S.revisar("330020", {t: obs(Ts=10.0, Td=8.0, HR=50)}, A, horas=1)
    r = [x for x in h if x["regla"] == "C41H"]
    if not r or "HR 87" not in r[0].get("deberia", "") or "HR 50" not in r[0].get("ingresado", ""):
        FALLAS.append(f"C41H: HR 50 con Ts 10 y Td 8 debía dar «HR 87» y mostrar lo ingresado → {r}")
    if any(x["regla"] == "C41" for x in h):
        FALLAS.append("C41 (Td mayor que Ts) no corresponde cuando Td < Ts")
    h = S.revisar("330020", {t: obs(Ts=10.0, Td=11.5, HR=87)}, A, horas=1)
    r = [x for x in h if x["regla"] == "C41"]
    if not r or not r[0].get("deberia", "").startswith("Td 8.0"):
        FALLAS.append(f"C41: Td 11.5 con Ts 10 y sensor Td 8.0 debía dar «Td 8.0» → {r}")


def prueba_campo_cruzado():
    """C60: la Td copiada en la casilla de HR (Arica 26-04-2022: HR 13.8 = Td 13.8) y QFE = QFF."""
    t = pd.Timestamp("2026-11-12 18:00")
    A = minutario(t, horas=2, T=20.0, Td=13.8, HR=66.0)
    h = S.revisar("180005", {t: obs(Ts=20.0, Td=13.8, HR=13.8)}, A, horas=1)
    if not any(x["regla"] == "C60" for x in h):
        FALLAS.append(f"C60: HR 13.8 igual a Td 13.8 debía avisar campo cruzado → {[x['regla'] for x in h]}")
    h = S.revisar("180005", {t: obs(Ts=20.0, Td=13.8, HR=66, QFE=1008.2, QFF=1008.2)}, A, horas=1)
    if not any(x["regla"] == "C60" and "QFE" in x["msg"] for x in h):
        FALLAS.append(f"C60: QFE = QFF debía avisar → {[x['regla'] for x in h]}")
    h = S.revisar("180005", {t: obs(Ts=20.0, Td=13.8, HR=66, QFE=1008.2, QFF=1014.6)}, A, horas=1)
    if any(x["regla"] == "C60" for x in h):
        FALLAS.append("C60: no debía avisar con datos normales")


def prueba_viento_de_2_minutos_y_otra_hora():
    """Sff: el viento anotado no calza con el de 10 min, pero sí con el de 2 min (o con el de 10 min de otra hora): el aviso lo explica."""
    t = pd.Timestamp("2026-11-12 18:00")
    A = minutario(t, horas=2, T=20.0, Td=10.0, HR=52.0, ff10=10.0, dd10=200.0, ff2=22.0, dd2=200.0, fx10=14.0)
    h = S.revisar("230001", {t: obs(Ts=20.0, Td=10.0, HR=52, VTO=(200, 22))}, A, horas=1)
    r = [x for x in h if x["regla"] == "Sff"]
    if not r or "2 minutos" not in r[0]["msg"]:
        FALLAS.append(f"Sff: 22 kt con ff10 10 y ff2 22 debía decir «viento de 2 minutos» → {[x['msg'] for x in r]}")
    A = minutario(t, horas=2, T=20.0, Td=10.0, HR=52.0, ff10=10.0, dd10=200.0, ff2=10.0, dd2=200.0, fx10=14.0)
    A.loc[(A["momento"] > t - pd.Timedelta(minutes=100)) & (A["momento"] <= t - pd.Timedelta(minutes=80)), "ff10"] = 22.0
    h = S.revisar("230001", {t: obs(Ts=20.0, Td=10.0, HR=52, VTO=(200, 22))}, A, horas=1)
    r = [x for x in h if x["regla"] == "Sff"]
    if not r or "otra hora" not in r[0]["msg"]:
        FALLAS.append(f"Sff: 22 kt que se dio hora y media antes debía decir «otra hora» → {[x['msg'] for x in r]}")


def prueba_txam_leida_de_24h():
    """TxAM a las 12 UTC igual a la máxima de ayer en la tarde (fuera del bloque 00–12): el aviso dice «T 24H» en vez de «T 12H»."""
    t = pd.Timestamp("2026-11-29 12:00")
    A = minutario(t, horas=26, T=15.0, Td=8.0, HR=60.0)
    A.loc[(A["momento"] >= pd.Timestamp("2026-11-28 18:00")) & (A["momento"] <= pd.Timestamp("2026-11-28 19:30")), "T"] = 31.2
    A.loc[(A["momento"] >= pd.Timestamp("2026-11-29 06:00")) & (A["momento"] <= pd.Timestamp("2026-11-29 06:20")), "T"] = 18.4
    h = S.revisar("330020", {t: obs(Ts=15.0, Td=8.0, HR=63, TxAM=31.2)}, A, horas=1)
    r = [x for x in h if x["regla"] == "SEXT"]
    if not r or "T 24H" not in r[0]["msg"] or "18.4" not in r[0]["msg"]:
        FALLAS.append(f"SEXT: TxAM 31.2 (máxima de ayer) debía decir «T 24H» y la real 18.4 → {[x['msg'] for x in r]}")


def prueba_racha_contra_viento_medio():
    """C61: racha 15 kt con viento medio 12 kt no corresponde (debe superarlo en 10 kt); racha 25 con 12, sí."""
    t = pd.Timestamp("2026-11-12 18:00")
    o = obs(Ts=20.0, Td=10.0, HR=52, VTO=(200, 12)); o["Racha"] = {"fmfm": 15}
    if not any(x["regla"] == "C61" for x in S.revisar("230001", {t: o}, None, horas=1)):
        FALLAS.append("C61: racha 15 con medio 12 debía avisar")
    o = obs(Ts=20.0, Td=10.0, HR=52, VTO=(200, 12)); o["Racha"] = {"fmfm": 25}
    if any(x["regla"] == "C61" for x in S.revisar("230001", {t: o}, None, horas=1)):
        FALLAS.append("C61: racha 25 con medio 12 no debía avisar")


def prueba_nubosidad_salto_y_oscilacion():
    """E21: N 8 → 0 en una hora sin fenómeno; E22: 8 → 0 → 8 (valor aislado) y 8 7 8 6 0 0 8 (oscila). Con niebla que se disipa, no avisa."""
    t = pd.Timestamp("2026-11-12 18:00")
    h = lambda k: t - pd.Timedelta(hours=k)
    r = S.revisar("330020", {h(1): obs(N=8, ww=2), t: obs(N=0, ww=2)}, None, horas=1)
    if not any(x["regla"] == "E21" for x in r):
        FALLAS.append(f"E21: N 8 → 0 debía avisar → {[x['regla'] for x in r]}")
    r = S.revisar("330020", {h(1): obs(N=8, ww=45, VV=200), t: obs(N=0, ww=2, VV=10000)}, None, horas=1)
    if any(x["regla"] == "E21" for x in r):
        FALLAS.append("E21: niebla que se disipa (8 → 0 con VV 200 → 10000) no debía avisar")
    r = S.revisar("330020", {h(2): obs(N=8, ww=2), h(1): obs(N=0, ww=2), t: obs(N=8, ww=2)}, None, horas=1)
    if not any(x["regla"] == "E22" for x in r):
        FALLAS.append(f"E22: 8 → 0 → 8 debía avisar → {[x['regla'] for x in r]}")
    sec = [8, 7, 8, 6, 0, 0, 8]
    r = S.revisar("330020", {h(6 - i): obs(N=n, ww=2) for i, n in enumerate(sec)}, None, horas=1)
    if not any(x["regla"] in ("E21", "E22") for x in r):
        FALLAS.append(f"E22: secuencia {sec} debía avisar → {[x['regla'] for x in r]}")


def prueba_tiempo_pasado_sin_hora_propia():
    """E10: el ww y el METAR de la propia hora son tiempo presente: no cuentan para W1 W2. Intermedias 3 h, principales 6 h."""
    t = pd.Timestamp("2026-11-13 09:00")
    previas = {t - pd.Timedelta(hours=k): obs(ww=0, W=(2, 0)) for k in (1, 2, 3)}
    solo_hoy = {**previas, t: obs(ww=50, metar=(1,), W=(2, 0))}
    h = [(x["hora"], x["regla"], x["nivel"]) for x in S.revisar("330020", solo_hoy, None, horas=1)]
    no_alerta(h, "E10", "llovizna solo en la hora de la observación (tiempo presente)")
    con_previa = {**previas, t - pd.Timedelta(hours=2): obs(ww=50, W=(2, 0)), t: obs(ww=0, W=(2, 0))}
    h = [(x["hora"], x["regla"], x["nivel"]) for x in S.revisar("330020", con_previa, None, horas=1)]
    si_alerta(h, "E10", "llovizna a las 07 y W1 2 en la observación de las 09")
    t6 = pd.Timestamp("2026-11-13 12:00")
    seis = {t6 - pd.Timedelta(hours=k): obs(ww=0, W=(2, 0)) for k in range(1, 7)}
    seis[t6 - pd.Timedelta(hours=5)] = obs(ww=61, W=(2, 0))
    seis[t6] = obs(ww=0, W=(2, 0))
    h = [(x["hora"], x["regla"], x["nivel"]) for x in S.revisar("330020", seis, None, horas=1)]
    si_alerta(h, "E10", "lluvia 5 h antes en una principal (período de 6 h)")
    seis3 = dict(seis); seis3[t6 - pd.Timedelta(hours=5)] = obs(ww=0, W=(2, 0)); seis3[t6 - pd.Timedelta(hours=7)] = obs(ww=61, W=(2, 0))
    h = [(x["hora"], x["regla"], x["nivel"]) for x in S.revisar("330020", seis3, None, horas=1)]
    no_alerta(h, "E10", "lluvia 7 h antes: fuera del período de 6 h")


def prueba_extremas_empate_sin_aviso_de_hora():
    """Si la mínima real se repite en dos horas del minutario y no hay hora oficial, no se avisa por la hora (SEXH); si no hay empate, sí."""
    t = pd.Timestamp("2026-11-13 12:00")
    def caso(minutos_min):
        A = minutario(t, horas=12, T=5.0)
        for m in minutos_min:
            A.loc[A["momento"] == m, "T"] = 0.0
        o = obs(TnAM=None)
        o["TnAM"] = {"TnAM": 0.0, "FechaHora": "2026-11-13 04:00:00"}      # hora local 04:00 = 07:00 UTC: en ese minuto la estación marcaba 5.0
        return [(x["hora"], x["regla"], x["nivel"]) for x in S.revisar("330019", {t: o}, A, horas=1)]
    no_alerta(caso([pd.Timestamp("2026-11-13 09:02"), pd.Timestamp("2026-11-13 09:41")]), "SEXH", "mínima empatada en 09:02 y 09:41")
    si_alerta(caso([pd.Timestamp("2026-11-13 09:02")]), "SEXH", "mínima en un solo minuto y hora anotada distinta")


def prueba_reglas_saclim_activas():
    """Los Controles Definidos de SACLIM (reglas_sistema.json) siguen cargados y siguen avisando dentro de revisar()."""
    if len(S._COMP) < 300:
        FALLAS.append(f"reglas SACLIM: solo {len(S._COMP)} reglas compiladas")
    t = pd.Timestamp("2026-11-12 18:00")
    h = S.revisar("330020", {t: {"Ts": {"Ts": 10.0}, "Td": {"Td": 12.0}}}, None, horas=1)
    if not [x for x in h if x["tipo"] == "sistema"]:
        FALLAS.append(f"reglas SACLIM: Td 12 con Ts 10 debía avisar una regla del sistema → {[x['regla'] for x in h]}")


# ----------------------------------------------------------------- estaciones automáticas
def _ema(horas, **cols):
    m = pd.date_range(T - pd.Timedelta(hours=horas) + pd.Timedelta(minutes=1), T, freq="1min")
    base = dict(codigo="1", momento=m, T=15.0, Td=5.0, HR=50.0, P_est=955.0, rr1m=0.0, ff10=5.0, dd10=180.0, Rad=0.0)
    base.update(cols)
    D = pd.DataFrame(base)
    D["T"] = D["T"] + (D.index % 7) * 0.1; D["Td"] = D["Td"] + (D.index % 5) * 0.1; D["P_est"] = D["P_est"] + (D.index % 3) * 0.1
    return D


def prueba_ema_hr_pegada():
    import pruebas as P
    no_alerta([("", a["prueba"], a["nivel"]) for a in P.pegados(_ema(9)) if a["var"] == "HR"], "pegado", "HR quieta 9 h")
    si_alerta([("", a["prueba"], a["nivel"]) for a in P.pegados(_ema(11)) if a["var"] == "HR"], "pegado", "HR quieta 11 h")


def prueba_ema_rango_zona():
    import pruebas as P
    E = pd.DataFrame([dict(codigo="1", lat=-20.5, alt=10)])            # norte costero: 5 a 38 °C
    si_alerta([("", a["prueba"], a["nivel"]) for a in P.rango_zona(_ema(1, T=2.0, P_est=1010.0), E)], "rango", "Ts 2 °C en el norte costero", nivel=1)
    no_alerta([("", a["prueba"], a["nivel"]) for a in P.rango_zona(_ema(1, P_est=1010.0), E)], "rango", "Ts 15 °C en el norte costero")


def prueba_ema_episodio():
    import episodios as EP, tempfile
    d = tempfile.mkdtemp()
    al = [dict(codigo="1", prueba="rango", var=v, nivel=2, momento=str(T), valor=1, ref=None, msg="x") for v in ("T", "HR")]
    r, _ = EP.agrupar(al, d, T)
    if len(r) != 1 or "termohigrómetro" not in r[0]["msg"]:
        FALLAS.append(f"episodio: Ts y HR debían ir en un solo aviso del termohigrómetro → {r}")
    _, fin = EP.agrupar([], d, T + pd.Timedelta(hours=2))
    if len(fin) != 1 or fin[0]["episodio"]["sigue"]:
        FALLAS.append(f"episodio: debía terminar al no verse → {fin}")


def prueba_productos_extremas_y_lluvia():
    import productos as PR, tempfile, gzip, json
    from datetime import datetime, timezone
    d = Path(tempfile.mkdtemp())
    ahora = datetime(2026, 11, 13, 20, 5, tzinfo=timezone.utc)           # 17:05 en Santiago (UTC-3)
    filas = ["codigo,momento,T,fx10,rr1m"]
    for h in range(3, 20):                                                 # 00:00 local = 03:00 UTC
        for m in range(0, 60, 10):
            t = f"2026-11-13 {h:02d}:{m:02d}:00"
            filas += [f"A,{t},{15 + (h - 3) / 2},20,0", f"B,{t},10,,0", f"C,{t},{40 if (h, m) == (12, 30) else 12},,0"]   # C: pico aislado de 40 °C
    for h in range(3, 20):
        g = d / "ema" / f"2026/11/13/{h:02d}.csv.gz"; g.parent.mkdir(parents=True, exist_ok=True)
        g.write_bytes(gzip.compress(("\n".join([filas[0]] + [x for x in filas[1:] if f",2026-11-13 {h:02d}:" in x]) + "\n").encode()))
    r = PR.extremas_dia(str(d), ahora)["hoy"]
    if [x["cod"] for x in r["tx"]][:1] != ["A"] or r["tx"][0]["valor"] != 23.0:
        FALLAS.append(f"productos: la máxima debía ser A 23.0 → {r['tx'][:2]}")
    if any(x["cod"] == "C" and x["valor"] > 20 for x in r["tx"]):
        FALLAS.append("productos: el pico aislado de 40 °C no debía entrar al ranking")
    if not r["racha"] or r["racha"][0]["cod"] != "A":
        FALLAS.append(f"productos: la racha debía ser de A → {r['racha']}")
    sen = {"A": {h: {"RRR6": {"RRR6": v, "Traza": 0}} for h, v in (("18", 0.0), ("00", 1.2), ("06", 0.0), ("12", 0.4))}}
    for dia, hs in (("2026/11/12", ("18",)), ("2026/11/13", ("00", "06", "12"))):
        (d / "sensorial" / dia).parent.mkdir(parents=True, exist_ok=True)
        (d / "sensorial" / (dia + ".json.gz")).write_bytes(gzip.compress(json.dumps({"A": {h: sen["A"][h] for h in hs}}).encode()))
    l = PR.lluvia_observador(str(d), ahora)
    if len(l["filas"]) != 1 or l["filas"][0]["total"] != 1.6 or l["filas"][0]["estado"] != "sin referencia":
        FALLAS.append(f"productos: lluvia con observador debía sumar 1.6 mm sin referencia → {l['filas']}")


def prueba_completar_huecos():
    import numpy as np, completar as CP
    ix = pd.date_range("2020-01-01", periods=24 * 365 * 3, freq="h")
    ciclo = 15 + 6 * np.sin((ix.hour - 9) / 24 * 2 * np.pi)
    S = pd.DataFrame({"Ts": ciclo, "Td": ciclo - 5, "HR": 60.0, "QFE": 1000.0, "QFF": 1010.0, "ff": 5.0, "RRR6": 0.0}, index=ix)
    i = 24 * 200 + 8
    S.iloc[i:i + 6] = np.nan                       # hueco de 6 h: se completa
    S.iloc[i + 100:i + 115] = np.nan               # hueco de 15 h: no se completa
    D = CP.completar(S)
    d = D[D.fecha < ix[i + 50]]
    if sorted(d["var"].unique()) != ["HR", "QFE", "QFF", "Td", "Ts"] or len(d) != 30:
        FALLAS.append(f"completar: hueco de 6 h debía dar Ts, Td, HR, QFE y QFF (sin ff ni RRR6) → {d['var'].value_counts().to_dict()}")
    ts = d[d["var"] == "Ts"].set_index("fecha")["valor"]
    if np.abs(ts.to_numpy() - np.asarray(ciclo[i:i + 6])).max() > 0.3:
        FALLAS.append("completar: Ts debía seguir el ciclo diario")
    if D.fecha.between(ix[i + 100], ix[i + 114]).any():
        FALLAS.append("completar: un hueco de 15 h no debe completarse")
    S2 = S.copy(); S2.iloc[:5] = np.nan
    if len(CP.completar(S2)[lambda x: x.fecha < ix[5]]):
        FALLAS.append("completar: sin dato antes del hueco no se completa")


def prueba_neblina_metar_visibilidad():
    """Neblina (BR) con 6000 m: en SACLIM no hay regla de 5000 m, la visibilidad se ingresa tal cual (no avisa); sí avisa sobre 8000 m y bajo 1000 m."""
    import sensorial as SEN
    def obs(vv):
        return {"WWMETAR": {"FEN1": 9, "FEN12": "SD", "FEN13": "SD", "FEN2": "SD", "FEN22": "SD", "FEN23": "SD", "FEN3": "SD", "FEN32": "SD", "FEN33": "SD", "DESC": "SD", "DESC2": "SD", "DESC3": "SD", "IntProx": 2, "IntProx2": "SD", "IntProx3": "SD"},
                "VVMETAR": {"Dv": "SD", "Minima": "SD", "Reinante": vv}}
    mal = lambda vv: [x for x in SEN.reglas_sistema(obs(vv)) if str(x[1]) in ("2972", "3102")] + [x for x in SEN.codificacion(obs(vv)) if x[1] == "C02"]
    if mal(6000):
        FALLAS.append(f"neblina METAR: con 6000 m no debía avisar → {mal(6000)}")
    if not any(x[1] == "C02" for x in mal(9000)) or not any(x[1] == "C02" for x in mal(800)):
        FALLAS.append("neblina METAR: debía avisar con 9000 m y con 800 m")


def prueba_metar_nieve_respalda_w1():
    """METAR con chubascos de nieve (DESC 5 SH + FEN 3 SN) respalda W1 8; SN solo respalda 7; RA 6; TS 9."""
    import sensorial as SEN
    def obs(d, f, i=2):
        W = {k: "SD" for k in ("FEN1", "FEN12", "FEN13", "FEN2", "FEN22", "FEN23", "FEN3", "FEN32", "FEN33", "DESC", "DESC2", "DESC3", "IntProx", "IntProx2", "IntProx3")}
        W.update({"FEN1": f, "DESC": d, "IntProx": i}); return {"WWMETAR": W}
    if SEN.metar_grupos(obs(5, 3)) != ["SHSN"] or SEN.fen_w(obs(5, 3)) != [(8, "SHSN")]:
        FALLAS.append(f"METAR SHSN: {SEN.metar_grupos(obs(5, 3))} {SEN.fen_w(obs(5, 3))}")
    if SEN.fen_w(obs("SD", 3)) != [(7, "SN")] or SEN.fen_w(obs("SD", 2)) != [(6, "RA")] or SEN.fen_w(obs(6, 2)) != [(9, "TSRA")]:
        FALLAS.append("METAR: SN→7, RA→6, TSRA→9")


def prueba_records_temperatura():
    import recordhist as RC
    R = {"330020": {"nombre": "Quinta Normal", "desde": "1990-01-01", "hasta": "2026-11-10", "n": 13000,
                    "tx": {"max": [38.3, "2019-01-26"], "mes": {"1": [38.3, "2019-01-26"], "11": [34.0, "2015-11-30"]}},
                    "tn": {"min": [-3.4, "2007-08-10"], "mes": {"8": [-3.4, "2007-08-10"], "11": [2.0, "2001-11-02"]}}}}
    t = pd.Timestamp("2026-11-17 00:00")
    ob = lambda el, x: {el: {el: x, "FechaHora": "2026-11-16 17:30"}}
    si_alerta(S.extremas_records(t, ob("TxPM", 39.0), "330020", R), "RHA", "máxima sobre el récord de la historia", nivel=1)
    si_alerta(S.extremas_records(t, ob("TxPM", 34.5), "330020", R), "RHM", "máxima sobre el récord del mes", nivel=0)
    no_alerta(S.extremas_records(t, ob("TxPM", 34.5), "330020", R), "RHA", "récord del mes no es de la historia")
    no_alerta(S.extremas_records(t, ob("TxPM", 34.0), "330020", R), "RHM", "igual al récord del mes")
    no_alerta(S.extremas_records(t, ob("TxPM", 25.0), "330020", R), "RHA", "valor normal")
    t2 = pd.Timestamp("2026-11-17 12:00")
    si_alerta(S.extremas_records(t2, ob("TnAM", 1.5), "330020", R), "RHM", "mínima bajo el récord del mes", nivel=0)
    si_alerta(S.extremas_records(t2, ob("TnAM", -4.0), "330020", R), "RHA", "mínima bajo el récord de la historia", nivel=1)
    if S.extremas_records(t, ob("TxPM", 99.0), "999999", R):
        FALLAS.append("récords: una estación sin serie no debía alertar")
    if S.extremas_records(t, ob("TxPM", 99.0), "330020", None):
        FALLAS.append("récords: sin archivo de récords no debía alertar")


def prueba_records_pp_viento():
    import recordhist as RC
    P = {"330020": {"desde": "1995-01-01", "hasta": "2026-11-10", "dia": [111.1, "2002-06-03"], "mes": {"6": [111.1, "2002-06-03"], "11": [30.0, "2015-11-02"]}}}
    V = {"520006": {"desde": "1995-01-01", "hasta": "2026-11-10", "max": [56.0, "2014-08-08"], "mes": {"11": [40.0, "2010-11-20"]}}}
    R = {"p": P, "v": V}
    t = pd.Timestamp("2026-11-17 12:00")
    ob = lambda rr, ff=None: {"RRR6": {"RRR6": rr}, "VTO": {"ff": ff}}
    si_alerta(S.records_pv(t, ob(120.0), "330020", R, {}), "RHP", "RRR6 sobre la máxima diaria", nivel=1)
    si_alerta(S.records_pv(t, ob(35.0), "330020", R, {}), "RHPM", "RRR6 sobre el máximo diario del mes", nivel=0)
    no_alerta(S.records_pv(t, ob(10.0), "330020", R, {}), "RHP", "lluvia normal")
    hist = {t - pd.Timedelta(hours=6 * k): ob(20.0) for k in (1, 2, 3)}
    si_alerta(S.records_pv(t, ob(20.0), "330020", R, hist), "RHPM", "acumulado de 24 h sobre el récord del mes", nivel=0)
    si_alerta(S.records_pv(t, ob(0.0, 60.0), "520006", R, {}), "RHV", "viento sobre el máximo", nivel=1)
    si_alerta(S.records_pv(t, ob(0.0, 45.0), "520006", R, {}), "RHVM", "viento sobre el máximo del mes", nivel=0)
    no_alerta(S.records_pv(t, ob(0.0, 30.0), "520006", R, {}), "RHV", "viento normal")
    if S.records_pv(t, ob(500.0, 500.0), "999999", R, {}) or S.records_pv(t, ob(500.0, 500.0), "330020", None, {}):
        FALLAS.append("récords pp/viento: sin serie no debía alertar")


def prueba_records_fuera_de_rango():
    """Un valor imposible (121 °C) en una serie antigua no puede quedar como récord."""
    import tempfile, json as _j
    import recordhist as RC
    from pathlib import Path as _P
    with tempfile.TemporaryDirectory() as d:
        for v, vals in (("tx", {"02-17": 121.0, "02-18": 26.1}), ("tn", {"07-01": -80.0, "07-02": -3.0})):
            q = _P(d) / "series" / v / "550001"; q.mkdir(parents=True); (q / "1979.json").write_text(_j.dumps(vals))
        R = RC.calcular(d, [{"codigo": "550001", "nombre": "X"}])
        if R["550001"]["tx"]["max"][0] != 26.1 or R["550001"]["tn"]["min"][0] != -3.0:
            FALLAS.append(f"récords: un valor fuera de rango físico no debía contar ({R['550001']['tx']['max']}, {R['550001']['tn']['min']})")


def prueba_records_uno_por_dia():
    h = lambda hr, cod="RHM", msg="Tmax PM 25.0 °C": dict(hora=f"2026-11-17 {hr}:00", regla=cod, msg=msg, nivel=0)
    r = S.una_por_dia([h("12"), h("13", msg="Tmax PM 26.0 °C"), h("14", msg="Tmax PM 26.5 °C")])
    if len(r) != 1 or not r[0]["msg"].endswith("26.5 °C"):
        FALLAS.append(f"récords: debía quedar solo el de la última hora → {r}")
    r = S.una_por_dia([h("12"), h("14", "RHA", "Tmax PM 40.0 °C")])
    if [x["regla"] for x in r] != ["RHA"]:
        FALLAS.append(f"récords: el de la historia debe reemplazar al del mes → {r}")
    r = S.una_por_dia([h("12"), h("12", msg="Tmin AM 5.0 °C"), h("13", cod="E12", msg="otra")])
    if len(r) != 3:
        FALLAS.append(f"récords: elementos distintos y otras reglas se conservan → {r}")


def prueba_ts_fuera_extremas():
    t = pd.Timestamp("2026-11-17 12:00")
    mom = pd.date_range(t - pd.Timedelta(hours=12) + pd.Timedelta(minutes=1), t, freq="1min")
    A = pd.DataFrame({"momento": mom, "T": [10 + 6 * i / len(mom) for i in range(len(mom))]})   # mínima ~10,0 y máxima ~16,0
    ob = lambda x: {"Ts": {"Ts": x}}
    hist = {t - pd.Timedelta(hours=k): ob(12.0) for k in range(1, 12)}
    r = S.ts_fuera_extremas(t, ob(12.0), A, hist)
    if r: FALLAS.append(f"Ts dentro de las extremas no debía alertar → {r}")
    h2 = dict(hist); h2[t - pd.Timedelta(hours=5)] = ob(9.0)
    si_alerta(S.ts_fuera_extremas(t, ob(12.0), A, h2), "SEXC", "Ts bajo la mínima real", nivel=2)
    h3 = dict(hist); h3[t - pd.Timedelta(hours=3)] = ob(19.0)
    si_alerta(S.ts_fuera_extremas(t, ob(12.0), A, h3), "SEXC", "Ts sobre la máxima real", nivel=2)
    if S.ts_fuera_extremas(t - pd.Timedelta(hours=3), ob(30.0), A, h3): FALLAS.append("SEXC: solo se evalúa al cierre de cada período (00 y 12 UTC)")
    if S.ts_fuera_extremas(t, ob(30.0), A.iloc[:300], hist): FALLAS.append("SEXC: con el período incompleto no debía afirmar nada")


def prueba_omitir_1828():
    import historial as HIS, tempfile
    d = tempfile.mkdtemp()
    ahora = pd.Timestamp("2026-11-17 11:20")
    h = lambda hr, cod="1828": dict(regla=cod, hora=f"2026-11-17 {hr}:00")
    if not HIS.omitir_1828(d, "420014", h("05"), ahora): FALLAS.append("1828: Mocopulli siempre se omite")
    if HIS.omitir_1828(d, "330030", h("09"), ahora): FALLAS.append("1828: con menos de 10 h de atraso se mantiene")
    if not HIS.omitir_1828(d, "330030", h("00"), ahora): FALLAS.append("1828: primera vez con más de 10 h de atraso es ingreso tardío")
    if HIS.omitir_1828(d, "330030", h("00", "E12"), ahora): FALLAS.append("1828: otras reglas no se tocan")


def prueba_extremas_repetidas():
    t0 = pd.Timestamp("2026-11-12 12:00")
    def dia(k, val, hm):
        return {"TnAM": {"TnAM": val, "FechaHora": f"2026-11-{12 + k:02d} {hm}"}}
    hist = {t0 + pd.Timedelta(days=k): dia(k, v_, h_) for k, (v_, h_) in enumerate([(12.3, "06:10"), (12.3, "06:10"), (12.3, "06:10")])}
    t = t0 + pd.Timedelta(days=2)
    r = S.extremas_repetidas(t, hist[t], hist)
    si_alerta(r, "SXRA", "3 días con mismo valor y hora", nivel=1)
    no_alerta(r, "SXRV", "ambos reemplaza a valor")
    no_alerta(r, "SXRH", "ambos reemplaza a hora")
    h2 = {k: dict(x) for k, x in hist.items()}; h2[t] = dia(2, 12.3, "06:40")
    r = S.extremas_repetidas(t, h2[t], h2)
    si_alerta(r, "SXRV", "solo el valor repetido", nivel=0); no_alerta(r, "SXRA", "hora distinta"); no_alerta(r, "SXRH", "hora distinta")
    h3 = {k: dict(x) for k, x in hist.items()}; h3[t] = dia(2, 12.9, "06:10")
    r = S.extremas_repetidas(t, h3[t], h3)
    si_alerta(r, "SXRH", "solo la hora repetida", nivel=0); no_alerta(r, "SXRA", "valor distinto"); no_alerta(r, "SXRV", "valor distinto")
    h4 = {k: dict(x) for k, x in hist.items()}; h4[t] = dia(2, 13.5, "05:20")
    r = S.extremas_repetidas(t, h4[t], h4)
    if r:
        FALLAS.append(f"extremas repetidas: valor y hora distintos no debían alertar → {r}")
    if S.extremas_repetidas(t0, hist[t0], {t0: hist[t0]}):
        FALLAS.append("extremas repetidas: sin días anteriores no debía alertar")


def prueba_super_vecinas_viento_lluvia():
    """Super automático: Ts, viento y lluvia contra las vecinas (≥ 3). Cubre el fallo que dejó sin alertas de comparación (_hc sin ingresado/deberia)."""
    import pandas as pd, superauto as SUP
    cods = ["A", "B", "C", "D", "E"]
    E = pd.DataFrame({"codigo": cods, "nombre": cods, "oaci": "", "lat": 0.0, "lon": 0.0, "alt": 100.0})
    V = {c: [x for x in cods if x != c] for c in cods}
    filas = []
    for h in pd.date_range("2026-11-13 18:00", periods=5, freq="h"):
        for c in cods:
            mala = c == "A"
            filas.append(dict(codigo=c, momento=h, T=25.0 if mala else 15.0, Td=8.0, HR=50.0, P_mar=1010.0, ff10=35.0 if mala else 5.0,
                              rr1h=0.0 if mala else 1.5, n=60))
    out = SUP.comparar(pd.DataFrame(filas), E, V, None, ())
    reglas = {x["regla"] for x in out if x["_cod"] == "A"}
    if not {"ZC01", "ZC05", "ZC06"} <= reglas:
        FALLAS.append(f"vecinas: debían salir ZC01, ZC05 y ZC06 y salió {sorted(reglas)}")
    if {x["regla"] for x in out if x["_cod"] == "B"}:
        FALLAS.append("vecinas: la estación sana no debía tener alertas")


def prueba_pluviometros_obstruidos():
    import numpy as np, pluviometros as PL
    h = pd.date_range("2026-11-10 01:00", periods=48, freq="h")
    cods = ["A", "B", "C", "D", "E"]
    E = pd.DataFrame({"codigo": cods, "nombre": cods, "lat": [-39.0, -39.05, -39.1, -39.02, -39.08], "lon": [-72.0, -72.05, -72.1, -72.02, -72.08]})
    llueve = np.zeros(48); llueve[10:16] = 4.0                     # 6 horas de lluvia en la zona
    R = pd.DataFrame({c: llueve.copy() for c in cods}, index=h)
    N = pd.DataFrame(100, index=h, columns=cods)
    R["C"] = 0.0                                                   # C: pluviómetro tapado (marca 0 con dato)
    R.loc[R.index[12:16], "D"] = np.nan; N.loc[N.index[12:16], "D"] = 0     # D: cuatro horas sin dato
    R.loc[R.index[13], "E"] = 0.0                                  # E: una sola hora en 0
    M = pd.DataFrame({c: llueve * 0.8 for c in cods}, index=h)
    est = {e["codigo"]: e for e in PL.analizar(R, N, E, M)}
    if est["C"]["estado"] != "sospecha_obstruccion" or est["C"]["horas_sospechosas"] != 6:
        FALLAS.append(f"pluviómetros: C (0 mm con lluvia en todo el entorno) debía ser sospecha de obstrucción de 6 h → {est['C']['estado']}, {est['C']['horas_sospechosas']} h")
    if est["D"]["estado"] != "sin_dato_con_lluvia":
        FALLAS.append(f"pluviómetros: D (sin dato mientras llovía) debía ser problema de comunicación → {est['D']['estado']}")
    if est["E"]["estado"] != "revisar":
        FALLAS.append(f"pluviómetros: E (una hora en 0) debía quedar «revisar», no obstrucción → {est['E']['estado']}")
    if est["A"]["estado"] != "ok" or est["B"]["estado"] != "ok":
        FALLAS.append("pluviómetros: A y B miden bien y no deben avisar")
    sin = {e["codigo"]: e for e in PL.analizar(R, N, E, None)}      # sin modelo, con 4 vecinas llueve igual: sigue detectándose solo con vecinas?
    if sin["C"]["horas_sospechosas"] != 0:
        FALLAS.append("pluviómetros: con una sola evidencia (vecinas) no debe haber aviso; se piden al menos 2")
    R2 = R.copy(); R2.loc[R2.index[16], "C"] = 12.0               # descarga al destaparse
    d = {e["codigo"]: e for e in PL.analizar(R2, N, E, M)}["C"]
    if not d["episodios"] or not d["episodios"][0]["descarga_tardia"]:
        FALLAS.append("pluviómetros: la descarga de golpe después del episodio debía detectarse")
    R3 = R.copy(); R3["C"] = llueve * 0.1                          # marca 10 % de lo que miden las vecinas, todo el periodo
    r = {e["codigo"]: e for e in PL.analizar(R3, N, E, M)}["C"]
    if r["razon_vecinas"] is None or r["razon_vecinas"] > 0.2 or r["estado"] != "sospecha_obstruccion":
        FALLAS.append(f"pluviómetros: un pluviómetro que marca 10 % de lo de las vecinas debía quedar sospechoso → {r['razon_vecinas']}, {r['estado']}")


def prueba_pluviometros_goteo_y_eventos():
    import numpy as np, pluviometros as PL
    h = pd.date_range("2026-11-10 01:00", periods=72, freq="h")
    cods = ["A", "B", "C", "D"]
    E = pd.DataFrame({"codigo": cods, "nombre": cods, "lat": [-39.0, -39.05, -39.1, -39.02], "lon": [-72.0, -72.05, -72.1, -72.02]})
    N = pd.DataFrame(100, index=h, columns=cods)
    # goteo: C marca 0,1–0,2 mm cada hora durante 14 h con todo el entorno seco
    R = pd.DataFrame(0.0, index=h, columns=cods)
    R.loc[R.index[20:34], "C"] = [0.1, 0.1, 0.2, 0.2, 0.2, 0.1, 0.2, 0.1, 0.2, 0.2, 0.1, 0.2, 0.2, 0.1]
    g = {e["codigo"]: e for e in PL.analizar(R, N, E, None)}
    if g["C"]["estado"] != "sospecha_obstruccion" or not g["C"]["goteo"] or g["C"]["goteo"][0]["horas"] < 12:
        FALLAS.append(f"pluviómetros: 14 h de goteo con el entorno seco debía ser sospecha de obstrucción → {g['C']['estado']}, {g['C']['goteo']}")
    if any(g[c]["goteo"] for c in "ABD"):
        FALLAS.append("pluviómetros: el goteo solo debe avisar en la estación que gotea")
    # llovizna real: las vecinas también marcan 0,1–0,2 → no es goteo
    R2 = pd.DataFrame(0.0, index=h, columns=cods)
    for c in cods:
        R2.loc[R2.index[20:34], c] = 0.1 + 0.1 * (np.arange(14) % 2)
    if any(PL.analizar(R2, N, E, None)[k]["goteo"] for k in range(4)):
        FALLAS.append("pluviómetros: llovizna que miden todas las estaciones no es goteo")
    # dos eventos de lluvia seguidos que C no marca (cada uno de 2 h): lleva tiempo sin marcar
    R3 = pd.DataFrame(0.0, index=h, columns=cods)
    for a in (5, 40):
        R3.loc[R3.index[a:a + 2], ["A", "B", "D"]] = 4.0
    M3 = pd.DataFrame(0.0, index=h, columns=cods)
    for a in (5, 40):
        M3.loc[M3.index[a:a + 2], :] = 1.0
    c3 = {e["codigo"]: e for e in PL.analizar(R3, N, E, M3)}["C"]
    if c3["eventos_sin_marcar"] != 2 or c3["estado"] != "sospecha_obstruccion" or not (c3["sin_marcar_desde"] or "").startswith("2026-11-10 05"):
        FALLAS.append(f"pluviómetros: dos eventos sin marcar debía dar sospecha, desde el primero → {c3['eventos_sin_marcar']}, {c3['estado']}, {c3['sin_marcar_desde']}")
    # el mismo pluviómetro marcando en el segundo evento ya no «lleva» sin marcar
    R4 = R3.copy(); R4.loc[R4.index[40:42], "C"] = 4.0
    c4 = {e["codigo"]: e for e in PL.analizar(R4, N, E, M3)}["C"]
    if c4["eventos_sin_marcar"] != 0:
        FALLAS.append(f"pluviómetros: si marcó en el último evento no debe quedar eventos sin marcar → {c4['eventos_sin_marcar']}")
    # cadencia de 10 min: 6 datos en la hora es hora completa (no «sin dato»)
    N5 = N.copy(); N5["B"] = 100.0
    if {e["codigo"]: e for e in PL.analizar(R3, N5, E, M3)}["B"]["horas_sin_dato"] != 0:
        FALLAS.append("pluviómetros: la cadencia de transmisión no debe contar como falta de dato")


def prueba_pluviometros_satelite():
    import numpy as np, tempfile, pluviometros as PL
    h = pd.date_range("2026-11-10 01:00", periods=24, freq="h")
    cods = ["A", "B", "C"]
    E = pd.DataFrame({"codigo": cods, "nombre": cods, "lat": [-39.0, -39.05, -39.1], "lon": [-72.0, -72.05, -72.1]})
    N = pd.DataFrame(100, index=h, columns=cods)
    M = pd.DataFrame(0.0, index=h, columns=cods); M.loc[h[5:9], :] = 1.0
    res = {h[i]: {"C": [False, True, False, -45.0, 0, 96.0, 90.0, 12.0, 3.5, 6]} for i in range(5, 9)}
    S, C = PL.tablas_satelite(res, list(h))
    # vecinas lluevendo + nube fría + modelo, y C marca 0 → sospechoso
    R = pd.DataFrame(0.0, index=h, columns=cods); R.loc[h[5:9], ["A", "B"]] = 3.0
    c = {e["codigo"]: e for e in PL.analizar(R, N, E, M, S, None, C, res)}["C"]
    det = (c["episodios"] or [{}])[0].get("detalle") or []
    if not det or not any(d["tope"] == -45.0 and d["fria"] and d["sospechosa"] for d in det):
        FALLAS.append(f"pluviómetros: el detalle del episodio debía traer el tope de nube del satélite → {det[:2]}")
    d0 = next((d for d in det if d["sospechosa"]), {})
    vecs = d0.get("vecs", [])
    if (d0.get("nub10"), d0.get("nub30"), d0.get("frio30"), d0.get("rr10"), d0.get("imagenes")) != (96.0, 90.0, 12.0, 3.5, 6) \
            or [v[0] for v in vecs] != ["B", "A"] or not (0 < vecs[0][1] < vecs[1][1]) or [v[2] for v in vecs] != [3.0, 3.0] or d0.get("mod3") != [0.0, 1.0, 1.0]:
        FALLAS.append(f"pluviómetros: el detalle debía traer vecinas una a una (nombre, km, mm), el modelo de 3 horas y los datos de la imagen → {d0}")
    if c["horas_sospechosas"] != 4:
        FALLAS.append(f"pluviómetros: vecinas con lluvia + nube fría + modelo y 0 mm debía dar 4 h sospechosas → {c['horas_sospechosas']}")
    # las vecinas miden 0 aunque el modelo y el satélite digan lluvia → no se sospecha de C (coherente con sus vecinas)
    R0 = pd.DataFrame(0.0, index=h, columns=cods)
    if {e["codigo"]: e for e in PL.analizar(R0, N, E, M, S, None, C)}["C"]["horas_sospechosas"] != 0:
        FALLAS.append("pluviómetros: con las vecinas secas, modelo y satélite solos no deben sospechar de la estación")
    # estación aislada (sin vecinas a ≤ 60 km): modelo + satélite sí valen
    E2 = pd.DataFrame({"codigo": ["Z"], "nombre": ["Z"], "lat": [-45.0], "lon": [-72.0]})
    S2z, C2z = PL.tablas_satelite({h[i]: {"Z": [False, True, False, -45.0, 0]} for i in range(5, 9)}, list(h))
    z = PL.analizar(pd.DataFrame(0.0, index=h, columns=["Z"]), pd.DataFrame(100, index=h, columns=["Z"]), E2, pd.DataFrame(1.0, index=h, columns=["Z"]), S2z, None, C2z)[0]
    if z["horas_sospechosas"] != 4:
        FALLAS.append(f"pluviómetros: una estación aislada con modelo + satélite debía sospecharse → {z['horas_sospechosas']}")
    # una sola evidencia (solo las vecinas, sin modelo ni satélite) no alerta
    if {e["codigo"]: e for e in PL.analizar(R, N, E, None)}["C"]["horas_sospechosas"] != 0:
        FALLAS.append("pluviómetros: con solo las vecinas como evidencia no debe alertar")
    # efecto contrario: B marca 1,2 mm con el cielo totalmente despejado, vecinas secas y modelo seco, en dos horas
    R2 = pd.DataFrame(0.0, index=h, columns=cods); R2.loc[h[10:12], "B"] = 1.2
    res2 = {h[i]: {c_: [False, False, True, None, 0] for c_ in cods} for i in range(8, 14)}
    S2, C2 = PL.tablas_satelite(res2, list(h))
    b = {e["codigo"]: e for e in PL.analizar(R2, N, E, None, S2, None, C2)}["B"]
    if len(b["lluvia_con_cielo_despejado"]) != 2 or b["estado"] != "revisar":
        FALLAS.append(f"pluviómetros: lluvia con cielo despejado debía quedar en «revisar» → {b['estado']}, {b['lluvia_con_cielo_despejado']}")
    # si las vecinas también miden, no es anómala
    R3 = R2.copy(); R3.loc[h[10:12], ["A", "C"]] = 2.0
    if {e["codigo"]: e for e in PL.analizar(R3, N, E, None, S2, None, C2)}["B"]["lluvia_con_cielo_despejado"]:
        FALLAS.append("pluviómetros: con lluvia en las vecinas no es «lluvia con cielo despejado»")
    # el archivo diario acumula las horas y se puede leer
    with tempfile.TemporaryDirectory() as d:
        PL.archivar_satelite(d, {h[3]: {"A": [True, True, False, -50.0, 2]}}); PL.archivar_satelite(d, {h[4]: {"A": [False, False, True, None, 0]}})
        L = PL.leer_satelite(d, h[0], h[-1])
        if sorted(L) != [h[3], h[4]] or L[h[3]]["A"][0] is not True:
            FALLAS.append(f"pluviómetros: el archivo de satélite debía acumular y leerse → {sorted(L)}")


def prueba_imerg():
    import numpy as np, tempfile, imerg as IM, pluviometros as PL
    xml = ('<ColorMaps><ColorMap><Entries><ColorMapEntry rgb="128,128,128" transparent="true" nodata="true" ref="0"/>'
           '<ColorMapEntry rgb="191,191,191" transparent="true" sourceValue="[-INF,0.1)" value="[-INF,0.1)" ref="1"/>'
           '<ColorMapEntry rgb="0,118,78" transparent="false" sourceValue="[0.1,0.2)" value="[0.1,0.2)" ref="2"/>'
           '<ColorMapEntry rgb="255,200,0" transparent="false" sourceValue="[4,6)" value="[4,6)" ref="3"/>'
           '<ColorMapEntry rgb="68,3,60" transparent="false" sourceValue="[50,+INF)" value="[50,+INF)" ref="4"/></Entries></ColorMap></ColorMaps>')
    cm = IM.leer_colormap(xml)
    casos = [((191, 191, 191, 0), 0.0), ((128, 128, 128, 0), None), ((0, 118, 78, 255), 0.15), ((250, 198, 3, 255), 5.0), ((68, 3, 60, 255), 50.0)]
    for px, esp in casos:
        v = IM.mm_pixel(px, cm)
        if (v is None) != (esp is None) or (v is not None and abs(v - esp) > 1e-9):
            FALLAS.append(f"imerg: el píxel {px} debía dar {esp} mm/h → {v}")
    # geometría: Santiago en el mosaico (fila 6, columna 6) y el píxel dentro de los 512
    r, c, y, x = IM.posicion(-33.4, -70.7)
    if (r, c) != (6, 6) or not (0 <= y < 512 and 0 <= x < 512):
        FALLAS.append(f"imerg: el punto de Santiago debía caer en el mosaico (6, 6) → {(r, c, y, x)}")
    px_ = 18 / 512
    if abs((90 - (-33.4)) - (r * 18 + y * px_)) > px_ or abs((-70.7 + 180) - (c * 18 + x * px_)) > px_:
        FALLAS.append("imerg: el píxel no corresponde a la coordenada")
    # archivo y tabla por hora: promedio de los pasos :00 y :30 de la hora cerrada (h−1, h]
    h = pd.Timestamp("2026-11-10 10:00")
    with tempfile.TemporaryDirectory() as d:
        IM.guardar_paso(d, pd.Timestamp("2026-11-10 09:00"), {"A": 4.0, "B": 0.0})
        IM.guardar_paso(d, pd.Timestamp("2026-11-10 09:30"), {"A": 2.0})
        T = IM.tabla(d, [h, h + pd.Timedelta(hours=1)], ["A", "B"])
        if abs(T.at[h, "A"] - 3.0) > 1e-9 or T.at[h, "B"] != 0.0 or not np.isnan(T.at[h + pd.Timedelta(hours=1), "A"]):
            FALLAS.append(f"imerg: la tabla por hora debía promediar los dos pasos y dejar NaN donde no hay → {T.to_dict()}")
    # como evidencia: vecinas con lluvia + IMERG (sin modelo) y la estación en 0 → sospechosa; IMERG solo, no
    hh = pd.date_range("2026-11-10 01:00", periods=24, freq="h")
    E = pd.DataFrame({"codigo": ["A", "B", "C"], "nombre": ["A", "B", "C"], "lat": [-39.0, -39.05, -39.1], "lon": [-72.0, -72.05, -72.1]})
    N = pd.DataFrame(100, index=hh, columns=["A", "B", "C"])
    R = pd.DataFrame(0.0, index=hh, columns=["A", "B", "C"]); R.loc[hh[5:9], ["A", "B"]] = 3.0
    I = pd.DataFrame(np.nan, index=hh, columns=["A", "B", "C"]); I.loc[hh[5:9], "C"] = 2.0
    c = {e["codigo"]: e for e in PL.analizar(R, N, E, None, None, I)}["C"]
    if c["horas_sospechosas"] < 4 or not c["episodios"][0]["evidencia"]["imerg"] or c["episodios"][0]["detalle"][0]["imerg"] is None:
        FALLAS.append(f"pluviómetros: vecinas con lluvia + IMERG y 0 mm debía sospechar, con IMERG en el detalle → {c['horas_sospechosas']}")
    R0 = pd.DataFrame(0.0, index=hh, columns=["A", "B", "C"])
    if {e["codigo"]: e for e in PL.analizar(R0, N, E, None, None, I)}["C"]["horas_sospechosas"] != 0:
        FALLAS.append("pluviómetros: con las vecinas secas, IMERG solo no debe sospechar")


def prueba_metar_forma():
    """Errores de cifrado del tiempo presente METAR (guía): válidas no avisan, imposibles sí."""
    import sensorial as SEN
    def obs(*grupos, ts=2.0, hr=95.0, ff=20.0):
        W = {k: "SD" for k in ("FEN1", "FEN12", "FEN13", "FEN2", "FEN22", "FEN23", "FEN3", "FEN32", "FEN33", "DESC", "DESC2", "DESC3", "IntProx", "IntProx2", "IntProx3")}
        for n, (i, d, f) in enumerate(grupos):
            suf = ["", "2", "3"][n]
            W["IntProx" + suf] = i
            W["DESC" + suf] = d if d is not None else "SD"
            for k, x in zip((["FEN1", "FEN2", "FEN3"], ["FEN12", "FEN22", "FEN32"], ["FEN13", "FEN23", "FEN33"])[n], f):
                W[k] = x
        return {"WWMETAR": W, "Ts": {"Ts": ts}, "HR": {"HR": hr}, "VTO": {"ff": ff}, "WWSINOP": {"ww": "SD"}}      # WWSINOP: lo ingresa un observador (no es importada)
    regs = lambda *g, **k: sorted({c for c, _, _ in SEN.metar_forma(obs(*g, **k), k.get("hr", 95.0), k.get("ts", 2.0), k.get("ff", 20.0))})
    for nombre, g in {"SN BLSN": [(2, None, [3]), (2, 4, [3])], "VCSH": [(4, 5, [])], "VCTS": [(4, 6, [])], "VCFG": [(4, None, [10])], "-FZRA": [(1, 7, [2])], "FZFG": [(2, 7, [10])], "BCFG": [(2, 2, [10])], "TSRA": [(2, 6, [2])], "+TSRA": [(3, 6, [2])], "SN BR": [(2, None, [3]), (2, None, [9])], "-RA BR": [(1, None, [2]), (2, None, [9])],
                      "-SHRA": [(1, 5, [2])], "+RA": [(3, None, [2])], "-RASN": [(1, None, [2, 3])]}.items():
        if regs(*g):
            FALLAS.append(f"METAR válido {nombre} no debía avisar: {regs(*g)}")
    for nombre, g, esp in (("BR y FG", [(2, None, [9]), (2, None, [10])], "C43"), ("-BR", [(1, None, [9])], "C45"), ("+FG", [(3, None, [10])], "C45"), ("-BLSN", [(1, 4, [3])], "C45"), ("-DRSN", [(1, 3, [3])], "C45"), ("-FZFG", [(1, 7, [10])], "C45"),
                           ("SHDZ", [(2, 5, [1])], "C46"), ("SH solo", [(2, 5, [])], "C46"), ("BLRA", [(2, 4, [2])], "C47"), ("DRRA", [(2, 3, [2])], "C47"), ("VCRA", [(4, None, [2])], "C53"), ("VCBR", [(4, None, [9])], "C53"), ("MIBR", [(2, 1, [9])], "C54"), ("BCRA", [(2, 2, [2])], "C54"), ("TSDZ", [(2, 6, [1])], "C55"), ("FZSN", [(2, 7, [3])], "C57"), ("FZBR", [(2, 7, [9])], "C57"), ("-RA RA", [(1, None, [2]), (2, None, [2])], "C44"),
                           ("-RA SN separados", [(1, None, [2]), (1, None, [3])], "C52"), ("BR HZ", [(2, None, [9]), (2, None, [15])], "C49")):
        if esp not in regs(*g):
            FALLAS.append(f"METAR {nombre}: debía salir {esp} y salió {regs(*g)}")
    # tiempo reciente: no puede repetir el tiempo presente del METAR ni el ww del SYNOP
    ob = obs((2, None, [2])); ob["reWW"] = {"reWW": 4, "reWW2": "SD", "reWW3": "SD"}
    if "C58" not in {c for c, _, _ in SEN.metar_forma(ob, 95.0, 2.0, 20.0)}:
        FALLAS.append("METAR RERA con RA en el tiempo presente: debía salir C58")
    ob = obs((2, None, [9])); ob["reWW"] = {"reWW": 4, "reWW2": "SD", "reWW3": "SD"}
    if {c for c, _, _ in SEN.metar_forma(ob, 95.0, 2.0, 20.0, None, 61)} != {"C59"}:
        FALLAS.append("METAR RERA con ww 61: debía salir solo C59 (RERA con BR es válido)")
    if {c for c, _, _ in SEN.metar_forma(ob, 95.0, 2.0, 20.0, None, 10)}:
        FALLAS.append("METAR -RA BR con RERA y ww 10: no debía avisar")
    if "C50" not in regs((2, None, [10]), ts=-3.0) or "C51" not in regs((2, None, [10]), hr=70.0) or "C48" not in regs((2, 4, [3]), ff=5.0) or "C48" not in regs((2, 3, [3]), ff=5.0):
        FALLAS.append("METAR: FG bajo 0 °C, FG con HR baja y DRSN con poco viento debían avisar")


# ----------------------------------------------------------------- vecinas externas (INIA…): solo comparación
def _ext(vec, horas, **vals):
    """Ext de prueba: vec {cod DMC: [ids]}; vals {var: {id: valor fijo}} (T, HR, ff10, P_mar, rr1h) para todas las horas."""
    import externas_vec as EV
    ids = sorted({i for L in vec.values() for i in L})
    filas = []
    for i in ids:
        for h in horas:
            f = dict(codigo=i, momento=h, T=np_nan, Td=np_nan, HR=np_nan, P_mar=np_nan, ff10=np_nan, rr1h=np_nan, n=np_nan)
            for v, d in vals.items():
                if i in d:
                    f[v] = d[i]
            if f["rr1h"] == f["rr1h"]:
                f["n"] = 60
            filas.append(f)
    cat = {i: dict(id=i, lat=0.0, lon=0.0, alt=100.0, inst=i.split(":")[0]) for i in ids}
    return EV.Ext(pd.DataFrame(filas), cat, vec, [])


np_nan = float("nan")


def _red(cods, **por_cod):
    """E, V y H horario (5 h) de estaciones DMC sin diferencias salvo las de por_cod: {var: {cod: valor}}."""
    E = pd.DataFrame({"codigo": cods, "nombre": cods, "oaci": "", "lat": 0.0, "lon": 0.0, "alt": 100.0})
    V = {c: [x for x in cods if x != c] for c in cods}
    base = dict(T=15.0, Td=8.0, HR=50.0, P_mar=1010.0, ff10=5.0, rr1h=0.0)
    horas = list(pd.date_range("2026-11-13 18:00", periods=5, freq="h"))
    filas = [dict(codigo=c, momento=h, n=60, **{v: por_cod.get(v, {}).get(c, x) for v, x in base.items()}) for h in horas for c in cods]
    return E, V, pd.DataFrame(filas), horas


def prueba_externas_conversiones():
    import externas_vec as EV, pruebas as P
    h = "2026-11-13T18"
    cat = {"INIA:1": dict(id="INIA:1", lat=0.0, lon=0.0, alt=0.0), "INIA:2": dict(id="INIA:2", lat=0.0, lon=0.0, alt=1600.0), "INIA:3": dict(id="INIA:3", lat=0.0, lon=0.0, alt=500.0),
           "INIA:4": dict(id="INIA:4", lat=0.0, lon=0.0, alt=None)}
    datos = {"TA": {i: {h: 20.0} for i in cat}, "HR": {i: {h: 50.0} for i in cat}, "VV": {i: {h: [37.04, 60.0, 180.0]} for i in cat},
             "PS": {"INIA:1": {h: 1010.0}, "INIA:2": {h: 830.0}, "INIA:3": {h: 950.0}}, "PP": {i: {h: 1.2} for i in cat}}
    D = EV.tabla(datos, cat).set_index("codigo")
    if "INIA:4" in D.index:
        FALLAS.append("externas: una estación sin altura no debe usarse como vecina")
    r = D.loc["INIA:1"]
    if abs(r["ff10"] - 20.0) > 0.01:
        FALLAS.append(f"externas: 37,04 km/h debían ser 20 kt → {r['ff10']}")
    if abs(P.hr_magnus(r["T"], r["Td"]) - 50.0) > 0.3:
        FALLAS.append(f"externas: Td calculada desde TA y HR no devuelve la HR → {r['Td']}")
    if abs(r["P_mar"] - 1010.0) > 0.01:
        FALLAS.append(f"externas: a 0 m el QFF es la presión de estación → {r['P_mar']}")
    if D.loc["INIA:2", "P_mar"] == D.loc["INIA:2", "P_mar"]:
        FALLAS.append("externas: sobre 1500 m no debe haber QFF")
    q = D.loc["INIA:3", "P_mar"]
    if not 1005 < q < 1015:
        FALLAS.append(f"externas: QFF a 500 m con 950 hPa debía rondar 1010 → {q}")
    off = EV.tabla(datos, cat, off=["INIA:3"])
    if "INIA:3" in set(off["codigo"]):
        FALLAS.append("externas: una estación desactivada no debe entrar")
    mal = {**datos, "PS": {"INIA:1": {h: 700.0}}}      # presión incoherente con la altura
    if EV.tabla(mal, cat).set_index("codigo").loc["INIA:1", "P_mar"] == EV.tabla(mal, cat).set_index("codigo").loc["INIA:1", "P_mar"]:
        FALLAS.append("externas: presión de estación incoherente con la altura debía descartarse")


def prueba_externas_tope_y_peso():
    import externas_vec as EV
    cat = {f"INIA:{k}": dict(id=f"INIA:{k}", lat=0.01 * k, lon=0.0, alt=100.0) for k in range(1, 8)}
    cat["INIA:99"] = dict(id="INIA:99", lat=3.0, lon=0.0, alt=100.0)          # lejos (> 80 km)
    cat["INIA:98"] = dict(id="INIA:98", lat=0.0, lon=0.0, alt=900.0)          # mucha diferencia de altura
    E = pd.DataFrame({"codigo": ["A"], "lat": [0.0], "lon": [0.0], "alt": [100.0]})
    v = EV.vecinas_ext(E, cat)["A"]
    if v != [f"INIA:{k}" for k in range(1, 5)]:
        FALLAS.append(f"externas: debían quedar las {EV.TOPE_EXT} más cercanas y aptas → {v}")
    if abs(EV.mediana_pond([15, 15, 25, 25, 25], [1, 1, .5, .5, .5]) - 15) > 1e-9:
        FALLAS.append("externas: 3 externas de peso 0,5 no deben imponerse a 2 DMC")
    if EV.suficiente([.5, .5, .5]) or not EV.suficiente([1, .5, .5, .5]) or EV.suficiente([1, 1]):
        FALLAS.append("externas: mínimo de 3 vecinas y peso 2,5")


def prueba_super_vecinas_externas():
    """Con solo 2 DMC vecinas no hay comparación; con 3 externas de apoyo sí. Las externas no generan alertas propias, no mandan sobre las DMC y no tumban la comparación."""
    import superauto as SUP
    ids = ["INIA:1", "INIA:2", "INIA:3"]
    E, V, H, horas = _red(["A", "B", "C"], T={"A": 25.0})
    V = {"A": ["B", "C"], "B": ["A", "C"], "C": ["A", "B"]}
    X = _ext({"A": ids, "B": [], "C": []}, horas, T={i: 15.0 for i in ids}, HR={i: 50.0 for i in ids}, ff10={i: 5.0 for i in ids})
    if [x for x in SUP.comparar(H, E, V, None, ()) if x["_cod"] == "A" and x["regla"] == "ZC01"]:
        FALLAS.append("super externas: con 2 vecinas DMC y sin externas no debía comparar")
    err = []
    out = SUP.comparar(H, E, V, None, (), X=X, errores=err)
    za = [x for x in out if x["_cod"] == "A" and x["regla"] == "ZC01"]
    if not za or "externas" not in za[0]["msg"] or "INIA 3" not in za[0]["msg"]:
        FALLAS.append(f"super externas: debía alertar ZC01 con una línea sobre las externas → {[x['msg'] for x in za]}")
    if err or any(str(x["_cod"]).startswith("INIA") for x in out):
        FALLAS.append(f"super externas: sin errores y sin alertas de externas → {err}, {[x['_cod'] for x in out]}")
    # 2 DMC iguales a A (25 °C) y 3 externas a 15 °C: por peso no deciden → A no alerta
    E2, V2, H2, horas2 = _red(["A", "B", "C"], T={"A": 25.0, "B": 25.0, "C": 25.0})
    out2 = SUP.comparar(H2, E2, {"A": ["B", "C"], "B": ["A", "C"], "C": ["A", "B"]}, None, (), X=_ext({"A": ids, "B": [], "C": []}, horas2, T={i: 15.0 for i in ids}))
    if [x for x in out2 if x["_cod"] == "A"]:
        FALLAS.append("super externas: 3 externas distintas no deben imponerse a 2 DMC concordantes")
    # lluvia: A no marca; 2 DMC + 2 externas con 1,5 mm/h (peso 3) avisan; 1 DMC + 2 externas (peso 2) no alcanzan el mínimo de 2,5
    E3, V3, H3, h3 = _red(["A", "B", "C"], rr1h={"A": 0.0, "B": 1.5, "C": 1.5})
    ids2 = ["INIA:1", "INIA:2"]
    o3 = SUP.comparar(H3, E3, {"A": ["B", "C"], "B": ["A", "C"], "C": ["A", "B"]}, None, (), X=_ext({"A": ids2, "B": [], "C": []}, h3, rr1h={i: 1.5 for i in ids2}))
    if "ZC06" not in {x["regla"] for x in o3 if x["_cod"] == "A"}:
        FALLAS.append("super externas: pluviómetro en 0 con 2 DMC y 2 externas lloviendo debía avisar ZC06")
    o3b = SUP.comparar(H3, E3, {"A": ["B"], "B": ["A"], "C": []}, None, (), X=_ext({"A": ids2, "B": [], "C": []}, h3, rr1h={i: 1.5 for i in ids2}))
    if "ZC06" in {x["regla"] for x in o3b if x["_cod"] == "A"}:
        FALLAS.append("super externas: con 1 DMC y 2 externas (peso 2) no debía avisar")
    # el error de una estación se registra y no borra las alertas de las demás
    E4, V4, H4, _ = _red(["A", "B", "C", "D", "E"], T={"A": 25.0})
    orig = SUP._comparar_est
    def falla(cod, *a, **k):
        if cod == "B":
            raise ValueError("prueba")
        return orig(cod, *a, **k)
    SUP._comparar_est = falla
    try:
        err4 = []
        o4 = SUP.comparar(H4, E4, V4, None, (), errores=err4)
    finally:
        SUP._comparar_est = orig
    if len(err4) != 1 or "B" not in err4[0] or "ZC01" not in {x["regla"] for x in o4 if x["_cod"] == "A"}:
        FALLAS.append(f"super externas: el fallo de una estación debía registrarse sin tumbar a las demás → {err4}, {[x['regla'] for x in o4]}")


def prueba_pruebas_vecinas_lluvia_externas():
    import pruebas as P
    ids = ["INIA:1", "INIA:2", "INIA:3"]
    E, V, H, horas = _red(["A", "B", "C"], T={"A": 25.0})
    V = {"A": ["B", "C"], "B": ["A", "C"], "C": ["A", "B"]}
    X = _ext({"A": ids, "B": [], "C": []}, horas, T={i: 15.0 for i in ids}, Td={i: 8.0 for i in ids})
    if [a for a in P.vecinas(H, E, V) if a["codigo"] == "A"]:
        FALLAS.append("pruebas.vecinas: con 2 vecinas no debía comparar")
    r = [a for a in P.vecinas(H, E, V, X) if a["codigo"] == "A" and a["var"] == "T"]
    if not r or "externas" not in r[0]["msg"]:
        FALLAS.append(f"pruebas.vecinas: con externas de apoyo debía alertar Ts → {r}")
    # lluvia: A 0 mm, modelo 5 mm/3 h, vecinas DMC 4 mm
    E2, V2, H2, h2 = _red(["A", "B"], rr1h={"A": 0.0, "B": 1.4})
    M = H2[["codigo", "momento", "rr1h"]].copy(); M["rr1h"] = 1.7
    V2 = {"A": ["B"], "B": ["A"]}
    ext2 = _ext({"A": ["INIA:1", "INIA:2"], "B": []}, h2, rr1h={"INIA:1": 1.4, "INIA:2": 1.4})
    if [a for a in P.lluvia(H2, M, V2) if a["codigo"] == "A"]:
        FALLAS.append("pruebas.lluvia: con una sola vecina no debía avisar")
    if not [a for a in P.lluvia(H2, M, V2, ext2) if a["codigo"] == "A"]:
        FALLAS.append("pruebas.lluvia: con 1 DMC y 2 externas lloviendo debía avisar posible pluviómetro obstruido")


def prueba_pluviometros_externas():
    import numpy as np, pluviometros as PL
    h = pd.date_range("2026-11-10 01:00", periods=24, freq="h")
    cods = ["A", "C"]
    E = pd.DataFrame({"codigo": cods, "nombre": cods, "lat": [-39.0, -39.1], "lon": [-72.0, -72.1]})
    llueve = np.zeros(24); llueve[6:12] = 4.0
    R = pd.DataFrame({"A": llueve.copy(), "C": 0.0}, index=h)
    N = pd.DataFrame(100, index=h, columns=cods)
    M = pd.DataFrame({c: llueve * 0.8 for c in cods}, index=h)
    if {e["codigo"]: e for e in PL.analizar(R, N, E, M)}["C"]["horas_sospechosas"] != 0:
        FALLAS.append("pluviómetros externas: con una sola vecina DMC no debe haber aviso")
    pp = pd.DataFrame({"INIA:1": llueve.copy(), "INIA:2": llueve.copy()}, index=h)
    EXT = dict(pp=pp, cat={"INIA:1": dict(lat=-39.02, lon=-72.02), "INIA:2": dict(lat=-39.05, lon=-72.05)})
    r = {e["codigo"]: e for e in PL.analizar(R, N, E, M, EXT=EXT)}
    if r["C"]["horas_sospechosas"] != 6 or r["C"]["estado"] != "sospecha_obstruccion":
        FALLAS.append(f"pluviómetros externas: con 1 DMC y 2 externas lloviendo debía haber 6 h sospechosas → {r['C']['horas_sospechosas']}, {r['C']['estado']}")
    if set(r) != {"A", "C"}:
        FALLAS.append(f"pluviómetros externas: las externas no son estaciones del resultado → {set(r)}")
    EXT["cat"]["INIA:1"] = dict(lat=-30.0, lon=-72.0); EXT["cat"]["INIA:2"] = dict(lat=-30.0, lon=-72.0)     # lejos (> 60 km)
    if {e["codigo"]: e for e in PL.analizar(R, N, E, M, EXT=EXT)}["C"]["horas_sospechosas"] != 0:
        FALLAS.append("pluviómetros externas: externas a más de 60 km no cuentan")


if __name__ == "__main__":
    pruebas = [f for k, f in sorted(globals().items()) if k.startswith("prueba_")]
    for f in pruebas:
        try:
            f()
        except Exception as e:                  # una prueba que se cae también es falla
            FALLAS.append(f"{f.__name__}: error {type(e).__name__}: {e}")
    if FALLAS:
        print("FALLAN:\n  " + "\n  ".join(FALLAS))
        sys.exit(1)
    print(f"{len(pruebas)} pruebas fijas OK")
