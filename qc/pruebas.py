"""Pruebas de control de calidad.

Cada prueba devuelve una lista de alertas:
  dict(codigo, prueba, var, nivel, momento, valor, ref, msg)
nivel 1 = sospechoso, 2 = erróneo.

Inspirado en los niveles de MADIS (rango, temporal, espacial) y en las pruebas
de consistencia espacial y aislamiento de TITAN (MET Norway).
"""
import math
import numpy as np
import pandas as pd

# ------------------------------------------------------------------ utilidades
def hr_magnus(T, Td):
    a, b = 17.62, 243.12
    return 100 * np.exp(a * Td / (b + Td) - a * T / (b + T))


def distancia_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = 0.5 - math.cos((lat2 - lat1) * p) / 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2
    return 12742 * math.asin(math.sqrt(a))


def alerta(cod, prueba, var, nivel, momento, valor, ref, msg):
    return dict(codigo=str(cod), prueba=prueba, var=var, nivel=int(nivel), momento=str(momento),
                valor=None if valor is None or pd.isna(valor) else round(float(valor), 2),
                ref=None if ref is None or pd.isna(ref) else round(float(ref), 2), msg=msg)


def horario(D):
    """Valor de cada hora: el dato del minuto 00 o el más cercano de los 15 minutos previos; lluvia sumada en la hora."""
    if D.empty:
        return D
    D = D.copy()
    D["hora"] = D["momento"].dt.ceil("h")
    D["antes"] = (D["hora"] - D["momento"]).dt.total_seconds() / 60
    ult = D[D["antes"] <= 15].sort_values("antes").groupby(["codigo", "hora"]).first().reset_index()
    rr = D.groupby(["codigo", "hora"])["rr1m"].agg(["sum", "count"]).reset_index().rename(columns={"sum": "rr1h", "count": "n"})
    H = rr.merge(ult, on=["codigo", "hora"], how="left").drop(columns=["momento", "antes"]).rename(columns={"hora": "momento"})
    return H


# ------------------------------------------------------------------ 1. rango
import limites as LIMITES_
LIM = LIMITES_.tabla(["T", "Td", "HR", "P_est", "P_mar", "ff10", "dd10", "rr1m", "Rad"])      # tabla única: qc/limites.py


def rango(D):
    out = []
    for v, (lo, hi) in LIM.items():
        malo = D[(D[v] < lo) | (D[v] > hi)]
        for cod, g in malo.groupby("codigo"):
            r = g.iloc[-1]
            out.append(alerta(cod, "rango", v, 2, r.momento, r[v], None, f"{len(g)} valores fuera de rango físico [{lo}, {hi}]"))
    # radiación sostenida sobre la constante solar (posible sensor descalibrado)
    alto = D[(D["Rad"] > 1360) & (D["Rad"] <= 1600)].groupby("codigo")
    for cod, g in alto:
        if len(g) >= 10:
            r = g.iloc[-1]
            out.append(alerta(cod, "rango", "Rad", 1, r.momento, r["Rad"], 1360, f"{len(g)} minutos sobre 1360 W/m² (posible sensor descalibrado)"))
    return out


# ------------------------------------------------------------------ 1a. rango por zona (dudoso)
# T (°C) por zona; Td: la misma zona, 10 °C más abajo en el mínimo y 5 °C en el máximo.
ZONAS_T = {"norte costero": (5, 38), "norte interior": (-5, 40), "centro": (-8, 42), "sur": (-12, 38), "austral": (-20, 32),
           "cordillera/altiplano": (-30, 30), "Antártica": (-45, 15)}


def zona(lat, alt):
    lat, alt = float(lat), float(alt or 0)
    if lat < -60:
        return "Antártica"
    if alt > 2000:
        return "cordillera/altiplano"
    if lat > -27:
        return "norte costero" if alt < 500 else "norte interior"
    if lat > -38:
        return "centro"
    if lat > -44:
        return "sur"
    return "austral"


def p_esperada(alt):
    """Presión de la atmósfera estándar a esa altura (hPa)."""
    return 1013.25 * (1 - 2.25577e-5 * float(alt)) ** 5.25588


def rango_zona(D, E):
    """Valores posibles físicamente pero muy raros para la zona de la estación (dudoso, nivel 1)."""
    out = []
    if D is None or D.empty or E is None:
        return out
    meta = E.set_index("codigo")[["lat", "alt"]].to_dict("index")
    for cod, g in D.groupby("codigo"):
        m = meta.get(cod)
        if not m or pd.isna(m["lat"]):
            continue
        z = zona(m["lat"], 0 if pd.isna(m["alt"]) else m["alt"])
        tl, th = ZONAS_T[z]
        lim = {"T": (tl, th), "Td": (tl - 10, th - 5), "rr1m": (0, 3), "ff10": (0, 100 if z in ("austral", "Antártica") else 80)}
        if not pd.isna(m["alt"]):
            pe = p_esperada(m["alt"])
            lim["P_est"] = (pe - 40, pe + 40)
        for v, (lo, hi) in lim.items():
            if v not in g:
                continue
            fis = LIM.get(v, (-1e9, 1e9))
            x = g[v]
            malo = g[((x < lo) | (x > hi)) & (x >= fis[0]) & (x <= fis[1])]      # lo físicamente imposible ya lo avisa rango()
            if len(malo):
                r = malo.iloc[-1]
                out.append(alerta(cod, "rango", v, 1, r.momento, r[v], None,
                                  f"{len(malo)} valores fuera de lo habitual para la zona {z} [{lo:.0f}, {hi:.0f}]"))
    return out


# ------------------------------------------------------------------ 1c. límite climatológico (por estación, mes y hora)
# Climatología de referencia 2011–2025 (qc/clima_ref.py → datos/clima_ref/2011-2025/<cod>.json): p01 y p99 de cada mes y hora UTC
# con ≥ 8 años limpios. Fuera de [p01 − k·σr, p99 + k·σr] el valor es raro para esa estación en esa época: informativo
# (no es error: puede ser un extremo real, p. ej. El Niño 2026 en Arica; lo confirma o descarta el resto de los controles).
CLIMA_DIR, CLIMA_K = "clima_ref/2011-2025", 1.0
CLIMA_VAR = {"T": "Ts", "Td": "Td", "HR": "HR", "P_est": "QFE", "P_mar": "QFF"}
_CLIMA = {}
MESES_ = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def clima_de(raiz, cod):
    if cod not in _CLIMA:
        import json, os
        f = os.path.join(raiz, CLIMA_DIR, f"{cod}.json")
        try:
            _CLIMA[cod] = json.load(open(f, encoding="utf-8")).get("horaria", {}) if os.path.exists(f) else None
        except Exception:
            _CLIMA[cod] = None
    return _CLIMA[cod]


def rango_clima(H, raiz, k=CLIMA_K):
    out = []
    if H is None or H.empty:
        return out
    for cod, g in H.groupby("codigo"):
        C = clima_de(raiz, str(cod))
        if not C:
            continue
        r = g.iloc[-1]; t = pd.Timestamp(r.momento)
        for v, cv in CLIMA_VAR.items():
            if v not in g or pd.isna(r.get(v)):
                continue
            c = C.get(cv, {}).get(str(t.month), {}).get(str(t.hour))
            if not c or c.get("p01") is None or c.get("p99") is None:
                continue
            m = k * (c.get("sdr") or 0)
            lo, hi, x = c["p01"] - m, c["p99"] + m, float(r[v])
            if x < lo or x > hi:
                lado = "bajo" if x < lo else "sobre"
                out.append(alerta(cod, "clima", v, 0, r.momento, x, c["med"],
                                  f"{ {'T': 'Temperatura', 'Td': 'Punto de rocío', 'HR': 'HR', 'P_est': 'QFE', 'P_mar': 'QFF'}[v]} {x:.1f} {lado} lo habitual para la estación en {MESES_[t.month - 1]} a las {t:%H} UTC "
                                  f"(1–99 %: {c['p01']:.1f} a {c['p99']:.1f}; mediana {c['med']:.1f}; {c['años']} años 2011–2025)"))
    return out


# ------------------------------------------------------------------ 1b. extremas de la estación (Tn12 / Tx12)
LIM_EXT = LIMITES_.lim("T")


def extremas(A):
    """Tn12/Tx12 que informa la estación: rango físico y coherencia con la temperatura por minuto de las últimas 24 h
    (la extrema sale de muestras de segundos y puede pasar en ~1 °C al valor por minuto, no más)."""
    out = []
    if A is None or A.empty or "T" not in A:
        return out
    fin = A["momento"].max()
    W = A[A["momento"] > fin - pd.Timedelta(hours=24)]
    T48 = A[A["momento"] > fin - pd.Timedelta(hours=48)].groupby("codigo")["T"]     # una extrema retenida puede venir del día anterior
    for cod, g in W.groupby("codigo"):
        g = g.sort_values("momento")
        try:
            T = T48.get_group(cod).dropna()
        except KeyError:
            continue
        # extrema del día armada con los minutos: un pico fuera de rango físico la deja inválida (ej. Jardín Botánico −48,6 °C)
        T24 = g["T"].dropna() if "T" in g else pd.Series(dtype=float)
        for minimo in (True, False):
            if T24.empty:
                break
            v = float(T24.min() if minimo else T24.max())
            if v < LIM_EXT[0] or v > LIM_EXT[1]:
                malos = T24[(T24 < LIM_EXT[0]) | (T24 > LIM_EXT[1])]
                i = T24.idxmin() if minimo else T24.idxmax()
                out.append(alerta(cod, "extremas", "Tn" if minimo else "Tx", 2, g.loc[i, "momento"], v, None,
                                  f"{'Mínima' if minimo else 'Máxima'} de las últimas 24 h: {v:.1f} °C, fuera de rango físico ({len(malos)} minutos con picos del sensor); "
                                  f"la extrema del día queda inválida hasta corregir esos minutos"))
                out[-1]["detalle"] = [f"{g.loc[k, 'momento']:%d/%m %H:%M} UTC · {T24[k]:.1f} °C" for k in malos.index[:20]]
        for var, minimo in (("Tn12", True), ("Tx12", False)):
            if var not in g:
                continue
            x = g[var].dropna()
            if x.empty:
                continue
            r = g.loc[x.index[-1]]
            malo = x[(x < LIM_EXT[0]) | (x > LIM_EXT[1])]
            if len(malo):
                out.append(alerta(cod, "extremas", var, 2, g.loc[malo.index[-1], "momento"], float(malo.iloc[-1]), None,
                                  f"{var} {float(malo.iloc[-1]):.1f} °C fuera de rango físico [{LIM_EXT[0]}, {LIM_EXT[1]}] ({len(malo)} registros en 24 h)"))
                continue
            if len(T) < 1800:                      # hace falta el período completo (≥ 30 h de datos)
                continue
            ref = float(T.min() if minimo else T.max())
            val = float(x.min() if minimo else x.max())
            if (minimo and val < ref - 1.5) or (not minimo and val > ref + 1.5):
                i = x.idxmin() if minimo else x.idxmax()
                out.append(alerta(cod, "extremas", var, 2, g.loc[i, "momento"], val, ref,
                                  f"{var} {val:.1f} °C: la temperatura por minuto de las últimas 48 h nunca {'bajó' if minimo else 'subió'} de {ref:.1f} °C "
                                  f"(diferencia {abs(val - ref):.1f} °C): extrema imposible"))
    return out


# ------------------------------------------------------------------ 2. saltos
# Pico (se aleja y vuelve) contra escalón (se aleja y se queda): umbrales en qc/limites.py
SALTO_VARS = ["T", "Td", "HR", "P_est", "ff10"]


def saltos(D):
    """Nivel 2 · cambios bruscos entre datos seguidos (≤ 10 min; el viento medio de 10 min se mira cada 10 min).
    pico → prueba «salto» (falla de sensor, se agrupa por episodio); escalón → prueba «escalon» (informativo salvo enorme)."""
    out = []
    for cod, g in D.groupby("codigo"):
        g = g.sort_values("momento").drop_duplicates("momento")
        for v in SALTO_VARS:
            if v not in g:
                continue
            s = g[["momento", v]].dropna()
            if v == "ff10":
                s = s[s["momento"].dt.minute % 10 == 0]
                lim_dt = 10
            else:
                lim_dt = 10
            if len(s) < 2:
                continue
            x = s[v].to_numpy(dtype=float); t = s["momento"].to_numpy()
            dt = pd.Series(t).diff().dt.total_seconds().div(60).to_numpy()
            s1, s2 = LIMITES_.salto(v); grande = LIMITES_.escalon_error(v)
            peor = None
            # meseta: escalón de ida, escalón de vuelta (sentido contrario) dentro de MESETA_H y vuelta al nivel de antes;
            # todo el tramo del medio queda desplazado al menos medio umbral
            cubiertos = set()
            for i in range(1, len(x)):
                if not dt[i] <= lim_dt or abs(x[i] - x[i - 1]) <= s1:
                    continue
                d1, base = x[i] - x[i - 1], x[i - 1]
                for j in range(i + 1, len(x)):
                    if (t[j] - t[i]) / np.timedelta64(1, "h") > LIMITES_.MESETA_H:
                        break
                    if j - i >= 2 and dt[j] <= lim_dt and abs(x[j] - x[j - 1]) > s1 and (x[j] - x[j - 1]) * d1 < 0 and abs(x[j] - base) < s1 / 2:
                        tramo = x[i:j]
                        if np.all(np.abs(tramo - base) >= s1 / 2):
                            desp = float(np.median(tramo) - base); dur = (t[j - 1] - t[i]) / np.timedelta64(1, "m") + 1
                            niv = 2 if abs(desp) > s2 or np.ptp(tramo) == 0 else 1
                            c = (4, niv, i, "salto", base,
                                 f"meseta: de {pd.Timestamp(t[i]):%H:%M} a {pd.Timestamp(t[j - 1]):%H:%M} ({dur:.0f} min) quedó desplazada {desp:+.1f} y volvió a {x[j]:.1f}; valor esperado ≈ {base:.1f}")
                            if peor is None or c[0] > peor[0] or (c[0] == peor[0] and abs(desp) > abs(x[peor[2]] - x[peor[2] - 1])):
                                peor = c
                            cubiertos.update({i, j})
                        break
            for i in range(1, len(x)):
                if not dt[i] <= lim_dt or i in cubiertos:
                    continue
                d1 = x[i] - x[i - 1]
                if abs(d1) <= s1:
                    continue
                sig = i + 1 < len(x) and dt[i + 1] <= lim_dt
                if sig and abs(x[i + 1] - x[i]) > s1 and (x[i + 1] - x[i]) * d1 < 0 and abs(x[i + 1] - x[i - 1]) <= s1 / 2:
                    ref = (x[i - 1] + x[i + 1]) / 2
                    c = (3, 2 if abs(d1) > s2 else 1, i, "salto", ref,
                         f"valor aislado: {x[i - 1]:.1f} → {x[i]:.1f} → {x[i + 1]:.1f} (se aleja {abs(d1):.1f} y vuelve); valor esperado ≈ {ref:.1f}")
                elif not sig:
                    c = (1, 1 if abs(d1) <= s2 else 2, i, "salto", x[i - 1], f"cambio de {abs(d1):.1f} en {dt[i]:.0f} min (falta el dato siguiente para saber si vuelve)")
                else:
                    niv = 2 if abs(d1) > grande else 0
                    c = (2 if niv else 0, niv, i, "escalon", x[i - 1],
                         f"escalón: {x[i - 1]:.1f} → {x[i]:.1f} en {dt[i]:.0f} min y se mantiene ({x[i + 1]:.1f})" + (" — cambio enorme, revisar sensor" if niv else " — puede ser real (frente, brisa, chubasco)"))
                if peor is None or (c[0], abs(d1)) > (peor[0], abs(x[peor[2]] - x[peor[2] - 1])):
                    peor = c
            if peor:
                _, niv, i, pr, ref, msg = peor
                out.append(alerta(cod, pr, v, niv, pd.Timestamp(t[i]), x[i], ref, msg))
    return out


# ------------------------------------------------------------------ 3. valor pegado
HORAS_PEGADO = LIMITES_.PEGADO_H     # tabla única: qc/limites.py (la HR se avisa desde 10 h)


def pegados(D, horas=None):
    """D debe traer al menos 10 h de minutario para revisar la HR (con menos, solo T, Td y P_est)."""
    out = []
    fin = D["momento"].max()
    for v, hv in (horas or HORAS_PEGADO).items():
        W = D[D["momento"] > fin - pd.Timedelta(hours=hv)]
        for cod, g in W.groupby("codigo"):
            if g["momento"].nunique() < 6 or (g["momento"].max() - g["momento"].min()) < pd.Timedelta(hours=hv - 0.5):
                continue
            s = g[v].dropna()
            if len(s) < 6:
                continue
            if v == "HR" and s.min() >= LIMITES_.HR_SATURADA:
                Tg, Tdg = g["T"].dropna(), g["Td"].dropna()
                lluvia = "rr1m" in g and g["rr1m"].fillna(0).sum() > 0
                saturado = len(Tg) and len(Tdg) and (Tg.mean() - Tdg.mean()) <= 1.0
                if s.min() >= 99 or lluvia or saturado:
                    continue      # saturación sostenida con niebla o lluvia es real
            if s.max() == s.min():
                out.append(alerta(cod, "pegado", v, 1 if v == "P_est" else 2, g["momento"].max(), s.iloc[-1], None,
                                  f"sin cambio durante {hv} h"))
    return out


# ------------------------------------------------------------------ 4. coherencia interna
def coherencia(H, E):
    out = []
    alt = E.set_index("codigo")["alt"].to_dict()
    for r in H.to_dict("records"):
        T, Td, HR, cod, mom = r["T"], r["Td"], r["HR"], r["codigo"], r["momento"]
        if pd.notna(T) and pd.notna(Td) and Td > T + 0.5:
            out.append(alerta(cod, "coherencia", "Td", 2, mom, Td, T, "punto de rocío mayor que la temperatura"))
        if pd.notna(T) and pd.notna(Td) and pd.notna(HR) and 1 <= HR <= 100:
            hc = float(hr_magnus(T, Td))
            if abs(hc - HR) > 15:
                out.append(alerta(cod, "coherencia", "HR", 1, mom, HR, hc, "humedad no cuadra con T y Td"))
        z = alt.get(cod)
        if z is not None and pd.notna(z) and z < 800 and pd.notna(r["P_est"]) and pd.notna(r["P_mar"]) and pd.notna(T) and r["P_mar"] > 900:
            pr = r["P_est"] * math.exp(z / (29.27 * (T + 273.15 + 0.0065 * z / 2)))
            d = abs(pr - r["P_mar"])
            if d > 5:
                out.append(alerta(cod, "coherencia", "P_mar", 2 if d > 10 else 1, mom, r["P_mar"], pr,
                                  "QFF no cuadra con QFE reducida al nivel del mar"))
    return out


# ------------------------------------------------------------------ 5. estaciones vecinas
VEC = {  # var: (piso de dispersión, diferencia mínima sospechosa, diferencia mínima errónea, corrige por altura)
    "T": (1.5, 4, 8, True), "Td": (2.0, 5, 10, True), "P_mar": (1.0, 3, 6, False),
    "HR": (6.0, 25, 40, False), "ff10": (3.0, 15, 25, False)}   # humedad y viento: solo diferencias grandes
CALMA_H, CALMA_VEC = 6, 5      # viento: calma (0 kt) ≥ 6 h seguidas mientras la mediana de las vecinas tiene ≥ 5 kt en esas horas


def vecinas_de(E, radio=120, dz=500, clusters=None, radio_grupo=200):
    """Vecinas de cada estación (criterio mixto, probado con Ts horaria 2024):
    1) por distancia (≤ radio) y diferencia de altura (≤ dz), excluyendo las de OTRO grupo (clusters: estudio de Dinámica Costera);
    2) si así quedan menos de 3, se completan con estaciones del MISMO grupo hasta radio_grupo km y 2·dz.
    Solo por grupo empeoraba la comparación (más ruido) en 12 de 19 estaciones; solo por distancia dejaba más aisladas."""
    V = {}
    rows = E.dropna(subset=["lat", "lon"]).to_dict("records")
    for a in rows:
        ga = (clusters or {}).get(a["codigo"])
        L, extra = [], []
        for b in rows:
            if a["codigo"] == b["codigo"]:
                continue
            d = distancia_km(a["lat"], a["lon"], b["lat"], b["lon"])
            gb = (clusters or {}).get(b["codigo"])
            dzab = abs((a["alt"] or 0) - (b["alt"] or 0))
            mismo = ga is None or gb is None or ga == gb
            if d <= radio and dzab <= dz and mismo:
                L.append((b["codigo"], d))
            elif ga is not None and gb == ga and d <= radio_grupo and dzab <= 2 * dz:
                extra.append((b["codigo"], d))
        L = sorted(L, key=lambda x: x[1])
        if len(L) < 3:
            L += sorted(extra, key=lambda x: x[1])[:3 - len(L)]
        V[a["codigo"]] = [c for c, _ in L[:12]]
    return V


def vecinas(H, E, V, X=None):
    """X: externas (externas_vec.Ext), vecinas de menor peso: la referencia es la mediana ponderada y la dispersión la MAD ponderada."""
    import externas_vec as EV
    out = []
    alt = E.set_index("codigo")["alt"].to_dict()
    nomE = E.set_index("codigo")["nombre"].to_dict() if "nombre" in E else {}
    if not len(H):
        return out
    # hora de comparación: la más reciente que ya reportó al menos la mitad de la red (la última hora suele estar a medio llegar
    # y con ella casi ninguna estación tenía 3 vecinas con dato a la misma hora: la prueba no corría)
    n = H.groupby("momento")["codigo"].nunique().sort_index()
    llenas = n[n >= 0.5 * n.max()]
    hora = llenas.index.max() if len(llenas) else n.index.max()
    ult = H[H["momento"] == hora].drop_duplicates("codigo", keep="last").set_index("codigo")
    for cod, r in ult.iterrows():
        vs = [c for c in V.get(cod, []) if c in ult.index]
        for v, (piso, s1, s2, corr) in VEC.items():
            if pd.isna(r[v]):
                continue
            ref, pes, eti = [], [], []
            for c in vs:
                x = ult.at[c, v]
                if pd.isna(x):
                    continue
                if corr:
                    x = x + 0.0065 * ((alt.get(c) or 0) - (alt.get(cod) or 0))
                ref.append(x); pes.append(1.0); eti.append(f"{nomE.get(c, c)} {round(float(x), 1)}")
            nd = len(ref)
            if X is not None:
                for i, x, w in X.valores(v, hora, cod):
                    if corr:
                        x = x + 0.0065 * ((X.alt.get(i) or 0) - (alt.get(cod) or 0))
                    ref.append(x); pes.append(w)
                    ci = X.cat.get(i, {})
                    eti.append(f"{(ci.get('inst', '') + ' ' + ci.get('nombre', str(i))).strip()} (ext.) {round(float(x), 1)}")
            if not EV.suficiente(pes):
                continue
            ref = np.array(ref)
            med = EV.mediana_pond(ref, pes)
            sig = max(1.4826 * EV.mad_pond(ref, pes, med), piso)
            d = abs(r[v] - med)
            z = d / sig
            if z > 4 and d > s1:
                ne = len(ref) - nd
                out.append(alerta(cod, "vecinas", v, 2 if (z > 7 and d > s2) else 1, hora, r[v], med,
                                  f"distinta a sus {nd} vecinas (z = {z:.1f})" + (f"; la referencia incluye {ne} estaciones externas de menor peso" if ne else "")))
                out[-1]["detalle"] = ["Vecinas usadas (valor" + (" llevado a la altura de la estación" if corr else "") + f"; mediana {round(float(med), 1)}):"] + eti
    # calma prolongada: la estación marca 0 kt muchas horas seguidas y sus vecinas sí tienen viento (anemómetro trabado o sin señal)
    if "ff10" in H:
        F = H.pivot_table(index="momento", columns="codigo", values="ff10", aggfunc="last").sort_index().loc[:hora].tail(CALMA_H)
        if len(F) >= CALMA_H:
            for cod in ult.index:
                if cod not in F or F[cod].isna().any() or (F[cod] > 0).any():
                    continue
                vs = [c for c in V.get(cod, []) if c in F]
                if len(vs) < 3:
                    continue
                med = F[vs].median(axis=1)
                if med.notna().all() and (med >= CALMA_VEC).all():
                    out.append(alerta(cod, "vecinas", "ff10", 1, hora, 0, float(med.mean()),
                                      f"calma (0 kt) durante {CALMA_H} h seguidas mientras sus vecinas marcan en promedio {med.mean():.0f} kt: revisar anemómetro"))
                    out[-1]["detalle"] = [f"{t:%d/%m %H:%M} · mediana vecinas {m:.0f} kt" for t, m in med.items()]
    return out


# ------------------------------------------------------------------ 6. modelo
MOD = {"T": (7, 12), "Td": (9, 15), "P_mar": (5, 10)}


PISOS = {"T": (2, 4), "Td": (3, 6), "HR": (10, 20), "P_mar": (1.5, 3), "ff10": (5, 10)}


ALT_PMAR = 1500         # sobre esta altura la presión reducida al nivel del mar no se compara con el modelo
ALT_AISLADA = 2000      # estación de altura aislada: el modelo la representa mal, se le da más tolerancia
FACTOR_ALTURA = 1.5


def _altura(E):
    return {} if E is None else {c: (None if pd.isna(z) else float(z)) for c, z in E.set_index("codigo")["alt"].items()}


def _tol_altura(cod, alt, aisladas):
    z = alt.get(cod)
    return FACTOR_ALTURA if z is not None and z >= ALT_AISLADA and cod in aisladas else 1.0


SESGO_MAX = {"T": 4.0, "Td": 5.0, "HR": 20.0, "P_mar": 4.0, "P_est": 4.0, "ff10": 8.0}   # un «sesgo habitual» más grande que esto no es del modelo: es un sensor malo que el calibrado aprendió como normal (ej. HR en 0 % semanas)


def _cal(u, v):
    """Descarta el calibrado cuando el sesgo aprendido es imposible para un modelo bien corregido."""
    return u if u and abs(u[0]) <= SESGO_MAX.get(v, 1e9) else None


def modelo(H, M, aisladas=(), cal=None, E=None):
    import calibrar as CAL
    out = []
    if M is None or M.empty:
        return out
    alt = _altura(E)
    X = H.merge(M, on=["codigo", "momento"], suffixes=("", "_m"))
    X = X.sort_values("momento").groupby("codigo").tail(1)
    for _, r in X.iterrows():
        for v, (s1, s2) in MOD.items():
            o, m = r[v], r[v + "_m"]
            if pd.isna(o) or pd.isna(m):
                continue
            if v == "P_mar" and (alt.get(r.codigo) or 0) > ALT_PMAR:
                continue
            u = _cal(CAL.umbral(cal, r.codigo, v, "om", r.momento.hour, PISOS.get(v, (s1 / 2, s2 / 2))), v)
            b, t1, t2, cal_txt = (u[0], u[1], u[2], f" (calibrado: sesgo habitual {u[0]:+.1f})") if u else (0, s1, s2, "")
            f_ = _tol_altura(r.codigo, alt, aisladas)
            t1, t2 = t1 * f_, t2 * f_
            d = abs(o - m - b)
            if d > t1:
                extra = " (estación aislada: el modelo es su principal referencia)" if r.codigo in aisladas else ""
                out.append(alerta(r.codigo, "modelo", v, 2 if d > t2 else 1, r.momento, o, m, f"diferencia con el modelo de {abs(o - m):.1f}{cal_txt}{extra}"))
    return out


# ------------------------------------------------------------------ 7. lluvia (modelo y vecinas; el satélite se agrega después)
SI_LLUVIA = 0.2      # mm en 3 h desde los que se considera «llovió» (control sí/no)


def lluvia(H, M, V, X=None):
    """Control sí/no de lluvia en 3 h contra vecinas (y modelo). X: externas, entran con menor peso.
    · la estación no marca y la mayoría de sus vecinas sí (≥ 2/3 del peso, mediana ≥ 1 mm)  → posible pluviómetro obstruido
    · la estación marca y todas sus vecinas con dato están en 0 (≥ 3 vecinas)                 → lluvia solo en la estación
    Sin vecinas suficientes queda el contraste con el modelo de antes."""
    import externas_vec as EV
    out = []
    if H.empty:
        return out
    n = H.groupby("momento")["codigo"].nunique().sort_index()       # última hora con al menos media red (la última suele venir a medias)
    llenas = n[n >= 0.5 * n.max()]
    fin = llenas.index.max() if len(llenas) else n.index.max()
    W = H[(H["momento"] > fin - pd.Timedelta(hours=3)) & (H["momento"] <= fin)]
    obs = W.groupby("codigo")["rr1h"].sum(min_count=1)
    horas3 = [fin - pd.Timedelta(hours=k) for k in (2, 1, 0)]
    mod = None
    if M is not None and not M.empty:
        Wm = M[(M["momento"] > fin - pd.Timedelta(hours=3)) & (M["momento"] <= fin)]
        mod = Wm.groupby("codigo")["rr1h"].sum()
    for cod, o in obs.items():
        if pd.isna(o):
            continue
        vv = [(float(obs.get(c)), 1.0, c) for c in V.get(cod, []) if pd.notna(obs.get(c))]
        if X is not None:
            vv += [(x, w, i) for i, x, w in X.lluvia(horas3, cod)]
        m = None if mod is None else mod.get(cod)
        peso = sum(w for _, w, _ in vv)
        det = [f"{c}: {x:.1f} mm" for x, _, c in vv]
        if len(vv) >= 3 and peso >= 2.5:
            si = sum(w for x, w, _ in vv if x >= SI_LLUVIA)
            vm = EV.mediana_pond([x for x, _, _ in vv], [w for _, w, _ in vv])
            if o < SI_LLUVIA and si >= 2 / 3 * peso and vm >= 1:
                out.append(alerta(cod, "lluvia", "rr3h", 2 if vm >= 5 else 1, fin, o, vm,
                                  f"no marcó lluvia en 3 h y {si / peso:.0%} de sus vecinas sí (mediana {vm:.1f} mm): posible pluviómetro obstruido"))
                out[-1]["detalle"] = det
            elif o >= 0.5 and si == 0:
                out.append(alerta(cod, "lluvia", "rr3h", 2 if o >= 3 else 1, fin, o, 0,
                                  f"marcó {o:.1f} mm en 3 h y ninguna de sus {len(vv)} vecinas con dato registró lluvia"))
                out[-1]["detalle"] = det
            continue
        vm = EV.mediana_pond([x for x, _, _ in vv], [w for _, w, _ in vv]) if len(vv) >= 2 and peso >= 2 else None
        if o >= 3 and (m is not None and m < 0.2) and (vm is None or vm < 0.2):
            out.append(alerta(cod, "lluvia", "rr3h", 1, fin, o, m, "lluvia sin respaldo del modelo ni de las vecinas"))
        if o == 0 and m is not None and ((vm is not None and vm >= 3 and m >= 3) or (vm is None and m >= 8)):
            out.append(alerta(cod, "lluvia", "rr3h", 1, fin, o, vm if vm is not None else m, "posible pluviómetro obstruido: no marca y alrededor llueve"))
    return out


# ------------------------------------------------------------------ 7b. agua sin señal atmosférica de lluvia (agua artificial)
# Estilo Estévez et al. 2015 (IJC 35:1556, doi 10.1002/joc.4076): riego o manguera sobre el pluviómetro se reconoce porque el agua cae
# con sol (transmisividad alta) y aire seco, sin que la humedad suba ni la temperatura baje. Calibrado con 506 eventos del minutario
# (8-nov a 17-dic-2026): la lluvia real tiene kt mediana 0,14, HR mediana 93 % y la HR sube (+8). Marcó 2 de 506.
AGUA_MIN = 0.5        # mm del evento
AGUA_CORTE = 60       # min sin agua que separan eventos
AGUA_CERRADO = 30     # min sin agua al final del archivo para evaluar el evento (no se avisa a medio evento)


def _elev_sol(t, lat, lon):
    d = t.dt.dayofyear.values; h = (t.dt.hour + t.dt.minute / 60).values
    dec = np.radians(23.44) * np.sin(np.radians(360 / 365 * (d - 81)))
    ha = np.radians(15 * (h + lon / 15 - 12)); la = np.radians(lat)
    return np.degrees(np.arcsin(np.sin(la) * np.sin(dec) + np.cos(la) * np.cos(dec) * np.cos(ha)))


def _cielo_despejado(el, alt):     # Haurwitz con corrección simple por altura (W/m²)
    s = np.sin(np.radians(np.clip(el, 0, 90)))
    return 1098 * s * np.exp(-0.057 / np.maximum(s, 1e-3)) * (1 + alt / 8000 * 0.3)


def agua_artificial(D, E, V=None):
    out = []
    if D.empty or "rr1m" not in D:
        return out
    fin = D["momento"].max()
    ini0 = D["momento"].min()
    geo = {} if E is None else {r["codigo"]: r for r in E[["codigo", "lat", "lon", "alt"]].to_dict("records")}
    lluvia = D[D["rr1m"] > 0]
    for cod, g in lluvia.groupby("codigo"):
        G = D[D["codigo"] == cod].drop_duplicates("momento").set_index("momento").sort_index()
        m = g["momento"].sort_values().drop_duplicates()
        grupo = (m.diff() > pd.Timedelta(minutes=AGUA_CORTE)).cumsum()
        for _, mm in m.groupby(grupo.values):
            a, b = mm.min(), mm.max()
            if b > fin - pd.Timedelta(minutes=AGUA_CERRADO) or a < ini0 + pd.Timedelta(minutes=60):
                continue
            w = G.loc[a:b]
            tot = float(w["rr1m"].sum())
            if tot < AGUA_MIN:
                continue
            prev = G.loc[a - pd.Timedelta(minutes=60):a - pd.Timedelta(minutes=1)]
            hr = w["HR"].where(w["HR"] > 5) if "HR" in w else pd.Series(dtype=float)
            hp = prev["HR"].where(prev["HR"] > 5) if "HR" in prev else pd.Series(dtype=float)
            wr = w[w["rr1m"] > 0]
            hrr = hr.loc[wr.index].dropna()
            if len(hrr) < 2 or hp.notna().sum() < 10:
                continue
            HRm = float(hrr.median())
            dHR = float(hr.max() - hp.mean())
            dT = float(w["T"].min() - prev["T"].mean()) if "T" in w and prev["T"].notna().sum() >= 10 and w["T"].notna().any() else None
            kt = None
            p = geo.get(cod)
            if p is not None and pd.notna(p.get("lat")) and "Rad" in w:
                el = _elev_sol(wr.index.to_series(), p["lat"], p["lon"])
                dia = (el > 15) & wr["Rad"].notna().values
                if dia.sum() >= 3:
                    kt = float(np.median(wr["Rad"].values[dia] / _cielo_despejado(el[dia], p.get("alt") or 0)))
            if kt is not None and kt < 0.4:
                continue                                   # nublado: lluvia débil con aire seco es posible
            seco = HRm < 65 and dHR < 3 and (dT is None or dT > -0.5)
            sol = kt is not None and kt >= 0.6 and HRm < 80 and dHR < 3
            if not (seco or sol):
                continue
            vec = []
            for c in (V or {}).get(cod, []):
                x = D[(D["codigo"] == c) & (D["momento"] >= a - pd.Timedelta(minutes=60)) & (D["momento"] <= b + pd.Timedelta(minutes=60))]["rr1m"]
                if x.notna().sum() >= 30:
                    vec.append((c, round(float(x.sum()), 1)))
            moja = [c for c, x in vec if x >= 0.2]
            dur = int((b - a).total_seconds() / 60) + 1
            cielo = (f"con sol (transmisividad {kt:.2f}; la lluvia real cae con cielo cubierto, mediana 0.14)" if kt is not None and kt >= 0.6
                     else f"transmisividad {kt:.2f}" if kt is not None else "de noche o sin radiación")
            t_txt = f", temperatura {dT + 0:+.1f} °C".replace("-0.0", "0.0").replace("+0.0", "0.0") if dT is not None else ""
            v_txt = (f"; vecinas: {len(vec) - len(moja)} de {len(vec)} secas" if vec else "; sin vecinas con dato")
            out.append(alerta(cod, "lluvia", "agua", 0 if moja else 1, a, tot, None,
                              f"agua sin señal atmosférica de lluvia: {tot:.1f} mm en {dur} min ({a:%H:%M}–{b:%H:%M} UTC) {cielo}, humedad {HRm:.0f} % "
                              f"y sin subir ({dHR:+.0f}){t_txt}{v_txt}. Posible riego, manguera, limpieza o prueba del pluviómetro"))
            out[-1]["detalle"] = [f"{c}: {x:.1f} mm" for c, x in vec]
    return out


# ------------------------------------------------------------------ 8. completitud de la última hora
def completitud(D, E):
    out, pct = [], {}
    if D.empty:
        return out, pct
    # se evalúa la última hora cerrada que ya pasó por dos descargas (la hora anterior a la actual)
    fin = D["momento"].max().floor("h") - pd.Timedelta(hours=1)
    ini = fin - pd.Timedelta(hours=1)
    if D["momento"].min() > ini + pd.Timedelta(minutes=5):
        return out, pct          # el archivo todavía no cubre esa hora completa
    red = D[(D["momento"] > ini) & (D["momento"] <= fin)]["momento"].dt.floor("min")
    if red.nunique() < 57 or red.max() < fin - pd.Timedelta(minutes=2):
        return out, pct          # hueco en nuestras descargas (no es falla de las estaciones)
    for cod in E["codigo"]:
        g = D[D["codigo"] == cod]
        if g.empty:
            pct[cod] = 0.0
            continue
        paso = g["momento"].sort_values().diff().dt.total_seconds().median() / 60 if len(g) > 2 else 1
        paso = max(1, round(paso or 1))
        n = g[(g["momento"] > ini) & (g["momento"] <= fin)]["momento"].nunique()
        p = min(100.0, 100 * n / (60 / paso))
        pct[cod] = round(p, 1)
        if p < 80:
            out.append(alerta(cod, "completitud", "registros", 1, fin, p, 100, f"llegó el {p:.0f} % de los datos de la última hora"))
    return out, pct


# ------------------------------------------------------------------ 6b. modelo WRF-DMC (varias corridas)
def modelo_dmc(H, W, aisladas=(), cal=None, E=None):
    """Compara con la mediana de las últimas corridas del WRF-DMC; el umbral crece con la dispersión entre corridas."""
    out = []
    if W is None or W.empty or H.empty:
        return out
    alt = _altura(E)
    X = H.merge(W, on=["codigo", "momento"]).sort_values("momento").groupby("codigo").tail(1)
    for r in X.to_dict("records"):
        extra = " (estación aislada)" if r["codigo"] in aisladas else ""
        sd = r.get("T_sd_w") if pd.notna(r.get("T_sd_w")) else 0
        for v, (b1, b2, k) in {"T": (6, 10, 3), "HR": (35, 55, 0), "ff10": (15, 25, 0)}.items():
            o, m = r.get(v), r.get(v + "_w")
            if o is None or m is None or pd.isna(o) or pd.isna(m):
                continue
            s1, s2 = (max(b1, k * sd), max(b2, (k + 2) * sd)) if k else (b1, b2)
            import calibrar as CAL
            u = _cal(CAL.umbral(cal, r["codigo"], v, "wrf", r["momento"].hour, PISOS[v]), v)
            b, cal_txt = (u[0], f", calibrado: sesgo habitual {u[0]:+.1f}") if u else (0, "")
            if u:
                s1, s2 = max(u[1], k * sd), max(u[2], (k + 2) * sd)
            f_ = _tol_altura(r["codigo"], alt, aisladas)
            s1, s2 = s1 * f_, s2 * f_
            d = abs(o - m - b)
            if d > s1:
                out.append(alerta(r["codigo"], "wrf", v, 2 if d > s2 else 1, r["momento"], o, m,
                                  f"diferencia con el WRF-DMC de {abs(o - m):.1f} (mediana de {int(r['n_w'])} corridas{cal_txt}){extra}"))
    return out


# ------------------------------------------------------------------ consenso entre modelos
TOL_CONS = {"T": 6, "Td": 9, "HR": 35, "P_mar": 5, "ff10": 15}


def consenso(al, H, M, W):
    """Quita el aviso de un modelo cuando el OTRO modelo coincide con la estación en esa variable (dentro de la tolerancia):
    si los modelos discrepan entre sí y la estación concuerda con uno, lo más probable es que falle el otro modelo
    (ej. Juan Fernández: WRF 38 % de humedad, Open-Meteo 81 %, estación 74 %)."""
    ref = {}
    if M is not None and len(M) and len(H):
        X = H.merge(M, on=["codigo", "momento"], suffixes=("", "_m")).sort_values("momento").groupby("codigo").tail(1)
        for r in X.to_dict("records"):
            for v in TOL_CONS:
                if pd.notna(r.get(v)) and pd.notna(r.get(v + "_m")):
                    ref[("modelo", r["codigo"], v)] = abs(r[v] - r[v + "_m"])
    if W is not None and len(W) and len(H):
        X = H.merge(W, on=["codigo", "momento"]).sort_values("momento").groupby("codigo").tail(1)
        for r in X.to_dict("records"):
            for v in ("T", "HR", "ff10"):
                if pd.notna(r.get(v)) and pd.notna(r.get(v + "_w")):
                    ref[("wrf", r["codigo"], v)] = abs(r[v] - r[v + "_w"])
    out = []
    for a in al:
        if a["prueba"] in ("modelo", "wrf"):
            otro = "wrf" if a["prueba"] == "modelo" else "modelo"
            d = ref.get((otro, a["codigo"], a["var"]))
            if d is not None and d <= TOL_CONS.get(a["var"], 0):
                continue
        out.append(a)
    return out
