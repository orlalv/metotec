"""Estación fantasma de Mataveri (270001): prueba con PRONÓSTICO HISTÓRICO de Open-Meteo (sin ver el dato real)
y, para comparar, con el REANÁLISIS ERA5 (que asimila observaciones). Período 2025-01-01 a 2026-11-30.
Modelo: T_f = b0 + b1·T_modelo + b2·normal(día,hora) + b3·anomalía 24 h + armónicos diarios (k=1,2); validación dejando un día fuera.
EXACTO tipo B: sesgo 6 h (+1..+5 °C), pegado 3/6/12 h, valor aislado 3/5/8 °C; 1.000 ensayos; falsas alarmas en 1.000 ventanas sanas."""
import io, json, math, sys, random, gzip
from pathlib import Path
import numpy as np, pandas as pd, requests
from scipy.interpolate import CubicSpline
LAT, LON = -27.1587, -109.4250
D0, D1 = "2025-01-01", "2026-11-30"
raiz = Path(sys.argv[1]); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)

def obs():
    fr = []
    for y in (2024, 2025, 2026):
        f = raiz / f"saclim/270001/{y}/Temperatura.csv.gz"
        if f.exists():
            d = pd.read_csv(f, sep=";"); d["t"] = pd.to_datetime(d.Instante); fr.append(d.set_index("t").Ts)
    s = pd.concat(fr).dropna(); s = s[~s.index.duplicated()]; return s[(s.index.minute == 0)].sort_index()

def modelo(url, extra):
    r = requests.get(url, params=dict(latitude=LAT, longitude=LON, hourly="temperature_2m", start_date="2024-12-29", end_date=D1, timezone="UTC", **extra), timeout=120).json()
    return pd.Series(r["hourly"]["temperature_2m"], index=pd.to_datetime(r["hourly"]["time"]), dtype=float)

def normal():
    N = json.loads((raiz / "normal/270001.json").read_text())["vars"]["Ts"]["mes"]; x = np.array([15.5 + 30.44 * i for i in range(13)])
    return {h: CubicSpline(x, [N[str(i % 12 + 1)][str(h)][0] for i in range(13)], bc_type="periodic") for h in range(24)}

def X(T, M, NOR):
    nor = pd.Series([float(NOR[t.hour](t.dayofyear)) for t in T.index], index=T.index)
    an = (T - nor).rolling("24h", closed="left").mean()
    h = T.index.hour.to_numpy(); w = 2 * np.pi * h / 24
    return pd.DataFrame({"m": M.reindex(T.index), "n": nor, "a": an, "c1": np.cos(w), "s1": np.sin(w), "c2": np.cos(2 * w), "s2": np.sin(2 * w)}, index=T.index)

def ajustar(T, F, excl=None):
    ok = F.notna().all(axis=1) & T.notna(); 
    if excl is not None: ok &= ~excl
    A = np.c_[np.ones(ok.sum()), F[ok].to_numpy()]; b, *_ = np.linalg.lstsq(A, T[ok].to_numpy(), rcond=None); return b

def pred(b, F): return b[0] + F.to_numpy() @ b[1:]

def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)); return round(100 * (c - r) / d, 1), round(100 * (c + r) / d, 1)

T = obs(); NOR = normal(); res = {}
for nom, url, extra in (("pronostico_historico", "https://historical-forecast-api.open-meteo.com/v1/forecast", {}), ):
    M = modelo(url, extra); Tp = T[(T.index >= D0) & (T.index <= D1 + " 23:00")]
    F = X(T, M, NOR).reindex(Tp.index)
    dia = Tp.index.normalize(); P = pd.Series(np.nan, index=Tp.index)
    for d in dia.unique():                       # validación dejando un día fuera
        m = dia == d; b = ajustar(Tp, F, excl=m); P[m] = pred(b, F[m].fillna(0)) if F[m].notna().all(axis=1).any() else np.nan
        P[m & ~F.notna().all(axis=1).to_numpy()] = np.nan
    e = (Tp - P).dropna(); sig = float(e.std()); thr = round(3.5 * sig, 2)
    if "--serie" in sys.argv:
        pd.DataFrame({"obs": Tp, "fantasma": P, "modelo": M.reindex(Tp.index)}).loc["2026-11-01":].to_csv(out / "fantasma_serie.csv"); print("serie guardada", flush=True); sys.exit(0)
    b_all = ajustar(Tp, F)
    r = dict(horas=int(len(e)), MAE=round(float(e.abs().mean()), 2), r=round(float(np.corrcoef(Tp[e.index], P[e.index])[0, 1]), 3), sigma=round(sig, 2), umbral=thr,
             MAE_solo_modelo=round(float((Tp - M.reindex(Tp.index)).sub((Tp - M.reindex(Tp.index)).mean()).abs().mean()), 2))
    rng = random.Random(20261203); idx = e.index
    def detecta(Tm):                               # recalcula las variables con la serie alterada (la anomalía de 24 h también se contamina)
        Fm = X(Tm, M, NOR).reindex(Tm.index); p = pred(b_all, Fm.fillna(0)); return np.abs(Tm.to_numpy() - p) > thr
    casos = [("sesgo 6 h", x) for x in (1, 2, 3, 4, 5)] + [("pegado", x) for x in (3, 6, 12)] + [("aislado", x) for x in (3, 5, 8)]
    det = []
    for tipo, x in casos:
        k = n = 0
        for _ in range(1000):
            t0 = idx[rng.randrange(48, len(idx) - 24)]
            W = T[t0 - pd.Timedelta(hours=30):t0 + pd.Timedelta(hours=12)].copy()
            if len(W) < 36: continue
            if tipo == "sesgo 6 h": msk = (W.index >= t0) & (W.index < t0 + pd.Timedelta(hours=6)); W[msk] += x
            elif tipo == "pegado": msk = (W.index >= t0) & (W.index < t0 + pd.Timedelta(hours=x)); W[msk] = W[W.index >= t0].iloc[0]
            else: msk = W.index == t0; W[msk] += x * rng.choice((-1, 1))
            fl = detecta(W)[msk]; n += 1; k += bool(np.nan_to_num(fl).any())
        lo, hi = wilson(k, n); det.append(dict(error=tipo, tamano=x, n=n, pct=round(100 * k / n, 1), IC95=f"{lo}–{hi}"))
    fa = 0; nf = 0
    for _ in range(1000):
        t0 = idx[rng.randrange(48, len(idx) - 24)]; W = T[t0 - pd.Timedelta(hours=30):t0 + pd.Timedelta(hours=6)]
        if len(W) < 30: continue
        fl = detecta(W)[W.index >= t0]; nf += 1; fa += bool(np.nan_to_num(fl).any())
    r["deteccion"] = det; r["falsas_alarmas_por_100"] = round(100 * fa / nf, 1); r["ventanas_sanas"] = nf
    r["coef"] = [round(float(x), 5) for x in b_all]; r["variables"] = ["1"] + list(F.columns)
    res[nom] = r; print(nom, json.dumps(r, ensure_ascii=False), flush=True)
(out / "fantasma_pascua.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
