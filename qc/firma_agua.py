"""Firma del agua en el pluviómetro (nivel 7 · SICCAP) — análisis fuera de línea, sin alertas.

Lee la lluvia de 15 min bajada por qc/firma_agua_descarga.py (datos/firma_agua/{cod}/{AAAA-MM}.csv.gz), la separa en eventos,
mide su forma y los clasifica en «real» (vecinas, IMERG o GOES con lluvia o nube fría) o «sin respaldo».

Lluvia de 15 min: la DMC no entrega el minuto histórico; cada registro de 15 min trae el acumulado de 6 h (reinicia a las 00, 06,
12 y 18 UTC, el valor de la hora en punto cierra el bloque anterior) y una MUESTRA del último minuto (aguaCaidaDelMinuto).
  inc(t) = rr6(t) − rr6(t−15)  dentro del bloque; = rr6(t) en el primer paso del bloque.
La muestra del minuto se usa solo como cota inferior de la intensidad de 1 min (se ve 1 de cada 15 minutos).

Uso: python qc/firma_agua.py <carpeta datos> <salida>"""
import glob, json, math, sys
from pathlib import Path
import numpy as np, pandas as pd

SECO_H = 2.0          # horas secas que separan dos eventos
MM_MIN = 0.2          # un evento debe sumar al menos esto
VEC_KM = 60
VEC_MM = 0.5          # lluvia de la vecina en la ventana del evento (±1 h)
IMERG_MM = 0.5
GOES_K = 250.0        # tope de nube más frío que esto (≈ −23 °C) = nube capaz de llover


def serie(raiz, cod):
    fs = sorted(glob.glob(f"{raiz}/firma_agua/{cod}/*.csv.gz"))
    if not fs:
        return None
    D = pd.concat([pd.read_csv(f, sep=";", parse_dates=["momento"]) for f in fs]).drop_duplicates("momento").set_index("momento").sort_index()
    if D.empty:
        return None
    ix = pd.date_range(D.index.min().floor("15min"), D.index.max(), freq="15min")
    D = D.reindex(ix)
    r6 = D["aguaCaida6Horas"]
    blo = ((ix - pd.Timedelta(minutes=1)).floor("6h"))
    prev = r6.shift(1)
    mismo = pd.Series(blo, index=ix) == pd.Series(blo, index=ix).shift(1)
    inc = np.where(mismo, r6 - prev, r6)
    inc = pd.Series(inc, index=ix)
    inc[(inc < 0) & (inc > -0.05)] = 0
    inc[inc < 0] = np.nan                       # reinicio fuera de hora o dato dañado
    return pd.DataFrame({"mm": inc.round(1), "m1": D["aguaCaidaDelMinuto"]})


def eventos(S):
    s = S["mm"].fillna(0)
    llu = s[s > 0]
    if llu.empty:
        return []
    grupos, ini, fin = [], llu.index[0], llu.index[0]
    for t in llu.index[1:]:
        if (t - fin) > pd.Timedelta(hours=SECO_H):
            grupos.append((ini, fin)); ini = t
        fin = t
    grupos.append((ini, fin))
    out = []
    for a, b in grupos:
        w = s[a:b]
        tot = float(w.sum())
        if tot < MM_MIN:
            continue
        n = len(w)
        mx = float(w.max())
        h1 = float(w.rolling(4, min_periods=1).sum().max())
        m1 = S["m1"][a:b].max()
        pre = s[a - pd.Timedelta(hours=1):a - pd.Timedelta(minutes=15)].sum()
        out.append(dict(ini=a - pd.Timedelta(minutes=15), fin=b, dur_h=n / 4, total=round(tot, 1), max15=mx, max1h=round(h1, 1),
                        m1_muestra=None if pd.isna(m1) else float(m1),
                        arranque=float(w.iloc[0]), final=float(w.iloc[-1]),
                        concentr=round(mx / tot, 3),                     # fracción del total en el peor cuarto de hora
                        ab_ini=round(float(w.iloc[0]) / mx, 2), ab_fin=round(float(w.iloc[-1]) / mx, 2),
                        relleno=round(float((w > 0).mean()), 2)))
    return out


def cargar_ext(raiz):
    im, go = {}, {}
    for f in glob.glob(f"{raiz}/imerg/2025/*/*.json"):
        d = Path(f).parts[-2:]
        for h, v in json.load(open(f))["pasos"].items():
            t = pd.Timestamp(f"2025-{d[0]}-{d[1][:2]} {h}")
            for c, x in v.items():
                im[(c, t)] = x
    for f in glob.glob(f"{raiz}/goes_pt/2025/*/*.json"):
        d = Path(f).parts[-2:]
        for h, v in json.load(open(f))["pasos"].items():
            t = pd.Timestamp(f"2025-{d[0]}-{d[1][:2]} {h}")
            for c, x in v.items():
                go[(c, t)] = x
    im_dias = {pd.Timestamp(f"2025-{Path(f).parts[-2]}-{Path(f).parts[-1][:2]}") for f in glob.glob(f"{raiz}/imerg/2025/*/*.json")}
    go_cods = {c for c, _ in go}
    return im, im_dias, go, go_cods


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    return 6371 * 2 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))


def respaldo(cod, e, SER, VEC, ext):
    im, im_dias, go, go_cods = ext
    a, b = e["ini"] - pd.Timedelta(hours=1), e["fin"] + pd.Timedelta(hours=1)
    r = dict(vec_n=0, vec_lluvia=0, vec_max=0.0, imerg=None, goes=None)
    i1h = []
    for v in VEC.get(cod, []):
        S = SER.get(v)
        if S is None:
            continue
        w = S["mm"][a:b]
        if w.notna().mean() < 0.7 if len(w) else True:
            continue
        # una vecina posiblemente tapada no sirve como «seca»: en 30 días debe sumar ≥ 30 % de la vecina más lluviosa (sin contar la estación evaluada)
        a30 = e["ini"] - pd.Timedelta(days=30)
        otras = [float(SER[x]["mm"][a30:e["ini"]].sum()) for x in VEC.get(cod, []) if x != v and SER.get(x) is not None]
        if otras and max(otras) >= 10 and float(S["mm"][a30:e["ini"]].sum()) < 0.3 * max(otras):
            continue
        r["vec_n"] += 1
        x = float(w.sum())
        r["vec_max"] = max(r["vec_max"], x)
        r["vec_lluvia"] += x >= VEC_MM
        i1h.append(float(w.fillna(0).rolling(4, min_periods=1).sum().max()))
    r["vec_max1h_med"] = round(float(np.median(i1h)), 1) if i1h else None
    horas = pd.date_range(a.floor("h"), b.ceil("h"), freq="h")
    if all(h.floor("D") in im_dias for h in horas):
        r["imerg"] = max([im.get((cod, h), 0.0) for h in horas])
    if cod in go_cods:
        tb = [go[(cod, h)] for h in pd.date_range(a.floor("3h"), b.ceil("3h"), freq="3h") if (cod, h) in go]
        if tb:
            r["goes"] = min(tb)
    sat = [(r["imerg"] or 0) >= IMERG_MM, (r["goes"] or 999) < GOES_K]
    r["n_pruebas"] = int(r["vec_lluvia"] > 0) + int(sum(sat))
    # igual que qc/pluviometros.py: con ≥ 2 vecinas con dato, mandan las vecinas; satélite e IMERG solos valen solo sin vecinas
    if r["vec_lluvia"] > 0:
        r["clase"] = "real"
    elif r["vec_n"] >= 2:
        r["clase"] = "sin respaldo"
    elif any(sat):
        r["clase"] = "real"
    elif r["imerg"] is not None or r["goes"] is not None:
        r["clase"] = "sin respaldo"
    else:
        r["clase"] = "no evaluable"
    # déficit previo: lluvia de las vecinas (mediana) menos la de la estación en las 72 h antes del evento
    a0 = e["ini"] - pd.Timedelta(hours=72)
    propia = float(SER[cod]["mm"][a0:e["ini"]].sum())
    vv = [float(SER[v]["mm"][a0:e["ini"]].sum()) for v in VEC.get(cod, []) if SER.get(v) is not None and SER[v]["mm"][a0:e["ini"]].notna().mean() >= 0.7]
    r["propia_72h"] = round(propia, 1)
    r["vec_72h"] = round(float(np.median(vv)), 1) if vv else None
    a2 = e["ini"] - pd.Timedelta(days=45)
    v45 = [float(SER[v]["mm"][a2:e["ini"]].sum()) for v in VEC.get(cod, []) if SER.get(v) is not None and SER[v]["mm"][a2:e["ini"]].notna().mean() >= 0.7]
    r["propia_45d"] = round(float(SER[cod]["mm"][a2:e["ini"]].sum()), 1)
    r["vec_45d"] = round(float(np.median(v45)), 1) if v45 else None
    # déficit largo: 30 días (una obstrucción puede durar semanas antes de liberar el agua)
    a1 = e["ini"] - pd.Timedelta(days=30)
    v30 = [float(SER[v]["mm"][a1:e["ini"]].sum()) for v in VEC.get(cod, []) if SER.get(v) is not None and SER[v]["mm"][a1:e["ini"]].notna().mean() >= 0.7]
    r["propia_30d"] = round(float(SER[cod]["mm"][a1:e["ini"]].sum()), 1)
    r["vec_30d"] = round(float(np.median(v30)), 1) if v30 else None
    return r


# ---------------------------------------------------------------- reglas propuestas (nivel 7, firma del agua)
AGUA_MAX15 = 12.0     # mm en 15 min: sobre todo lo observado en lluvia real 2025 (máx. 10,4 mm, Pto. Montt 2-mar); «agua imposible»
PULSO_MAX15 = 2.0     # mm en 15 min para llamar «pulso» a un evento
PULSO_CONC = 0.4      # fracción del total en el peor cuarto de hora
PULSO_DUR = 3.0       # h
DESC_DIAS, DESC_DEF, DESC_RAZON = 45, 30.0, 0.35
TECHO_RAZON, TECHO_VEC1H, TECHO_DUR = 0.3, 2.0, 6.0


def reglas(E):
    E = E.copy()
    pulso = (E.max15 >= PULSO_MAX15) & (E.concentr >= PULSO_CONC)
    seco = E.clase == "sin respaldo"
    razon45 = E.propia_45d / E.vec_45d.where(E.vec_45d > 0)
    E["F_AGUA_IMPOSIBLE"] = (E.max15 >= AGUA_MAX15) & ~((E.vec_max1h_med.fillna(0) >= 0.5 * E.max1h))
    E["F_AGUA_SIN_LLUVIA"] = seco & pulso & (E.dur_h <= PULSO_DUR)
    E["F_DESCARGA"] = pulso & ((E.vec_45d - E.propia_45d) >= DESC_DEF) & (razon45 <= DESC_RAZON)
    E["F_TECHO"] = (E.clase == "real") & (E.vec_max1h_med >= TECHO_VEC1H) & (E.max1h <= TECHO_RAZON * E.vec_max1h_med) & (E.dur_h >= TECHO_DUR)
    return E


def main():
    raiz, sal = sys.argv[1], Path(sys.argv[2])
    sal.mkdir(parents=True, exist_ok=True)
    est = {e["codigo"]: (e["lat"], e["lon"]) for e in json.load(open(f"{raiz}/estaciones.json")) if e.get("lat")}
    cods = sorted(Path(p).name for p in glob.glob(f"{raiz}/firma_agua/[0-9]*"))
    SER = {c: serie(raiz, c) for c in cods}
    VEC = {c: [v for v in cods if v != c and c in est and v in est and km(est[c], est[v]) <= VEC_KM] for c in cods}
    ext = cargar_ext(raiz)
    filas = []
    for c in cods:
        if SER[c] is None or c == "340125":
            continue
        for e in eventos(SER[c]):
            if e["ini"].year != 2025:
                continue
            filas.append(dict(cod=c, **e, **respaldo(c, e, SER, VEC, ext)))
    E = reglas(pd.DataFrame(filas))
    E.to_csv(sal / "eventos.csv", index=False)
    print(len(E), E["clase"].value_counts().to_dict())
    return E, SER


if __name__ == "__main__":
    main()
