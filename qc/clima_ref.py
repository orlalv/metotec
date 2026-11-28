"""Climatología de referencia DMC para control de calidad (CR-DMC), versión preliminar.

Base para los controles diario, mensual y anual y para la pasada histórica. No es una normal OMM (30 años):
es una climatología de referencia de 15 años, 2011–2025, con datos limpios.

Fuente: SACLIM horaria (rama datos, saclim/<cod>/<año>/); si la estación no tiene, EMA cada 15 min (ema15/).
Limpieza: igual que series_normal (se quitan hallazgos nivel 2, PEGADO, SALTO, PICO de series_h.revisar_estacion; HR = 0).

Criterios:
- Horaria (Ts, Td, HR, QFE, QFF, ff) por mes y hora UTC: un año cuenta si tiene ≥ 15 datos en ese mes y hora;
  la celda vale si hay ≥ 8 años (MIN_AÑOS). Estadísticos: mediana, p01, p05, p95, p99, media, sd, sd robusta (RIC/1,349), n, años.
- Diaria por mes: TxPM (máxima) y TnAM (mínima) de SACLIM; lluvia diaria = suma de RRR6 del día UTC con 4 registros.
  Un año cuenta si tiene ≥ 20 días en el mes. Lluvia: fracción de días ≥ 0,1 mm, p50/p90/p99 de días con lluvia, máximo.
- Mensual: media mensual de Ts (meses con ≥ 20 días con ≥ 18 h) → media y sd entre años (base de anomalías).

Salida: <raiz>/clima_ref/2011-2025/<cod>.json, resumen.csv y LEEME.md.
Uso: python qc/clima_ref.py RAIZ_DATOS [--desde 2011 --hasta 2025] [--cods …]
"""
import argparse, json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import series_h, series_paso2
from series_normal import limpiar

VERSION = "CR-DMC 0.1"
VARS = ["Ts", "Td", "HR", "QFE", "QFF", "ff"]
MIN_AÑOS, MIN_H, MIN_D = 8, 15, 20


def r(x, d=2):
    return None if x is None or not np.isfinite(x) else round(float(x), d)


def stats(s, años):
    q = s.quantile([.01, .05, .25, .5, .75, .95, .99]).values
    return dict(med=r(q[3]), p01=r(q[0]), p05=r(q[1]), p95=r(q[5]), p99=r(q[6]), media=r(s.mean()), sd=r(s.std(ddof=1)),
                sdr=r((q[4] - q[2]) / 1.349), n=int(len(s)), años=int(años))


def horaria(x):
    x = x.dropna()
    out = {}
    if x.empty:
        return out
    df = pd.DataFrame({"v": x.values, "a": x.index.year, "m": x.index.month, "h": x.index.hour})
    cnt = df.groupby(["m", "h", "a"]).size()
    ok = cnt[cnt >= MIN_H].reset_index()[["m", "h", "a"]]
    df = df.merge(ok, on=["m", "h", "a"])
    for (m, h), g in df.groupby(["m", "h"]):
        na = g["a"].nunique()
        if na >= MIN_AÑOS:
            out.setdefault(str(m), {})[str(h)] = stats(g["v"], na)
    return out


def diaria(x, lluvia=False):
    x = x.dropna()
    out = {}
    if x.empty:
        return out
    df = pd.DataFrame({"v": x.values, "a": x.index.year, "m": x.index.month})
    cnt = df.groupby(["m", "a"]).size()
    ok = cnt[cnt >= MIN_D].reset_index()[["m", "a"]]
    df = df.merge(ok, on=["m", "a"])
    for m, g in df.groupby("m"):
        na = g["a"].nunique()
        if na < MIN_AÑOS:
            continue
        if lluvia:
            w = g["v"][g["v"] >= 0.1]
            out[str(m)] = dict(frac_lluvia=r(len(w) / len(g), 3), p50=r(w.median()) if len(w) else 0, p90=r(w.quantile(.9)) if len(w) else 0,
                               p99=r(w.quantile(.99)) if len(w) else 0, max=r(g["v"].max()), n=int(len(g)), años=int(na))
        else:
            out[str(m)] = stats(g["v"], na)
    return out


def mensual_ts(ts):
    ts = ts.dropna()
    if ts.empty:
        return {}
    d = ts.groupby(ts.index.floor("D")).agg(["mean", "size"])
    d = d[d["size"] >= 18]["mean"]
    g = d.groupby([d.index.year, d.index.month]).agg(["mean", "size"])
    g = g[g["size"] >= MIN_D]["mean"]
    out = {}
    for m in range(1, 13):
        v = g[g.index.get_level_values(1) == m]
        if len(v) >= MIN_AÑOS:
            out[str(m)] = dict(media=r(v.mean()), sd=r(v.std(ddof=1)), años=int(len(v)))
    return out


def estacion(raiz, c, fuente, desde, hasta):
    S, E = series_h.serie(raiz, c) if fuente == "saclim" else series_paso2.serie_ema15(raiz, c)
    if S.empty:
        return None
    S = S[(S.index.year >= desde) & (S.index.year <= hasta)]
    if S.empty:
        return None
    if len(E):
        E = E[(E.index.year >= desde) & (E.index.year <= hasta)]
    hall, _ = series_h.revisar_estacion(c, S, E)
    L, quitados = limpiar(S, hall)
    if "HR" not in L and {"Ts", "Td"} <= set(L):
        L["HR"] = 100 * series_h._es(L["Td"]) / series_h._es(L["Ts"])
    R = dict(codigo=c, version=VERSION, periodo=f"{desde}-{hasta}", fuente=fuente, descartados=quitados,
             criterios=dict(min_años=MIN_AÑOS, min_datos_hora=MIN_H, min_dias_mes=MIN_D), horaria={}, diaria={}, mensual={})
    for v in VARS:
        if v in L:
            t = horaria(L[v])
            if t:
                R["horaria"][v] = t
    if len(E):
        malos = {(pd.Timestamp(h["fecha"]).floor("D"), h["var"]) for h in hall if h["nivel"] == 2 and h["var"] in ("TxPM", "TnAM")}
        for var, nom in (("TxPM", "Tx"), ("TnAM", "Tn")):
            e = E[E["var"] == var]["valor"]
            e = e[[(t, var) not in malos for t in e.index]] if malos else e
            t = diaria(e[~e.index.duplicated()])
            if t:
                R["diaria"][nom] = t
    if "RRR6" in L:
        p = L["RRR6"].dropna()
        p = p[p.index.hour.isin([0, 6, 12, 18])]
        d = p.groupby(p.index.floor("D")).agg(["sum", "size"])
        t = diaria(d[d["size"] == 4]["sum"], lluvia=True)
        if t:
            R["diaria"]["RR"] = t
    if "Ts" in L:
        R["mensual"]["Ts"] = mensual_ts(L["Ts"])
    return R


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raiz")
    ap.add_argument("--desde", type=int, default=2011)
    ap.add_argument("--hasta", type=int, default=2025)
    ap.add_argument("--cods", nargs="*")
    a = ap.parse_args()
    raiz = Path(a.raiz)
    sal = raiz / "clima_ref" / f"{a.desde}-{a.hasta}"
    sal.mkdir(parents=True, exist_ok=True)
    sac = {p.name for p in (raiz / "saclim").iterdir() if p.is_dir() and p.name[0].isdigit()} if (raiz / "saclim").exists() else set()
    ema = {p.name for p in (raiz / "ema15").iterdir() if p.is_dir() and p.name[0].isdigit()} if (raiz / "ema15").exists() else set()
    cods = a.cods or sorted(sac | ema)
    filas = []
    for c in cods:
        t0 = time.time()
        R = None
        for fuente in (["saclim"] if c in sac else []) + (["ema15"] if c in ema else []):
            try:
                R = estacion(raiz, c, fuente, a.desde, a.hasta)
            except Exception as e:
                print(c, fuente, "error", e, flush=True); R = None
            if R and R["horaria"].get("Ts"):
                break
        if not R:
            print(c, "sin datos en el período", flush=True); continue
        (sal / f"{c}.json").write_text(json.dumps(R, separators=(",", ":"), ensure_ascii=False))
        f = dict(codigo=c, fuente=R["fuente"], descartados=R["descartados"])
        for v in VARS:
            f[f"celdas_{v}"] = sum(len(h) for h in R["horaria"].get(v, {}).values())
        for v in ("Tx", "Tn", "RR"):
            f[f"meses_{v}"] = len(R["diaria"].get(v, {}))
        f["meses_Tmensual"] = len(R["mensual"].get("Ts", {}))
        filas.append(f)
        print(f"{c} {R['fuente']}: Ts {f['celdas_Ts']}/288 celdas, Tx {f['meses_Tx']}/12, RR {f['meses_RR']}/12, {R['descartados']} descartados ({time.time() - t0:.0f}s)", flush=True)
    pd.DataFrame(filas).to_csv(sal / "resumen.csv", index=False)
    (sal / "LEEME.md").write_text(f"# {VERSION} · {a.desde}-{a.hasta}\n\n" + __doc__ + f"\nEstaciones: {len(filas)}. Generado {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}.\n")
    print("listo", len(filas))


if __name__ == "__main__":
    main()
