"""FANTASMA (estación fantasma) de Isla de Pascua, en vivo y solo informativa.
T_f = b0 + b1·T_modelo + b2·normal(día, hora) + b3·anomalía de las últimas 24 h + armónicos (k = 1, 2).
Coeficientes y umbral (3,5σ) ajustados con el PRONÓSTICO HISTÓRICO de Open-Meteo (qc/fantasma_pascua.py → datos/simulacion/fantasma/fantasma_pascua.json):
el modelo no ve la observación, igual que en vivo. Si Mataveri se aparta más del umbral de su fantasma → alerta informativa (nivel 0)."""
import json
from pathlib import Path
import numpy as np, pandas as pd
from scipy.interpolate import CubicSpline
import pruebas as P
COD = "270001"


def _normal(raiz):
    N = json.loads((Path(raiz) / f"normal/{COD}.json").read_text())["vars"]["Ts"]["mes"]; x = np.array([15.5 + 30.44 * i for i in range(13)])
    return {h: CubicSpline(x, [N[str(i % 12 + 1)][str(h)][0] for i in range(13)], bc_type="periodic") for h in range(24)}


def evaluar(raiz, A, M):
    cfg = json.loads((Path(raiz) / "simulacion/fantasma/fantasma_pascua.json").read_text())["pronostico_historico"]
    b, thr = np.array(cfg["coef"]), float(cfg["umbral"])
    if A is None or not len(A) or M is None:
        return [], dict(estado="sin datos")
    g = A[A["codigo"].astype(str) == COD].dropna(subset=["T"]).set_index("momento").sort_index()["T"]
    if g.empty:
        return [], dict(estado="sin datos de Mataveri")
    T = g[g.index.minute == 0]
    NOR = _normal(raiz)
    nor = pd.Series([float(NOR[t.hour](t.dayofyear)) for t in T.index], index=T.index)
    an = (T - nor).rolling("24h", closed="left").mean()
    m = M[M["codigo"].astype(str) == COD].set_index("momento")["T"]
    t = T.index[-1]
    if t not in m.index or pd.isna(an.iloc[-1]):
        return [], dict(estado="falta modelo o historia de 24 h")
    w = 2 * np.pi * t.hour / 24
    x = np.array([1, m[t], nor.iloc[-1], an.iloc[-1], np.cos(w), np.sin(w), np.cos(2 * w), np.sin(2 * w)])
    tf = float(x @ b); d = float(T.iloc[-1] - tf)
    info = dict(momento=str(t), obs=round(float(T.iloc[-1]), 1), fantasma=round(tf, 1), dif=round(d, 1), umbral=thr)
    if abs(d) > thr:
        return [P.alerta(COD, "fantasma", "T", 0, t, T.iloc[-1], tf,
                         f"FANTASMA: Mataveri marca {T.iloc[-1]:.1f} °C y su estación fantasma (modelo + normal + anomalía de 24 h) espera {tf:.1f} °C: "
                         f"se aparta {d:+.1f} °C (umbral ±{thr:.1f} °C). Isla de Pascua no tiene vecinas: revisar el sensor.")], info
    return [], info
