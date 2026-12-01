"""Vecina virtual para estaciones aisladas (temperatura).

Idea de Orlando Álvarez Bustamante (piloto El Colorado 330077, 27-11-2026): donde no hay vecinas reales se simula una
estación de referencia combinando
  A · WRF-DMC corregido por su sesgo horario (hora UTC) en la estación, y
  B · mediana de las estaciones más cercanas («valle»), llevadas a la altura de la estación con −6,5 °C/km,
en una regresión  T = a + b·A + c·B  (versión C del piloto). Si no hay valle con dato, se usa solo A.

Calibración: minutario archivado (T horaria = mediana de la hora) y corridas WRF del archivo (la corrida más reciente
con 1–24 h de plazo; ECMWF si existe, si no GFS). Los días con falla (horas a más de 4σ de la virtual) se descartan y
se vuelve a ajustar. Validación: se esconde cada día y se entrena con los demás días sanos (error absoluto medio).
Una estación queda activa solo si su error medio es ≤ MAX_MAE.

Uso:
  python qc/vecina_virtual.py --datos datos [--salida qc/vecina_virtual.json] [--desde 2026-11-08]
La calibración se guarda en JSON; `referencia()` la aplica en el control espacial (solo como información).
"""
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

GRAD = 0.0065        # °C/m
MAX_MAE = 2.0        # °C: sobre esto la estación queda sin vecina virtual
MIN_DIAS = 7         # días sanos mínimos para calibrar
MIN_H_DIA = 12       # horas con dato para que un día cuente
N_VALLE = 5
RADIO_VALLE = 150    # km
Z_FALLA = 4.0


# ------------------------------------------------------------------ datos
def horaria(raiz, desde, hasta):
    """T horaria por estación = mediana de los minutos de la hora (un pico de un minuto no la mueve)."""
    partes = []
    for h in pd.date_range(desde.floor("h"), hasta.floor("h"), freq="h"):
        f = Path(raiz) / "ema" / h.strftime("%Y/%m/%d/%H.csv.gz")
        if f.exists():
            try:
                partes.append(pd.read_csv(f, usecols=["codigo", "momento", "T"], parse_dates=["momento"], dtype={"codigo": str}))
            except Exception:
                pass
    if not partes:
        return pd.DataFrame(columns=["codigo", "momento", "T"])
    A = pd.concat(partes, ignore_index=True).dropna(subset=["T"])
    A = A[(A["T"] > -60) & (A["T"] < 55)]
    A["momento"] = A["momento"].dt.floor("h")
    g = A.groupby(["codigo", "momento"])["T"]
    H = g.median().to_frame("T")
    H["n"] = g.size()
    return H[H["n"] >= 20].reset_index()[["codigo", "momento", "T"]]


def wrf_horario(raiz, desde, hasta):
    """T del WRF por estación y hora: corrida más reciente con 1–24 h de plazo (ECMWF si existe, si no GFS)."""
    fs = sorted((Path(raiz) / "wrf").glob("*/*/*.csv.gz"))
    lim0, lim1 = (desde - pd.Timedelta(days=2)).strftime("%Y%m%d%H"), hasta.strftime("%Y%m%d%H")
    fs = [f for f in fs if lim0 <= f.name[:10] <= lim1]
    if not fs:
        return pd.DataFrame(columns=["codigo", "momento", "Tw"])
    W = pd.concat([pd.read_csv(f, usecols=["codigo", "corrida", "fuente", "momento", "T"], parse_dates=["corrida", "momento"],
                               dtype={"codigo": str}) for f in fs], ignore_index=True).dropna(subset=["T"])
    plazo = (W["momento"] - W["corrida"]).dt.total_seconds() / 3600
    W = W[(plazo >= 1) & (plazo <= 24) & (W["momento"] >= desde) & (W["momento"] <= hasta)]
    W = W.assign(pref=(W["fuente"] == "ecmwf").astype(int)).sort_values(["pref", "corrida"])
    W = W.groupby(["codigo", "momento"]).tail(1)
    return W.rename(columns={"T": "Tw"})[["codigo", "momento", "Tw"]]


def aisladas_de(E, V):
    return sorted(c for c, L in V.items() if len(L) < 3)


def valle_de(E, cod, n=N_VALLE, radio=RADIO_VALLE):
    """Estaciones más cercanas sin importar la altura (se corrigen por altura al usarlas)."""
    from pruebas import distancia_km
    r = E.set_index("codigo")
    if cod not in r.index or pd.isna(r.at[cod, "lat"]):
        return []
    a = r.loc[cod]
    L = []
    for c, b in r.iterrows():
        if c == cod or pd.isna(b["lat"]):
            continue
        d = distancia_km(a["lat"], a["lon"], b["lat"], b["lon"])
        if d <= radio:
            L.append((c, d))
    return [c for c, _ in sorted(L, key=lambda x: x[1])[:n]]


def serie_valle(H, alt, cod, valle):
    """Mediana horaria de las vecinas de valle llevadas a la altura de la estación."""
    if not valle:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([], name="momento"))
    P = H[H["codigo"].isin(valle)].copy()
    P["Tc"] = P["T"] + GRAD * (P["codigo"].map(alt).fillna(0) - (alt.get(cod) or 0))
    return P.groupby("momento")["Tc"].median()


# ------------------------------------------------------------------ modelo
def _ajustar(D):
    """D: momento, T, Tw, Tv (Tv puede faltar). Devuelve parámetros."""
    sesgo = (D["T"] - D["Tw"]).groupby(D["momento"].dt.hour).median()
    sesgo = sesgo.reindex(range(24)).interpolate(limit_direction="both").fillna(0)
    A = D["Tw"] + D["momento"].dt.hour.map(sesgo)
    p = dict(sesgo=[round(float(x), 3) for x in sesgo], coef_a=[0.0, 1.0], coef_c=None)
    m = D["Tv"].notna()
    if m.sum() >= 48:
        X = np.column_stack([np.ones(m.sum()), A[m], D.loc[m, "Tv"]])
        p["coef_c"] = [float(x) for x in np.linalg.lstsq(X, D.loc[m, "T"], rcond=None)[0]]
    X = np.column_stack([np.ones(len(A)), A])
    p["coef_a"] = [float(x) for x in np.linalg.lstsq(X, D["T"], rcond=None)[0]]
    return p


def _predecir(p, D):
    A = D["Tw"] + D["momento"].dt.hour.map(lambda h: p["sesgo"][h])
    y = p["coef_a"][0] + p["coef_a"][1] * A
    if p.get("coef_c") is not None and "Tv" in D:
        c = p["coef_c"]
        m = D["Tv"].notna()
        y = y.where(~m, c[0] + c[1] * A + c[2] * D["Tv"])
    return y


def _dias_falla(D, p):
    """Días con alguna hora a más de Z_FALLA σ (σ robusta) de la virtual."""
    r = D["T"] - _predecir(p, D)
    s = max(1.4826 * float(np.median(np.abs(r - np.median(r)))), 0.5)
    malo = np.abs(r - np.median(r)) > Z_FALLA * s
    return set(D.loc[malo, "momento"].dt.date)


def calibrar_estacion(D):
    """D: momento, T, Tw, Tv. Devuelve dict con parámetros, validación y días descartados."""
    D = D.dropna(subset=["T", "Tw"]).copy()
    D["dia"] = D["momento"].dt.date
    cnt = D.groupby("dia").size()
    D = D[D["dia"].isin(cnt[cnt >= MIN_H_DIA].index)]
    malos = set()
    for _ in range(3):
        S = D[~D["dia"].isin(malos)]
        if S["dia"].nunique() < MIN_DIAS:
            break
        nuevos = _dias_falla(S, _ajustar(S)) | malos
        if nuevos == malos:
            break
        malos = nuevos
    S = D[~D["dia"].isin(malos)]
    dias = sorted(S["dia"].unique())
    res = dict(dias_sanos=len(dias), dias_falla=sorted(str(d) for d in malos), horas=int(len(S)),
               frac_valle=round(float(S["Tv"].notna().mean()), 2) if len(S) else 0)
    if len(dias) < MIN_DIAS:
        res.update(activa=False, motivo=f"pocos días sanos ({len(dias)})")
        return res
    err = []
    for d in dias:              # validación: se esconde un día y se entrena con los demás días sanos
        tr, te = S[S["dia"] != d], S[S["dia"] == d]
        err.append((te["T"] - _predecir(_ajustar(tr), te)).values)
    e = np.concatenate(err)
    p = _ajustar(S)
    r = S["T"] - _predecir(p, S)
    res.update(p, mae=round(float(np.mean(np.abs(e))), 2), sigma=round(float(np.std(e)), 2),
               p95=round(float(np.percentile(np.abs(e), 95)), 2),
               r=round(float(np.corrcoef(S["T"], _predecir(p, S))[0, 1]), 3), sesgo_res=round(float(r.mean()), 2))
    res["activa"] = res["mae"] <= MAX_MAE
    if not res["activa"]:
        res["motivo"] = f"error medio {res['mae']} °C > {MAX_MAE} °C"
    return res


def calibrar(raiz, E, V, desde, hasta):
    alt = {c: (None if pd.isna(z) else float(z)) for c, z in E.set_index("codigo")["alt"].items()}
    nom = E.set_index("codigo")["nombre"].to_dict()
    H = horaria(raiz, desde, hasta)
    W = wrf_horario(raiz, desde, hasta)
    out = {}
    for cod in aisladas_de(E, V):
        valle = valle_de(E, cod)
        D = H[H["codigo"] == cod][["momento", "T"]].merge(W[W["codigo"] == cod][["momento", "Tw"]], on="momento")
        D["Tv"] = D["momento"].map(serie_valle(H, alt, cod, valle))
        base = dict(nombre=nom.get(cod, cod), alt=alt.get(cod), vecinas_reales=len(V.get(cod, [])), valle=valle)
        if len(D) < MIN_DIAS * MIN_H_DIA:
            nh, nw = int((H["codigo"] == cod).sum()), int((W["codigo"] == cod).sum())
            mot = ("sin minutario ni WRF" if not nh and not nw else "sin minutario en el período" if not nh
                   else "el WRF-DMC no entrega esta estación" if not nw else f"pocas horas en común minutario–WRF ({len(D)})")
            base.update(activa=False, motivo=mot, horas=int(len(D)))
        else:
            base.update(calibrar_estacion(D))
        out[cod] = base
    return dict(generado=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), desde=str(desde), hasta=str(hasta),
                max_mae=MAX_MAE, estaciones=out)


# ------------------------------------------------------------------ aplicación en vivo (informativa)
def cargar(raiz):
    """Calibración vigente: <datos>/vecina_virtual.json (la deja vecina-virtual.yml cada lunes)."""
    p = Path(raiz) / "vecina_virtual.json"
    return json.loads(p.read_text()) if p.exists() else None


def referencia(H, W, E, cal):
    """Valor de la vecina virtual en la última hora de cada aislada activa.
    H: horario (codigo, momento, T); W: WRF.referencia (codigo, momento, T_w). Devuelve {cod: dict}."""
    if not cal or H is None or not len(H) or W is None or not len(W):
        return {}
    alt = {c: (None if pd.isna(z) else float(z)) for c, z in E.set_index("codigo")["alt"].items()}
    out = {}
    for cod, p in cal.get("estaciones", {}).items():
        if not p.get("activa"):
            continue
        h = H[H["codigo"] == cod].dropna(subset=["T"]).merge(W[W["codigo"] == cod].dropna(subset=["T_w"])[["momento", "T_w"]], on="momento")
        h = h.sort_values("momento").tail(1)          # última hora con observación y WRF
        if h.empty:
            continue
        t = h["momento"].iloc[0]
        w = h
        tv = serie_valle(H[H["momento"] == t], alt, cod, p.get("valle", [])).get(t, np.nan)
        D = pd.DataFrame(dict(momento=[t], Tw=[float(w["T_w"].iloc[0])], Tv=[tv]))
        y = float(_predecir(p, D).iloc[0])
        o = float(h["T"].iloc[0])
        z = (o - y) / max(p["sigma"], 0.5)
        out[cod] = dict(hora=str(t), T=round(o, 1), virtual=round(y, 1), z=round(z, 1), sigma=p["sigma"], mae=p["mae"],
                        con_valle=bool(pd.notna(tv) and p.get("coef_c")),
                        msg=f"vecina virtual {y:.1f} °C ({'WRF+valle' if pd.notna(tv) and p.get('coef_c') else 'WRF'}, error medio {p['mae']} °C); observado {o:.1f} °C, z = {z:.1f}")
    return out


# ------------------------------------------------------------------ CLI
def _estaciones(raiz):
    E = pd.read_json(Path(raiz) / "estaciones.json", dtype={"codigo": str})
    E["codigo"] = E["codigo"].astype(str)
    return E


def main():
    import pruebas as P
    from correr import leer_clusters
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", required=True)
    ap.add_argument("--salida", default=None, help="por defecto <datos>/vecina_virtual.json")
    ap.add_argument("--desde", default=None, help="por defecto, los últimos 60 días (sin pasar del 8-11-2026, inicio del archivo)")
    ap.add_argument("--hasta", default=None)
    ap.add_argument("--csv", default=None)
    a = ap.parse_args()
    E = _estaciones(a.datos)
    V = P.vecinas_de(E, clusters=leer_clusters(Path(__file__).parent / "clusters.csv"))
    hasta = pd.Timestamp(a.hasta) if a.hasta else pd.Timestamp.now('UTC').tz_localize(None)
    desde = pd.Timestamp(a.desde) if a.desde else max(hasta - pd.Timedelta(days=60), pd.Timestamp("2026-11-08"))
    R = calibrar(a.datos, E, V, desde, hasta)
    Path(a.salida or Path(a.datos) / "vecina_virtual.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str))
    filas = [dict(codigo=c, nombre=r["nombre"], alt=r["alt"], vecinas=r["vecinas_reales"], dias=r.get("dias_sanos"),
                  mae=r.get("mae"), p95=r.get("p95"), valle=r.get("frac_valle"), activa="sí" if r["activa"] else "no",
                  motivo=r.get("motivo", "")) for c, r in R["estaciones"].items()]
    T = pd.DataFrame(filas).sort_values(["activa", "mae"], ascending=[False, True])
    if a.csv:
        T.to_csv(a.csv, index=False)
    print(T.to_string(index=False))
    print(f"\n{(T['activa'] == 'sí').sum()} de {len(T)} aisladas quedan con vecina virtual")


if __name__ == "__main__":
    main()
