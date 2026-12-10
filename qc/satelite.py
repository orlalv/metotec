"""
Cruces con el satélite GOES-19.

El resumen por estación lo produce el visor satelital (repositorio conveccion-chile) en cada
imagen nueva (~10 min) y lo publica como data/sat_estaciones.json (últimas 12 h).
Campos por estación: ver CAMPOS en conveccion-chile/sat_estaciones.py.

Pruebas:
  estaciones automáticas (hora cerrada)
    SAT-RR0   el satélite ve lluvia sobre la estación y el pluviómetro marca 0
    SAT-RRD   el pluviómetro marca lluvia con cielo despejado
    SAT-RAD   radiación muy baja con cielo despejado (sensor sucio, sombra o desnivelado)
  observaciones (cada hora)
    SAT1 N 0 con nubes sobre la estación          SAT2 N 8 con cielo despejado
    SAT3 precipitación con cielo despejado        SAT4 tormenta sin rayos ni topes fríos
    SAT5 rayos cercanos sin tormenta informada    SAT6 cumulonimbo sin topes fríos
    SAT7 convección profunda y nubes bajas estratiformes o sin nubes bajas
    SAT8 niebla con cielo despejado
Todas son de nivel 1 (sospechoso) salvo SAT3 con todo despejado a 30 km (nivel 2).
"""

import math
import numpy as np
import pandas as pd
import requests

URLS = ["https://satelite.metotec.cl/data/sat_estaciones.json",
        "https://orlalv.github.io/conveccion-chile/data/sat_estaciones.json"]
TORMENTA = {17, 29} | set(range(91, 100))


def obtener(urls=URLS):
    err = []
    for u in urls:
        try:
            r = requests.get(u, timeout=40, headers={"User-Agent": "metotec-qc/0.1"})
            r.raise_for_status()
            return r.json()
        except Exception as e:
            err.append(f"{u}: {e}")
    raise RuntimeError(" | ".join(err))


def series(js):
    """{codigo: [(momento, {campo: valor}), ...]} en orden temporal."""
    if not js:
        return {}
    C = js["campos"]
    out = {}
    for f in js.get("frames", []):
        t = pd.Timestamp(f["t"]).tz_localize(None)
        for cod, fila in f["d"].items():
            d = dict(zip(C, fila))
            d["_glm"] = f.get("glm", False)
            out.setdefault(cod, []).append((t, d))
    return out


def ventana(S, desde, hasta):
    return [d for t, d in S if desde < t <= hasta]


def _vals(F, k):
    return [f[k] for f in F if f.get(k) is not None]


def _todos(F, k, cond, minimo=2):
    x = _vals(F, k)
    return len(x) >= minimo and all(cond(v) for v in x)


# ------------------------------------------------------------------ estaciones automáticas
def ghi_despejado(lat, lon, t):
    """Radiación global con cielo despejado (Haurwitz), W/m²; t en UTC."""
    doy = t.dayofyear
    g = 2 * math.pi / 365 * (doy - 1 + (t.hour - 12) / 24)
    decl = 0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    hs = t.hour + t.minute / 60 + (eqt + 4 * lon) / 60
    ha = math.radians(15 * (hs - 12))
    la = math.radians(lat)
    cz = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    return (0.0, cz) if cz <= 0 else (1098 * cz * math.exp(-0.057 / cz), cz)


def ema(H, A, E, js):
    from pruebas import alerta
    out = []
    S = series(js)
    if H.empty or not S:
        return out
    fin = H["momento"].max()
    ini = fin - pd.Timedelta(hours=1)
    U = H[H["momento"] == fin].set_index("codigo")
    pos = E.set_index("codigo")[["lat", "lon"]].to_dict("index")
    for cod, F in ((c, ventana(S.get(c, []), ini, fin)) for c in U.index):
        if len(F) < 4:
            continue
        rr, n = U.at[cod, "rr1h"], U.at[cod, "n"]
        if pd.notna(rr) and n >= 50:
            lluvia_sat = sum(1 for f in F if (f.get("rr10") or 0) >= 2 and (f.get("nub10") or 0) >= 90)
            rayos = sum(f.get("ray10") or 0 for f in F)
            if rr == 0 and (lluvia_sat >= 3 or (lluvia_sat >= 2 and rayos >= 5)):
                mx = max(_vals(F, "rr10"))
                out.append(alerta(cod, "satelite", "rr1h", 1, fin, rr, mx,
                                  f"el satélite estima lluvia sobre la estación en {lluvia_sat} de {len(F)} imágenes (hasta {mx:g} mm/h) y el pluviómetro marca 0"))
            if rr >= 1 and _todos(F, "nub30", lambda v: v <= 5, 4):
                out.append(alerta(cod, "satelite", "rr1h", 1, fin, rr, 0,
                                  f"{rr:g} mm en la hora con cielo despejado en 30 km según el satélite (¿riego, mantención, falla?)"))
        # radiación con cielo despejado
        if A is not None and "Rad" in A and cod in pos and _todos(F, "nub30", lambda v: v <= 5, 4):
            g = A[(A["codigo"] == cod) & (A["momento"] > ini) & (A["momento"] <= fin)]["Rad"].dropna()
            if len(g) >= 40:
                cs, cz = ghi_despejado(pos[cod]["lat"], pos[cod]["lon"], ini + pd.Timedelta(minutes=30))
                if cz >= 0.35 and g.mean() < 0.55 * cs:
                    out.append(alerta(cod, "satelite", "Rad", 1, fin, g.mean(), cs,
                                      f"radiación media {g.mean():.0f} W/m² con cielo despejado; lo esperable es ~{cs:.0f} W/m² (¿sensor sucio o sombreado?)"))
    return out


# ------------------------------------------------------------------ observaciones
def sensorial(t, o, S):
    """t: hora de la observación (UTC). S: serie satelital de la estación. Devuelve [(tipo, regla, nivel, msg)]."""
    from sensorial import v, PRECIP
    out = []
    if not S:
        return out
    add = lambda cod, niv, msg: out.append(("satelite", cod, niv, msg))
    F = ventana(S, t - pd.Timedelta(minutes=30), t + pd.Timedelta(minutes=5))      # la observación se hace ~10 min antes de la hora
    Fh = ventana(S, t - pd.Timedelta(minutes=60), t + pd.Timedelta(minutes=5))     # hora previa (tormenta, rayos)
    if len(F) < 2:
        return out
    ww, N = v(o, "WWSINOP", "ww"), v(o, "N")
    CL = v(o, "Nubes", "Cl")
    if N == 0 and _todos(F, "nub10", lambda x: x >= 90):
        add("SAT1", 1, "cielo despejado (N 0) y el satélite ve nubes sobre la estación (≥ 90 % a 10 km)")
    if N == 8 and _todos(F, "nub30", lambda x: x <= 5):
        add("SAT2", 1, "cielo cubierto (N 8) y el satélite ve despejado en 30 km a la redonda")
    if ww in PRECIP and _todos(F, "nub10", lambda x: x <= 5):
        todo = _todos(F, "nub30", lambda x: x <= 5)
        add("SAT3", 2 if todo else 1, f"precipitación (ww {ww}) y el satélite no ve nubes sobre la estación" + (" ni en 30 km" if todo else ""))
    glm_ok = len(Fh) >= 4 and all(f.get("_glm") for f in Fh)
    rayos30 = sum(f.get("ray30") or 0 for f in Fh)
    rayos10 = sum(f.get("ray10") or 0 for f in Fh)
    tmin = min(_vals(Fh, "t13n10") or [None]) if _vals(Fh, "t13n10") else None
    if ww in TORMENTA and glm_ok and rayos30 == 0 and tmin is not None and tmin > -30:
        add("SAT4", 1, f"tormenta (ww {ww}) sin rayos GLM a 30 km en la hora y topes no muy fríos (mínimo {tmin:g} °C)")
    if glm_ok and rayos10 >= 3 and ww is not None and ww not in TORMENTA | {13}:
        add("SAT5", 1, f"el GLM detectó {rayos10} rayos a ≤ 10 km en la última hora y no se informa tormenta (ww {ww:02d})")
    if CL in (3, 9) and tmin is not None and tmin > -15 and rayos30 == 0:
        add("SAT6", 1, f"cumulonimbo (CL {CL}) y los topes a 10 km no bajan de {tmin:g} °C")
    frio = _vals(F, "frio30")
    sd = _vals(F, "t13sd30")
    if CL in (0, 5, 6, 7) and frio and sd and max(frio) >= 20 and max(sd) >= 8 and rayos30 > 0:
        add("SAT7", 1, f"el satélite muestra convección profunda (topes < −40 °C en {max(frio):g} % del área y rayos) y CL es {CL}")
    if ww is not None and 42 <= ww <= 49 and _todos(F, "nub30", lambda x: x <= 5):
        add("SAT8", 1, f"niebla (ww {ww}) y el satélite ve despejado en 30 km")
    return out


# ------------------------------------------------------------------ SAT-TR · caída brusca de temperatura contrastada con el satélite
# Busca en el minutario una caída de ≥ CAIDA_MIN °C en ≤ 30 min (en las últimas VENTANA_H horas) y la contrasta con GOES-19:
#   tope de nube que se enfría o muy frío, rayos GLM o lluvia estimada en la hora previa  → fenómeno real (tormenta), nivel 0
#   sin señales en la estación y cielo despejado a 30 km                                → sospecha de sensor, nivel 1
#   el resto (nubes sin convección, señales parciales)                                   → no se informa (lo ven las otras pruebas)
# Señales en la estación que acompañan una corriente descendente: HR sube, racha sube, cae agua, la presión sube.
# Además mira si la temperatura se recupera después (evento pasajero) y si las vecinas también caen (frente).
# Devuelve (alertas, eventos); los eventos «real» sirven para bajar a informativo los saltos/escalones de esa estación y hora.
CAIDA_MIN = 4.0
SOSTENIDA_MIN = 15      # la caída debe mantenerse (una punta que vuelve es falla de sensor, no tormenta)
ENFRIA_MIN = 10.0       # crecimiento de la nube: el tope se enfría al menos esto en la hora previa
VENTANA_MIN = 30
VENTANA_H = 3
TOPE_FRIO = -35.0
ENFRIA_TOPE = 20.0


def _caida(g):
    """Mayor caída de T en ≤ VENTANA_MIN minutos: (momento inicio, momento fin, T inicio, T fin) o None."""
    s = g[["momento", "T"]].dropna().set_index("momento")["T"]
    if len(s) < 20:
        return None
    mx = s.rolling(f"{VENTANA_MIN}min").max()
    d = mx - s
    i = d.idxmax()
    if not d.loc[i] >= CAIDA_MIN:
        return None
    w = s[(s.index >= i - pd.Timedelta(minutes=VENTANA_MIN)) & (s.index <= i)]
    t0 = w.idxmax()
    return t0, i, float(s.loc[t0]), float(s.loc[i])


def _cambio(g, var, t0, t1, despues=10):
    s = g[["momento", var]].dropna() if var in g else pd.DataFrame()
    if s.empty:
        return None
    a = s[(s["momento"] >= t0 - pd.Timedelta(minutes=10)) & (s["momento"] <= t0)][var]
    b = s[(s["momento"] >= t0) & (s["momento"] <= t1 + pd.Timedelta(minutes=despues))][var]
    if a.empty or b.empty:
        return None
    return float(b.max() - a.mean()) if var != "P_est" else float(b.max() - a.mean())


def tormentas(A, E, js, V=None):
    from pruebas import alerta
    out, ev = [], []
    S = series(js)
    if A is None or A.empty or not S or "T" not in A:
        return out, ev
    fin = A["momento"].max()
    A = A[A["momento"] > fin - pd.Timedelta(hours=VENTANA_H)]
    caidas = {}
    for cod, g in A.groupby("codigo"):
        g = g.sort_values("momento").drop_duplicates("momento")
        c = _caida(g)
        if c:
            caidas[str(cod)] = (g, c)
    for cod, (g, (t0, t1, x0, x1)) in caidas.items():
        dT = x0 - x1
        dur = (t1 - t0).total_seconds() / 60
        # ¿se mantiene? los SOSTENIDA_MIN minutos siguientes deben seguir al menos a la mitad de la caída
        sig = g[(g["momento"] > t1) & (g["momento"] <= t1 + pd.Timedelta(minutes=SOSTENIDA_MIN))]["T"].dropna()
        if len(sig) < 5:
            continue          # aún no hay datos suficientes después de la caída: se evalúa en la pasada siguiente
        if float(sig.max()) > x1 + dT / 2:
            continue          # vuelve enseguida: punta aislada (la ve la prueba de saltos como falla)
        # señales en la estación
        sen = []
        dhr = _cambio(g, "HR", t0, t1)
        if dhr is not None and dhr >= 15: sen.append(f"HR +{dhr:.0f} %")
        dfx = _cambio(g, "fx10", t0, t1)
        if dfx is not None and dfx >= 8: sen.append(f"racha +{dfx:.0f} kt")
        dp = _cambio(g, "P_est", t0, t1, despues=20)
        if dp is not None and dp >= 1: sen.append(f"presión +{dp:.1f} hPa")
        if "rr1m" in g:
            rr = g[(g["momento"] >= t0 - pd.Timedelta(minutes=10)) & (g["momento"] <= t1 + pd.Timedelta(minutes=20))]["rr1m"].sum()
            if rr > 0: sen.append(f"{rr:.1f} mm de agua")
        # satélite: hora previa a la caída y hasta 10 min después
        F = ventana(S.get(cod, []), t0 - pd.Timedelta(minutes=60), t1 + pd.Timedelta(minutes=10))
        if len(F) < 3:
            continue
        topes = _vals(F, "t13n10")
        tmin = min(topes) if topes else None
        enfria = (max(topes) - min(topes)) if len(topes) >= 2 else 0
        rayos = sum(f.get("ray30") or 0 for f in F)
        lluvia = max(_vals(F, "rr10") or [0])
        conv = []
        crece = []
        if enfria >= ENFRIA_MIN: crece.append(f"el tope se enfrió {enfria:.0f} °C en la hora")
        if rayos > 0: crece.append(f"{rayos} rayos a 30 km")
        if lluvia >= 1: crece.append(f"lluvia estimada {lluvia:g} mm/h")
        conv = ([f"tope {tmin:g} °C"] if tmin is not None and tmin <= TOPE_FRIO else []) + crece
        tira = [[str(t_), f.get("t13n10"), f.get("ray30") or 0] for t_, f in S.get(cod, []) if t0 - pd.Timedelta(minutes=60) <= t_ <= t1 + pd.Timedelta(minutes=40)]
        despejado = _todos(F, "nub30", lambda v: v <= 5, 3)
        # recuperación (si ya hay datos después)
        post = g[(g["momento"] > t1) & (g["momento"] <= t1 + pd.Timedelta(hours=3))]["T"].dropna()
        rec = (float(post.max()) - x1) if len(post) >= 30 else None
        txt_rec = f"; después se recupera {rec:.1f} °C" if rec is not None and rec >= dT / 2 else ""
        # ¿las vecinas también caen? (frente o masa de aire)
        vec = []
        if V is not None:
            for vc in V.get(cod, [])[:6]:
                if vc in caidas:
                    vec.append(vc)
        base = f"la temperatura cae {dT:.1f} °C en {dur:.0f} min ({x0:.1f} → {x1:.1f} °C, {t0:%H:%M}–{t1:%H:%M} UTC)"
        if crece and len(sen) >= 2:
            msg = f"SAT-TR · tormenta: {base} con una nube creciendo encima ({', '.join(conv)}) y {', '.join(sen)} en la estación" + txt_rec + ": fenómeno real, no falla de sensor"
            out.append(dict(alerta(cod, "tormenta", "T", 0, t1, x1, x0, msg), tira=tira, ini=str(t0)))
            ev.append(dict(codigo=cod, tipo="real", ini=str(t0), fin=str(t1), caida=round(dT, 1), tope=tmin, enfria=round(enfria, 1), rayos=rayos, senales=sen))
        elif conv and sen:
            msg = f"SAT-TR · dudoso: {base}; hay nube fría encima ({', '.join(conv)}) y {', '.join(sen)}, pero " + ("la nube no está creciendo" if not crece else "solo una señal en la estación") + txt_rec + ": puede ser tormenta o sensor, revisar el gráfico y las imágenes"
            out.append(dict(alerta(cod, "tormenta", "T", 0, t1, x1, x0, msg), tira=tira, ini=str(t0)))
            ev.append(dict(codigo=cod, tipo="dudoso", ini=str(t0), fin=str(t1), caida=round(dT, 1), tope=tmin, enfria=round(enfria, 1), rayos=rayos, senales=sen))
        elif vec and not despejado:
            ev.append(dict(codigo=cod, tipo="frente", ini=str(t0), fin=str(t1), caida=round(dT, 1), vecinas=vec))
        elif despejado and not sen and not vec:
            msg = f"SAT-TR · sin tormenta: {base} con cielo despejado a 30 km, sin rayos y sin cambio de humedad, viento, presión ni lluvia, y sus vecinas no caen: revisar el sensor"
            out.append(dict(alerta(cod, "tormenta", "T", 1, t1, x1, x0, msg), tira=tira, ini=str(t0)))
            ev.append(dict(codigo=cod, tipo="sensor", ini=str(t0), fin=str(t1), caida=round(dT, 1)))
    return out, ev


def catalogar(base, eventos):
    """Guarda los eventos SAT-TR en el catálogo diario de la rama datos (tormentas/AAAA/MM/DD.json), sin repetir."""
    import json, os
    n = 0
    for e in eventos:
        d = pd.Timestamp(e["fin"])
        f = os.path.join(base, "tormentas", f"{d:%Y}", f"{d:%m}", f"{d:%d}.json")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        L = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else []
        if any(x["codigo"] == e["codigo"] and x["fin"] == e["fin"] for x in L):
            continue
        L.append(e); n += 1
        json.dump(L, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return n


def explicar_saltos(alertas, eventos):
    """Baja a informativo (nivel 0) los saltos/escalones de T, Td y HR de una estación durante una tormenta confirmada por SAT-TR."""
    reales = {}
    for e in eventos:
        if e["tipo"] in ("real", "frente"):
            reales.setdefault(e["codigo"], []).append((pd.Timestamp(e["ini"]) - pd.Timedelta(minutes=15), pd.Timestamp(e["fin"]) + pd.Timedelta(minutes=60), e["tipo"]))
    n = 0
    for a in alertas:
        if a.get("prueba") in ("salto", "escalon") and a.get("var") in ("T", "Td", "HR") and a["codigo"] in reales and a["nivel"] > 0:
            t = pd.Timestamp(a["momento"]).tz_localize(None) if pd.Timestamp(a["momento"]).tzinfo else pd.Timestamp(a["momento"])
            for i0, i1, tipo in reales[a["codigo"]]:
                if i0 <= t <= i1:
                    a["nivel"] = 0
                    a["msg"] += " — explicado por " + ("tormenta sobre la estación (SAT-TR)" if tipo == "real" else "caída en varias vecinas a la vez (frente)")
                    n += 1
                    break
    return n
