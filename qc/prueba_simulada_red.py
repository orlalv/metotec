"""«Probar la prueba» con la RED: errores inyectados en una estación y detectados contra sus vecinas, su σ y los modelos.

Aims: medir desde qué tamaño detectan los controles espaciales (ZC01–ZC05 vecinas, ZK01 desviación σ, ZC08 dirección,
  ZC10 deriva lenta) y contra modelo (ZM01–ZM05, Open-Meteo) un sesgo, una deriva, un factor de viento o una veleta girada,
  errores que las pruebas de una sola estación no ven (ver prueba_simulada.py).
Data: horario real de la red (minutario METOTEC → P.horario) y modelo por hora (datos/ob). Se aprende la σ de cada
  estación con los primeros días; se ensaya en los siguientes. Un error por ensayo, en UNA estación; las vecinas quedan sanas.
Estimand: ¿aparece la regla esperada en la variable inyectada?
Methods: superauto._comparar_est (como corre en vivo), σ y deriva con las mismas constantes de superauto.
Performance: tasa de detección por tamaño (IC de Wilson) y falsas alarmas en ensayos sin error.
Uso: python qc/prueba_simulada_red.py --datos datos --aprende 2026-11-10:2026-11-16 --ensayo 2026-11-17:2026-11-26 --n 1000"""
import argparse, json, math, random, sys
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import pruebas as P
import superauto as SA

VARS = ["T", "Td", "HR", "P_mar", "ff10"]
ESPACIAL = {"T": "ZC01", "Td": "ZC02", "HR": "ZC03", "P_mar": "ZC04", "ff10": "ZC05"}
MODELO = {"T": "ZM01", "Td": "ZM02", "HR": "ZM03", "P_mar": "ZM04", "ff10": "ZM05"}


def wilson(k, n, z=1.96):
    if not n:
        return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round(100 * (c - r) / d, 1), round(100 * (c + r) / d, 1))


def cargar(raiz, d0, d1):
    A, O = [], []
    for d in pd.date_range(d0, d1):
        for h in range(24):
            f = Path(raiz) / f"ema/{d:%Y/%m/%d}/{h:02d}.csv.gz"
            if f.exists():
                try:
                    A.append(pd.read_csv(f, dtype={"codigo": str}))
                except Exception:
                    pass
        f = Path(raiz) / f"ob/{d:%Y/%m/%d}.csv.gz"
        if f.exists():
            O.append(pd.read_csv(f, dtype={"codigo": str}, parse_dates=["momento"]))
    A = pd.concat(A, ignore_index=True); A["momento"] = pd.to_datetime(A["momento"])
    H = P.horario(A.drop_duplicates(["codigo", "momento"]))
    H = H[H["momento"] == H["momento"].dt.floor("h")]
    O = pd.concat(O, ignore_index=True) if O else pd.DataFrame()
    M = O[["codigo", "momento"] + [c for c in O.columns if c.endswith("_om")]].rename(columns=lambda c: c[:-3] if c.endswith("_om") else c) if len(O) else None
    return H, M


def aprender_sigma(H, E, V, alt):
    """Media y σ de la diferencia contra la mediana de las vecinas, por estación y variable (como datos/sigma/estado.json)."""
    st = {}
    piv = {v: H.pivot_table(index="momento", columns="codigo", values=v, aggfunc="last") for v in VARS if v in H}
    for v, (nom, un, corr, piso) in SA.SIX_VARS.items():
        X = piv.get(v)
        if X is None:
            continue
        for cod in X.columns:
            vs = [c for c in V.get(cod, []) if c in X.columns]
            if len(vs) < 3:
                continue
            R = X[vs].add(pd.Series({c: 0.0065 * ((alt.get(c) or 0) - (alt.get(cod) or 0)) if corr else 0 for c in vs}), axis=1)
            ok = R.notna().sum(axis=1) >= 3
            d = (X[cod] - R.median(axis=1))[ok].dropna()
            if len(d) >= SA.SIX_MIN_N:
                st[(cod, v)] = (float(d.mean()), max(float(d.std()), piso))
    return st


def sigma_det(Hw, cod, v, V, alt, st):
    """ZK01: las 2 últimas horas a ≥ 3,5σ con el mismo signo."""
    if (cod, v) not in st:
        return False
    m, sd = st[(cod, v)]; corr = SA.SIX_VARS[v][2]
    X = Hw.pivot_table(index="momento", columns="codigo", values=v, aggfunc="last").sort_index().tail(2)
    if cod not in X or len(X) < 2:
        return False
    vs = [c for c in V.get(cod, []) if c in X.columns]
    zs = []
    for t, f in X.iterrows():
        ref = [f[c] + (0.0065 * ((alt.get(c) or 0) - (alt.get(cod) or 0)) if corr else 0) for c in vs if not pd.isna(f[c])]
        if len(ref) < 3 or pd.isna(f[cod]):
            return False
        zs.append((f[cod] - np.median(ref) - m) / sd)
    return all(abs(z) >= SA.SIX_SOSP for z in zs) and np.sign(zs[0]) == np.sign(zs[1])


def direccion_det(Hw, cod, V):
    """ZC08 con la misma lógica de superauto._espaciales_extra (4 h, 3 con > 90°, viento ≥ 5 kt)."""
    if "dd10" not in Hw:
        return False
    D = Hw.pivot_table(index="momento", columns="codigo", values="dd10", aggfunc="last").sort_index().tail(4)
    F = Hw.pivot_table(index="momento", columns="codigo", values="ff10", aggfunc="last").sort_index().tail(4)
    if cod not in D or cod not in F:
        return False
    vs = [c for c in V.get(cod, []) if c in D and c in F]
    dif = []
    for t in D.index:
        d0, f0 = D.at[t, cod], F.at[t, cod]
        ref = [D.at[t, c] for c in vs if F.at[t, c] >= SA.DD_MIN_FF and not pd.isna(D.at[t, c])]
        if pd.isna(d0) or pd.isna(f0) or f0 < SA.DD_MIN_FF or len(ref) < 3:
            continue
        dif.append(SA._dif_ang(d0, SA._media_ang(ref)))
    return len(dif) >= 3 and sum(x > SA.DD_TOL for x in dif) >= 3


def deriva_det(Hd, cod, v, V, alt, fin):
    """ZC10 con la media diaria (tmed / pmar) de los DERIVA_DIAS días previos a `fin`."""
    corr = v == "T"
    dias = [fin.normalize() - pd.Timedelta(days=k) for k in range(SA.DERIVA_DIAS, 0, -1)]
    X = Hd.pivot_table(index="dia", columns="codigo", values=v, aggfunc="mean")
    if cod not in X or not all(d in X.index for d in dias):
        return False
    vs = [c for c in V.get(cod, []) if c in X.columns]
    serie = []
    for d in dias:
        ref = [X.at[d, c] + (0.0065 * ((alt.get(c) or 0) - (alt.get(cod) or 0)) if corr else 0) for c in vs if not pd.isna(X.at[d, c])]
        if pd.isna(X.at[d, cod]) or len(ref) < 3:
            return False
        serie.append(X.at[d, cod] - float(np.median(ref)))
    a = np.abs(serie)
    return bool(a[-1] >= SA.DERIVA_FIN and a[0] < a[-1] / 3 and all(a[i + 1] >= a[i] - 0.3 for i in range(len(a) - 1)) and np.sign(serie[-1]) == np.sign(serie[-2]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", default="datos"); ap.add_argument("--aprende", default="2026-11-10:2026-11-16")
    ap.add_argument("--ensayo", default="2026-11-17:2026-11-26"); ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--salida", default="datos/simulacion")
    ap.add_argument("--parte", type=int, default=0); ap.add_argument("--partes", type=int, default=1)
    ap.add_argument("--sufijo", default="")
    a = ap.parse_args()
    random.seed(11); np.random.seed(11)
    E = pd.read_json(Path(a.datos) / "estaciones.json", dtype={"codigo": str}); E["codigo"] = E["codigo"].astype(str)
    V = P.vecinas_de(E); alt = {c: (None if pd.isna(z) else float(z)) for c, z in E.set_index("codigo")["alt"].items()}
    a0, a1 = a.aprende.split(":"); e0, e1 = a.ensayo.split(":")
    Ha, _ = cargar(a.datos, a0, a1)
    st = aprender_sigma(Ha, E, V, alt)
    H, M = cargar(a.datos, (pd.Timestamp(e0) - pd.Timedelta(days=SA.DERIVA_DIAS)).strftime("%Y-%m-%d"), e1)
    print("horas", len(H), "estaciones", H.codigo.nunique(), "σ aprendidas", len(st), "modelo", 0 if M is None else len(M), flush=True)
    H["dia"] = H["momento"].dt.normalize()
    piv = H.pivot_table(index="momento", columns="codigo", values="T", aggfunc="last")
    horas_ens = [t for t in piv.index if pd.Timestamp(e0) <= t <= pd.Timestamp(e1) + pd.Timedelta(hours=23)]
    cand = [c for c in piv.columns if len([x for x in V.get(c, []) if x in piv.columns]) >= 3]

    def ventana(cod, t, horas=8):
        vs = [cod] + [c for c in V.get(cod, []) if c in piv.columns]
        return H[H.codigo.isin(vs) & (H.momento > t - pd.Timedelta(hours=horas)) & (H.momento <= t)].copy()

    def detectar(Hw, cod, t, Mw, Hd=None):
        res = set()
        Hp = Hw.drop(columns=["dia"], errors="ignore").drop_duplicates(["codigo", "momento"]).pivot(index="momento", columns="codigo")
        horas = sorted(Hw.loc[Hw.codigo == cod, "momento"].unique())[-4:]
        try:
            for h in SA._comparar_est(cod, Hp, alt, V, Mw, (), horas):
                res.add(h["regla"])
        except Exception as ex:
            print("comparar", cod, ex)
        for v in VARS:
            if sigma_det(Hw, cod, v, V, alt, st):
                res.add("ZK01:" + v)
        if direccion_det(Hw, cod, V):
            res.add("ZC08")
        if Hd is not None:
            for v in ("T", "P_mar"):
                if deriva_det(Hd, cod, v, V, alt, t):
                    res.add("ZC10:" + v)
        return res

    def ensayo():
        while True:
            cod = random.choice(cand); t = random.choice(horas_ens)
            Hw = ventana(cod, t)
            if (Hw.codigo == cod).sum() >= 6:
                Mw = M[(M.codigo == cod) & M.momento.isin(Hw.momento.unique())] if M is not None else None
                return cod, t, Hw, Mw

    # errores: (nombre, variable, tamaños, reglas que deberían verlo, función)
    def sesgo(Hw, cod, v, x, t):
        k = (Hw.codigo == cod) & (Hw.momento > t - pd.Timedelta(hours=6)); Hw.loc[k, v] += x
        if v == "Td" and "HR" in Hw:
            Hw.loc[k, "HR"] = P.hr_magnus(Hw.loc[k, "T"], Hw.loc[k, "Td"]).clip(upper=100)
    def factor(Hw, cod, v, x, t):
        k = (Hw.codigo == cod) & (Hw.momento > t - pd.Timedelta(hours=6)); Hw.loc[k, v] *= x
    def girar(Hw, cod, v, x, t):
        k = (Hw.codigo == cod) & (Hw.momento > t - pd.Timedelta(hours=6)); Hw.loc[k, "dd10"] = (Hw.loc[k, "dd10"] + x) % 360
    ERR = [
        ("sesgo", "T", [0.5, 1, 2, 3, 4, 6], sesgo), ("sesgo", "Td", [1, 2, 4, 6, 8], sesgo), ("sesgo", "HR", [5, 10, 15, 20, 30], sesgo),
        ("sesgo", "P_mar", [0.5, 1, 1.5, 2, 3, 5], sesgo), ("factor", "ff10", [1.2, 1.5, 2, 3], factor), ("giro de la veleta", "dd10", [45, 90, 135, 180], girar)]
    filas, fa, nfa, det_fa = [], {}, 0, []
    # falsas alarmas (sin error): solo en la parte 0; cada alerta queda con su detalle para revisar si era un error real
    if a.parte == 0:
        for _ in range(a.n):
            cod, t, Hw, Mw = ensayo(); nfa += 1
            for r in detectar(Hw, cod, t, Mw):
                fa[r] = fa.get(r, 0) + 1
                var = r.split(":")[1] if ":" in r else {"ZC01": "T", "ZC02": "Td", "ZC03": "HR", "ZC04": "P_mar", "ZC05": "ff10", "ZM01": "T", "ZM02": "Td", "ZM03": "HR", "ZM04": "P_mar", "ZM05": "ff10", "ZC08": "dd10"}.get(r)
                fila = dict(codigo=cod, momento=t, regla=r, var=var)
                if var and var in Hw:
                    yo = Hw[(Hw.codigo == cod) & (Hw.momento == Hw.momento.max())][var]
                    vec = Hw[(Hw.codigo != cod) & (Hw.momento == Hw.momento.max())][var]
                    fila.update(valor=None if yo.empty else float(yo.iloc[-1]), mediana_vecinas=None if vec.empty else float(vec.median()), n_vecinas=int(vec.notna().sum()))
                det_fa.append(fila)
        print("falsas alarmas en", nfa, "ensayos:", fa, flush=True)
    casos = [(nom, v, x, f) for nom, v, tams, f in ERR for x in tams]
    for i, (nom, v, x, f) in enumerate(casos):
        if i % a.partes != a.parte:
            continue
        if True:
            cuenta = {"vecinas": 0, "sigma": 0, "modelo": 0, "direccion": 0, "cualquiera": 0}; n = 0
            for _ in range(a.n):
                cod, t, Hw, Mw = ensayo()
                base = detectar(Hw.copy(), cod, t, Mw)
                W = Hw.copy(); f(W, cod, v, x, t)
                nuevas = detectar(W, cod, t, Mw) - base
                n += 1
                vec = v in ESPACIAL and ESPACIAL[v] in nuevas
                sig = ("ZK01:" + v) in nuevas
                mod = v in MODELO and MODELO[v] in nuevas
                dire = v == "dd10" and "ZC08" in nuevas
                cuenta["vecinas"] += vec; cuenta["sigma"] += sig; cuenta["modelo"] += mod; cuenta["direccion"] += dire
                cuenta["cualquiera"] += vec or sig or mod or dire
            fila = dict(error=nom, var=v, tamano=x, ensayos=n)
            for k, c in cuenta.items():
                fila[f"POD_{k}"] = round(100 * c / n, 1)
            lo, hi = wilson(cuenta["cualquiera"], n); fila["IC95_bajo"], fila["IC95_alto"] = lo, hi
            filas.append(fila); print(fila, flush=True)
    # deriva lenta: crece por día durante DERIVA_DIAS días (solo cuenta ZC10)
    Hd0 = H.copy()
    for v, tasas in ((() if a.parte != a.partes - 1 else (("T", [0.1, 0.2, 0.35, 0.5, 0.8]), ("P_mar", [0.1, 0.2, 0.35, 0.5, 0.8])))):
        pass
    for v, tasas in ((("T", [0.1, 0.2, 0.35, 0.5, 0.8]), ("P_mar", [0.1, 0.2, 0.35, 0.5, 0.8])) if a.parte == a.partes - 1 else ()):
        for x in tasas:
            k = n = 0
            for _ in range(max(200, a.n // 5)):
                cod = random.choice(cand); fin = random.choice([d for d in pd.date_range(e0, e1)])
                Hd = Hd0[Hd0.codigo.isin([cod] + V.get(cod, []))].copy()
                base = deriva_det(Hd, cod, v, V, alt, fin)
                m = Hd.codigo == cod
                dias = (fin.normalize() - Hd.loc[m, "dia"]).dt.days
                Hd.loc[m, v] += np.where((dias >= 1) & (dias <= SA.DERIVA_DIAS), x * (SA.DERIVA_DIAS - dias + 1), 0)
                n += 1; k += (deriva_det(Hd, cod, v, V, alt, fin) and not base)
            lo, hi = wilson(k, n)
            filas.append(dict(error="deriva lenta (por día)", var=v, tamano=x, ensayos=n, POD_deriva=round(100 * k / n, 1), POD_cualquiera=round(100 * k / n, 1), IC95_bajo=lo, IC95_alto=hi))
            print(filas[-1], flush=True)
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    sf = a.sufijo
    pd.DataFrame(filas).to_csv(out / f"red_deteccion{sf}.csv", index=False)
    if a.parte == 0:
        pd.DataFrame([dict(regla=r, alertas=c, ensayos=nfa, por_100=round(100 * c / nfa, 2)) for r, c in sorted(fa.items())]).to_csv(out / f"red_falsas_alarmas{sf}.csv", index=False)
        pd.DataFrame(det_fa).to_csv(out / f"red_fa_detalle{sf}.csv", index=False)
    (out / f"red_resumen{sf}.json").write_text(json.dumps(dict(aprende=a.aprende, ensayo=a.ensayo, n=a.n, sigma_aprendidas=len(st), semilla=11), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
