"""EXACTO-DMC aplicado a C3T-DMC (tipo B: errores inyectados en datos reales del minutario).
Mide: (a) en 24 h reales sin tocar, cuántas veces C3T diría «error» (falsa alarma) o «extremo real» (confirmación);
(b) por tipo y tamaño de error inyectado, cuántas veces lo detecta (error_sensor o sensor_degradado) y cuántas
veces lo dejaría pasar como «extremo real» (lo peor: bajaría una alerta de un error).
Intervalos de Wilson; semilla fija. NO toca las alertas en vivo.
"""
import argparse, json, math, random, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import c3t as C

SEMILLA = 20261203


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round(100 * (c - r) / d, 1), round(100 * (c + r) / d, 1))


def iny(S, tipo, x, r):
    """S: DataFrame de 24 h (índice momento, columnas T/HR/Td). Devuelve copia con el error."""
    S = S.copy(); n = len(S); T = S["T"].to_numpy(dtype=float).copy()
    i = r.randrange(n // 2, n - 2)
    if tipo == "valor aislado":
        k = 1 if (S.index[1] - S.index[0]) > pd.Timedelta("2min") else r.randint(1, 3)
        T[i:i + k] += x
    elif tipo == "escalón":
        T[i:] += x
    elif tipo == "meseta (pegado)":
        j = S.index.searchsorted(S.index[i] + pd.Timedelta(hours=x)); i0 = max(0, j - (j - i)); T[i0:j] = T[i0]
    elif tipo == "deriva lenta":
        T += np.linspace(0, x, n)
    elif tipo == "ruido (dientes de sierra)":
        j = S.index.searchsorted(S.index[i] - pd.Timedelta(hours=2)); seg = np.arange(i - j)
        T[j:i] += np.where(seg % 2 == 0, x, -x)
    elif tipo == "HR pegada":
        if "HR" in S and S["HR"].notna().any():
            S["HR"] = float(S["HR"].dropna().iloc[0])
    S["T"] = T
    return S


CASOS = [("valor aislado", [2, 4, 6, 9]), ("escalón", [1, 2, 3, 4, 6]), ("meseta (pegado)", [1.5, 3, 6]),
         ("deriva lenta", [1, 2, 3, 4]), ("ruido (dientes de sierra)", [0.5, 1, 2]), ("HR pegada", [0])]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", default="datos"); ap.add_argument("--desde", default="2026-11-08"); ap.add_argument("--hasta", default="2026-12-02")
    ap.add_argument("--n", type=int, default=1000); ap.add_argument("--salida", default="salida/c3t")
    ap.add_argument("--pkl", default="")
    a = ap.parse_args()
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    X = C.C3T(a.datos)
    D = pd.read_pickle(a.pkl) if a.pkl else X.cargar(a.desde, a.hasta)
    D = D[["codigo", "momento"] + [c for c in ("T", "HR", "Td") if c in D]].dropna(subset=["T"])
    H = C.preparar_horario(D, X.alt)
    G = {c: g.set_index("momento").sort_index() for c, g in D.groupby("codigo")}
    t0 = H.index.min() + pd.Timedelta(days=4); t1 = H.index.max()
    horas = [t for t in H.index if t0 <= t <= t1]
    cand = [c for c in H.columns if len([v for v in X.V.get(c, []) if v in H.columns]) >= 2]
    print("estaciones", len(G), "con ≥2 vecinas C3T", len(cand), "horas", len(horas), flush=True)

    def tomar(r):
        for _ in range(200):
            c = r.choice(cand); m = r.choice(horas)
            S = G[c].loc[m - pd.Timedelta(hours=24):m]
            if len(S) >= 30 and S.index.max() - S.index.min() >= pd.Timedelta(hours=20) and H[c].loc[m - pd.Timedelta(days=4):m].notna().sum() > 60:
                return c, m, S
        return None

    def ev(c, m, S):
        return C.evaluar_en(D, c, m, X.V, X.alt, X.normal(c, m.month), True, H=H, serie=S)

    filas, det = [], []
    # (a) reales sin tocar
    r = random.Random(SEMILLA); cnt = {}
    for _ in range(a.n):
        t = tomar(r)
        if not t:
            continue
        v, mk = ev(*t); cnt[v] = cnt.get(v, 0) + 1
        det.append(dict(caso="real sin tocar", tamano="", codigo=t[0], momento=t[1], veredicto=v, **mk))
    n = sum(cnt.values())
    for v, k in sorted(cnt.items()):
        lo, hi = wilson(k, n); filas.append(dict(caso="real sin tocar", tamano="", veredicto=v, n=n, k=k, pct=round(100 * k / n, 1), IC95_bajo=lo, IC95_alto=hi))
    print("real sin tocar", cnt, flush=True)
    # (b) errores inyectados
    for ci, (tipo, tams) in enumerate(CASOS):
        for x in tams:
            r = random.Random(SEMILLA + 100 * ci + int(10 * x)); k = pase = n = 0
            for _ in range(a.n):
                t = tomar(r)
                if not t:
                    continue
                c, m, S = t
                if tipo == "HR pegada" and ("HR" not in S or S["HR"].dropna().std() < 2):
                    continue
                v0, _ = ev(c, m, S)
                if v0 == "error_sensor":       # la ventana ya era sospechosa sin tocar: no sirve para medir
                    continue
                v, mk = ev(c, m, iny(S, tipo, x, r)); n += 1
                k += v in ("error_sensor", "sensor_degradado"); pase += v == "extremo_real"
                if len(det) < 20000 and r.random() < 0.05:
                    det.append(dict(caso=tipo, tamano=x, codigo=c, momento=m, veredicto=v, **mk))
            lo, hi = wilson(k, n); l2, h2 = wilson(pase, n)
            filas.append(dict(caso=tipo, tamano=x, veredicto="detecta (error o degradado)", n=n, k=k, pct=round(100 * k / max(n, 1), 1), IC95_bajo=lo, IC95_alto=hi))
            filas.append(dict(caso=tipo, tamano=x, veredicto="lo deja pasar como extremo real", n=n, k=pase, pct=round(100 * pase / max(n, 1), 1), IC95_bajo=l2, IC95_alto=h2))
            print(f"{tipo:28s} {x:>4} → detecta {100 * k / max(n, 1):5.1f} %  pasa como real {100 * pase / max(n, 1):5.1f} %  (n={n})", flush=True)
    pd.DataFrame(filas).to_csv(out / "c3t_exacto.csv", index=False)
    pd.DataFrame(det).to_csv(out / "c3t_detalle.csv", index=False)
    # caso de control: Chacalluta a las 18 UTC
    ctrl = []
    for m in pd.date_range(t0.normalize() + pd.Timedelta(hours=18), t1, freq="D"):
        if "180005" in G:
            S = G["180005"].loc[m - pd.Timedelta(hours=24):m]
            v, mk = ev("180005", m, S) if len(S) >= 30 else ("sin_datos", {})
            ctrl.append(dict(momento=m, veredicto=v, **mk))
    pd.DataFrame(ctrl).to_csv(out / "c3t_chacalluta.csv", index=False)
    print("Chacalluta 18 UTC:", pd.Series([c["veredicto"] for c in ctrl]).value_counts().to_dict())


if __name__ == "__main__":
    main()
