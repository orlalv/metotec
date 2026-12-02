"""«Probar la prueba» del OBSERVADOR: errores de digitación inyectados en observaciones reales (archivo sensorial de METOTEC)
y revisados con sensorial.revisar tal como corre en vivo (reglas SACLIM, codificación, evolución, frente al sensor, extremas).

Aims: cuánto detecta el control del observador cada tipo de error humano y desde qué tamaño.
Data: observaciones reales (datos/sensorial) y minutario de la misma estación (datos/ema). Un error por ensayo en la última hora.
Estimand: ¿aparece al menos un hallazgo NUEVO en esa hora (que no estaba sin el error)? y ¿cuál regla?
Performance: tasa de detección por tipo y tamaño (IC de Wilson); hallazgos en observaciones sin tocar (cota superior de falsas alarmas).
Uso: python qc/prueba_simulada_obs.py --datos datos --dias 2026-11-12:2026-11-28 --n 400"""
import argparse, copy, gzip, json, math, random, sys
from collections import Counter
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import sensorial as SEN


def wilson(k, n, z=1.96):
    if not n:
        return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round(100 * (c - r) / d, 1), round(100 * (c + r) / d, 1))


def cargar(raiz, d0, d1):
    O = {}
    for d in pd.date_range(pd.Timestamp(d0) - pd.Timedelta(days=2), d1):
        f = Path(raiz) / f"sensorial/{d:%Y/%m/%d}.json.gz"
        if f.exists():
            for cod, hs in json.loads(gzip.decompress(f.read_bytes())).items():
                for hh, o in hs.items():
                    O.setdefault(cod, {})[pd.Timestamp(f"{d:%Y-%m-%d} {hh}:00")] = o
    A = []
    for d in pd.date_range(pd.Timestamp(d0) - pd.Timedelta(days=2), d1):
        for h in range(24):
            f = Path(raiz) / f"ema/{d:%Y/%m/%d}/{h:02d}.csv.gz"
            if f.exists():
                try:
                    x = pd.read_csv(f, dtype={"codigo": str}); A.append(x[x.codigo.isin(O.keys())])
                except Exception:
                    pass
    A = pd.concat(A, ignore_index=True); A["momento"] = pd.to_datetime(A["momento"])
    # satélite: resumen horario archivado (datos/sat) → serie de 3 imágenes por hora para satelite.sensorial
    # [lluvia, nube fría, despejado, tope más frío, rayos, nube 10 km %, nube 30 km %, área fría %, lluvia máx, imágenes]
    S = {}
    for d in pd.date_range(pd.Timestamp(d0) - pd.Timedelta(days=2), d1):
        f = Path(raiz) / f"sat/{d:%Y/%m/%d}.json"
        if not f.exists():
            continue
        for hh, est in json.loads(f.read_text()).items():
            h = pd.Timestamp(f"{d:%Y-%m-%d} {hh}:00")
            for cod, x in est.items():
                if not isinstance(x, list) or len(x) < 9:
                    continue
                fr = dict(nub10=x[5], nub30=x[6], t13n10=x[3], frio30=x[7], rr10=x[8], ray10=(x[4] or 0) / 6, ray30=(x[4] or 0) / 6, _glm=True)
                for m in (55, 45, 35, 25, 15, 5):
                    S.setdefault(cod, []).append((h - pd.Timedelta(minutes=m), fr))
    S = {c: sorted(v, key=lambda z: z[0]) for c, v in S.items()}
    return O, {c: g.drop_duplicates("momento").sort_values("momento") for c, g in A.groupby("codigo")}, S


def num(o, el, comp=None):
    x = (o.get(el) or {}).get(comp or el)
    return x if isinstance(x, (int, float)) else None


def put(o, el, x, comp=None):
    o.setdefault(el, {})[comp or el] = x


# ----------------------------------------------------------------- errores (cada uno devuelve False si no aplica a esa observación)
def transponer(o, x, t, obs):
    """Dígitos cambiados en Ts: 15,1 → 11,5 (los dos últimos dígitos)."""
    v = num(o, "Ts", "Ts")
    if v is None:
        return False
    s = f"{abs(v):.1f}".replace(".", "")
    if len(s) < 2 or s[-1] == s[-2]:
        return False
    s2 = s[:-2] + s[-1] + s[-2]
    nv = round(math.copysign(int(s2) / 10, v), 1)
    if abs(nv - v) < 0.5:
        return False
    put(o, "Ts", nv, "Ts"); return True


def decena(o, x, t, obs):
    v = num(o, "Ts", "Ts")
    if v is None:
        return False
    put(o, "Ts", round(v + x, 1), "Ts"); return True


def desvio(o, x, t, obs):
    v = num(o, "Ts", "Ts")
    if v is None:
        return False
    put(o, "Ts", round(v + x, 1), "Ts"); return True


def signo(o, x, t, obs):
    v = num(o, "Ts", "Ts")
    if v is None or abs(v) < 1:
        return False
    put(o, "Ts", -v, "Ts"); return True


def td_en_ts(o, x, t, obs):
    v, td = num(o, "Ts", "Ts"), num(o, "Td", "Td")
    if v is None or td is None or abs(v - td) < 1:
        return False
    put(o, "Td", v, "Td"); return True


def hr_cruzada(o, x, t, obs):
    td = num(o, "Td", "Td")
    if td is None or num(o, "HR", "HR") is None or not 1 <= td <= 100:
        return False
    put(o, "HR", round(td), "HR"); return True


def qff_qfe(o, x, t, obs):
    a, b = num(o, "QFE", "QFE"), num(o, "QFF", "QFF")
    if a is None or b is None or abs(a - b) < 3:
        return False
    put(o, "QFF", a, "QFF"); return True


def qff_digito(o, x, t, obs):
    b = num(o, "QFF", "QFF")
    if b is None:
        return False
    put(o, "QFF", round(b + x, 1), "QFF"); return True


def otra_hora(o, x, t, obs):
    """Ts, Td y HR copiados de la observación de x horas antes (lectura a otra hora)."""
    p = obs.get(t - pd.Timedelta(hours=x))
    if not p or num(p, "Ts", "Ts") is None or num(o, "Ts", "Ts") is None or abs(num(p, "Ts", "Ts") - num(o, "Ts", "Ts")) < 1:
        return False
    for el in ("Ts", "Td", "HR"):
        if num(p, el, el) is not None:
            put(o, el, num(p, el, el), el)
    return True


def viento_x10(o, x, t, obs):
    f = num(o, "VTO", "ff")
    if f is None or f < 2:
        return False
    put(o, "VTO", f * 10, "ff"); return True


def viento_dir(o, x, t, obs):
    d, f = num(o, "VTO", "dd"), num(o, "VTO", "ff")
    if d is None or f is None or f < 5 or d == 0:
        return False
    put(o, "VTO", int((d + x - 1) % 360 + 1), "dd"); return True


def nubosidad(o, x, t, obs):
    """Nubosidad 0 con el cielo cubierto en la hora anterior y sin fenómeno."""
    n, p = num(o, "N", "N"), obs.get(t - pd.Timedelta(hours=1))
    if n is None or p is None or (num(p, "N", "N") or 0) < 7:
        return False
    put(o, "N", 0, "N"); put(o, "Nubes", 0, "Nh"); return True


def niebla_sin_vis(o, x, t, obs):
    vv = num(o, "VVSINOP", "VV")
    if vv is None or vv < 5000:
        return False
    put(o, "WWSINOP", 45, "ww"); return True


def txam(o, x, t, obs):
    v = num(o, "TxAM", "TxAM")
    if v is None:
        return False
    put(o, "TxAM", round(v + x, 1), "TxAM"); return True


def tnam(o, x, t, obs):
    v = num(o, "TnAM", "TnAM")
    if v is None:
        return False
    put(o, "TnAM", round(v + x, 1), "TnAM"); return True


ERRORES = [
    ("Ts con dígitos cambiados (15,1 → 11,5)", [None], transponer),
    ("Ts con error de decena", [10, -10], decena),
    ("Ts desviada del sensor (°C)", [0.5, 1, 1.5, 2, 3, 5], desvio),
    ("Ts con signo cambiado", [None], signo),
    ("Td copiada de Ts (casilla corrida)", [None], td_en_ts),
    ("HR igual al Td (campo cruzado)", [None], hr_cruzada),
    ("QFF copiada de la QFE", [None], qff_qfe),
    ("QFF con dígito errado (hPa)", [1, 10], qff_digito),
    ("Lectura de otra hora (h antes)", [1, 3], otra_hora),
    ("Viento ×10", [None], viento_x10),
    ("Dirección del viento girada (°)", [90, 180], viento_dir),
    ("Nubosidad 0 tras cielo cubierto", [None], nubosidad),
    ("Niebla (ww 45) con visibilidad ≥ 5 km", [None], niebla_sin_vis),
    ("Máxima AM desviada (°C)", [0.5, 1, 2, 3, 5], txam),
    ("Mínima AM desviada (°C)", [0.5, 1, 2, 3, 5], tnam),
]


def sat_n0(o, x, t, obs):
    """Cielo despejado (N 0) cuando el observador vio cubierto (N ≥ 7)."""
    if (num(o, "N", "N") or 0) < 7:
        return False
    put(o, "N", 0, "N"); put(o, "Nubes", 0, "Nh"); return True


def sat_n8(o, x, t, obs):
    """Cielo cubierto (N 8) cuando el observador vio despejado (N ≤ 1)."""
    n = num(o, "N", "N")
    if n is None or n > 1:
        return False
    put(o, "N", 8, "N"); return True


def sat_lluvia(o, x, t, obs):
    """Lluvia (ww 61) cuando el observador no informó precipitación y N ≤ 2."""
    ww, n = num(o, "WWSINOP", "ww"), num(o, "N", "N")
    if n is None or n > 2 or (ww is not None and ww >= 50):
        return False
    put(o, "WWSINOP", 61, "ww"); return True


def sat_tormenta(o, x, t, obs):
    ww = num(o, "WWSINOP", "ww")
    if ww is not None and ww >= 17:
        return False
    put(o, "WWSINOP", 95, "ww"); return True


def neblina_vis_baja(o, x, t, obs):
    """Neblina (ww 10) con visibilidad < 1000 m (debió ser niebla)."""
    put(o, "WWSINOP", 10, "ww"); put(o, "VVSINOP", 600, "VV"); return True


def niebla_seca(o, x, t, obs):
    """Niebla (ww 45) con Ts − Td ≥ x °C y visibilidad < 1000 m (aire demasiado seco para niebla)."""
    ts, td = num(o, "Ts", "Ts"), num(o, "Td", "Td")
    if ts is None or td is None or not x <= ts - td < x + 2:      # se usa el aire real: solo se agrega la niebla
        return False
    put(o, "WWSINOP", 45, "ww"); put(o, "VVSINOP", 500, "VV"); return True


ERRORES += [("Neblina (ww 10) con visibilidad < 1000 m", [None], neblina_vis_baja),
            ("Niebla (ww 45) con aire seco (Ts − Td, °C)", [3, 5, 8], niebla_seca)]

SATERR = [
    ("Satélite: N 0 con cielo cubierto", [None], sat_n0),
    ("Satélite: N 8 con cielo despejado", [None], sat_n8),
    ("Satélite: lluvia sin nubes", [None], sat_lluvia),
    ("Satélite: tormenta sin rayos", [None], sat_tormenta),
]
ERRORES += SATERR


def clave(h):
    return (h["hora"], h["regla"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", default="datos"); ap.add_argument("--dias", default="2026-11-12:2026-11-28")
    ap.add_argument("--n", type=int, default=400); ap.add_argument("--salida", default="datos/simulacion")
    ap.add_argument("--n_fa", type=int, default=0); ap.add_argument("--solo_fa", action="store_true")
    ap.add_argument("--solo", default=""); ap.add_argument("--sufijo", default="")
    a = ap.parse_args()
    random.seed(23); np.random.seed(23)
    d0, d1 = a.dias.split(":")
    O, A, SAT = cargar(a.datos, d0, d1)
    cand = [(c, t) for c, ob in O.items() if c in A for t in ob if pd.Timestamp(d0) <= t <= pd.Timestamp(d1) + pd.Timedelta(hours=23)]
    print("estaciones", len(O), "con minutario", len(A), "observaciones candidatas", len(cand), flush=True)

    def revisar(cod, t, obs):
        ven = {k: v for k, v in obs.items() if t - pd.Timedelta(hours=30) <= k <= t}
        Aw = A[cod][(A[cod].momento > t - pd.Timedelta(hours=38)) & (A[cod].momento <= t + pd.Timedelta(minutes=5))]
        try:
            return [h for h in SEN.revisar(cod, ven, Aw, horas=1, sat=SAT.get(cod)) if h["hora"] == str(t)]
        except Exception as ex:
            print("revisar", cod, t, repr(ex)[:200]); return None

    # hallazgos en observaciones sin tocar
    fa, nfa, det = Counter(), 0, []
    for cod, t in random.sample(cand, min(a.n_fa or a.n, len(cand))):
        r = revisar(cod, t, O[cod])
        if r is None:
            continue
        nfa += 1
        for h in r:
            fa[h["regla"]] += 1
            det.append(dict(codigo=cod, hora=str(t), regla=h["regla"], **{k: v for k, v in h.items() if k not in ("regla", "hora", "codigo")}))
    print("sin error:", nfa, "observaciones;", sum(fa.values()), "hallazgos", fa.most_common(12), flush=True)
    filas = []
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True); sf = a.sufijo
    pd.DataFrame(det).to_csv(out / f"obs_fa_detalle{sf}.csv", index=False)
    pd.DataFrame([dict(regla=r, hallazgos=c, observaciones=nfa, por_100=round(100 * c / nfa, 2)) for r, c in fa.most_common()]).to_csv(out / f"obs_sin_error{sf}.csv", index=False)
    if a.solo_fa:
        return
    for nom, tams, f in ERRORES:
        if a.solo and not any(x in nom for x in a.solo.split("|")):
            continue
        for x in tams:
            k = n = intentos = 0; reglas = Counter(); sat_k = [0]
            while n < a.n and intentos < a.n * 20:
                intentos += 1
                cod, t = random.choice(cand)
                obs = dict(O[cod]); o = copy.deepcopy(obs[t])
                if not f(o, x, t, obs):
                    continue
                base = revisar(cod, t, obs)
                if base is None:
                    continue
                obs2 = dict(obs); obs2[t] = o
                nue = revisar(cod, t, obs2)
                if nue is None:
                    continue
                b = {clave(h) for h in base}
                nuevas = [h for h in nue if clave(h) not in b]
                if f in [z[2] for z in SATERR]:
                    nuevas_sat = [h for h in nuevas if h["regla"].startswith("SAT")]
                    sat_k[0] += bool(nuevas_sat)
                n += 1
                if nuevas:
                    k += 1
                    for h in nuevas:
                        reglas[h["regla"]] += 1
            lo, hi = wilson(k, n)
            filas.append(dict(error=nom, tamano=x, ensayos=n, detectados=k, POD=round(100 * k / n, 1) if n else None, IC95_bajo=lo, IC95_alto=hi,
                              POD_satelite=round(100 * sat_k[0] / n, 1) if n and f in [z[2] for z in SATERR] else None,
                              reglas=" · ".join(f"{r} ({c})" for r, c in reglas.most_common(4))))
            print(filas[-1], flush=True)
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(filas).to_csv(out / f"obs_deteccion{sf}.csv", index=False)
    (out / f"obs_resumen{sf}.json").write_text(json.dumps(dict(dias=a.dias, n=a.n, observaciones_sin_error=nfa, hallazgos_sin_error=sum(fa.values()), semilla=23), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
