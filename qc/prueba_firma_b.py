"""EXACTO-DMC tipo B para la firma del agua: pulsos de manguera y obstrucciones inyectados en la lluvia real de 2025 (cada 15 min).
Pulso: se agrega agua rectangular en un período seco, en horario hábil (13–21 UTC). Se detecta si el evento queda como
F_AGUA_SIN_LLUVIA o F_AGUA_IMPOSIBLE. Obstrucción: un evento real con lluvia fuerte en las vecinas se reparte con un tope por
cuarto de hora (techo); se detecta si queda F_TECHO. Usa qc/firma_agua.py tal cual. Uso: python qc/prueba_firma_b.py datos salida"""
import json, math, random, sys, glob
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import firma_agua as FA

SEM = 20261203


def wilson(k, n, z=1.96):
    if not n:
        return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round(100 * (c - r) / d, 1), round(100 * (c + r) / d, 1))


def evaluar(c, S2, t0, t1, SER, VEC, ext):
    """Evento de la estación c que contiene [t0, t1] tras la inyección, con sus banderas."""
    w = S2.loc[t0 - pd.Timedelta(days=2):t1 + pd.Timedelta(days=2)]
    ev = [e for e in FA.eventos(w) if e["ini"] <= t1 and e["fin"] >= t0]
    if not ev:
        return None
    e = max(ev, key=lambda z: z["total"])
    SER2 = dict(SER); SER2[c] = S2
    E = FA.reglas(pd.DataFrame([dict(cod=c, **e, **FA.respaldo(c, e, SER2, VEC, ext))]))
    return E.iloc[0]


def main():
    raiz, sal = sys.argv[1], Path(sys.argv[2]); n = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
    sal.mkdir(parents=True, exist_ok=True); rnd = random.Random(SEM)
    est = {e["codigo"]: (e["lat"], e["lon"]) for e in json.load(open(f"{raiz}/estaciones.json")) if e.get("lat")}
    cods = sorted(Path(p).name for p in glob.glob(f"{raiz}/firma_agua/[0-9]*"))
    SER = {c: FA.serie(raiz, c) for c in cods}
    SER = {c: s for c, s in SER.items() if s is not None and c not in ("340125", "330111", "330075")}
    cods = sorted(SER)
    VEC = {c: [v for v in cods if v != c and c in est and v in est and FA.km(est[c], est[v]) <= FA.VEC_KM] for c in cods}
    ext = FA.cargar_ext(raiz)
    filas = []
    # ---- pulsos (manguera / riego / limpieza)
    for tot, pasos in [(1, 2), (2, 2), (3, 3), (5, 3), (8, 2), (15, 2), (30, 1)]:
        k = m = intentos = 0; marcas = {}
        while m < n and intentos < n * 30:
            intentos += 1
            c = rnd.choice(cods); S = SER[c]
            idx = S.index[(S.index.year == 2025) & (S.index.hour >= 13) & (S.index.hour <= 20)]
            if not len(idx):
                continue
            t0 = idx[rnd.randrange(len(idx))]; t1 = t0 + pd.Timedelta(minutes=15 * (pasos - 1))
            vent = S["mm"].loc[t0 - pd.Timedelta(hours=6):t1 + pd.Timedelta(hours=6)]
            if vent.isna().mean() > 0.2 or vent.fillna(0).sum() > 0:
                continue
            S2 = S.copy(); S2.loc[t0:t1, "mm"] = round(tot / pasos, 1)
            r = evaluar(c, S2, t0, t1, SER, VEC, ext)
            if r is None:
                continue
            m += 1; ok = bool(r.F_AGUA_SIN_LLUVIA or r.F_AGUA_IMPOSIBLE); k += ok
            marcas[r.clase] = marcas.get(r.clase, 0) + 1
        lo, hi = wilson(k, m)
        filas.append(dict(tipo="B", error="pulso de agua (manguera/riego)", tamano=f"{tot} mm en {15*pasos} min", ensayos=m, detectados=k,
                          POD=round(100 * k / m, 1) if m else None, IC95_bajo=lo, IC95_alto=hi, clases=json.dumps(marcas, ensure_ascii=False)))
        print(filas[-1], flush=True)
    # ---- obstrucción parcial (techo)
    reales = []
    for c in cods:
        for e in FA.eventos(SER[c].loc["2025"]):
            if e["total"] >= 5:
                reales.append((c, e))
    for tope in [0.1, 0.2, 0.3, 0.5, 1.0]:
        k = m = intentos = 0
        while m < n and intentos < n * 20:
            intentos += 1
            c, e = rnd.choice(reales); S = SER[c]
            r0 = FA.respaldo(c, e, SER, VEC, ext)
            if r0["clase"] != "real" or (r0.get("vec_max1h_med") or 0) < FA.TECHO_VEC1H:
                continue
            tot = e["total"]; pasos = int(math.ceil(tot / tope))
            t0 = e["ini"] + pd.Timedelta(minutes=15); t1 = t0 + pd.Timedelta(minutes=15 * (pasos - 1))
            S2 = S.copy(); S2.loc[e["ini"]:e["fin"], "mm"] = 0.0
            S2 = S2.reindex(S2.index.union(pd.date_range(t0, t1, freq="15min"))); S2.loc[t0:t1, "mm"] = tope
            r = evaluar(c, S2, t0, t1, SER, VEC, ext)
            if r is None:
                continue
            m += 1; k += bool(r.F_TECHO)
        lo, hi = wilson(k, m)
        filas.append(dict(tipo="B", error="obstrucción parcial (techo)", tamano=f"tope {tope} mm/15 min", ensayos=m, detectados=k,
                          POD=round(100 * k / m, 1) if m else None, IC95_bajo=lo, IC95_alto=hi))
        print(filas[-1], flush=True)
    pd.DataFrame(filas).to_csv(sal / "firma_deteccion.csv", index=False)
    json.dump(dict(semilla=SEM, ensayos_por_caso=n, estaciones=len(cods), eventos_reales_base=len(reales)), open(sal / "firma_resumen.json", "w"), indent=1)


if __name__ == "__main__":
    main()
