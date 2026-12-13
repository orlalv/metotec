"""Validación por estación: esconde días observados, los estima con el método y compara con el valor real.

Uso:  python qc/relleno/validar.py <carpeta> <coordenadas.json> <salida.csv> [desde] [n_dias] [objetivos.json]
"""
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, __file__.rsplit("/", 1)[0] + "/..")
from relleno.motor import Red, RANGO


def validar(red, n=300, semilla=1, objetivos=None, **kw):
    rng = np.random.default_rng(semilla); filas = []
    for v in RANGO:
        for s, ident in enumerate(red.ids):
            if objetivos is not None and ident not in objetivos:
                continue
            ok = np.where(~np.isnan(red.X[v][s]))[0]
            nb = red.vecinas(v, s)
            f = dict(id=ident, nombre=red.meta[ident]["nombre"], red=red.meta[ident]["red"], variable=v, dias_con_dato=len(ok),
                     vecinas=len(nb), vecinas_r90=int((red.R[v][s, nb] >= 0.9).sum()) if len(nb) else 0,
                     vecinas_r80=int((red.R[v][s, nb] >= 0.8).sum()) if len(nb) else 0)
            if len(ok) >= 365:
                muestra = rng.choice(ok, min(n, len(ok)), replace=False)
                ex = np.zeros(red.nd, bool); ex[muestra] = True
                por = {}
                for d in muestra:
                    r = red.estimar(v, ident, str(red.fechas[d]), excl=ex, clave=("val", s), **kw)
                    if r:
                        o = red.X[v][s, d]
                        por.setdefault(r["nivel"], []).append((r["valor"] - o, r["rango80"][0] <= o <= r["rango80"][1], r["rango95"][0] <= o <= r["rango95"][1]))
                for nv, L in sorted(por.items()):
                    e = np.array([x[0] for x in L]); a = np.abs(e)
                    filas.append(dict(f, nivel=nv, n_val=len(e), mae=round(float(a.mean()), 2), rmse=round(float(np.sqrt(np.mean(e ** 2))), 2),
                                      p95=round(float(np.percentile(a, 95)), 2), dentro_1c=round(float((a <= 1).mean() * 100)), sesgo=round(float(e.mean()), 2),
                                      cobertura80=round(np.mean([x[1] for x in L]) * 100), cobertura95=round(np.mean([x[2] for x in L]) * 100)))
                if por:
                    continue
            filas.append(f)
    return pd.DataFrame(filas)


if __name__ == "__main__":
    carpeta, coord, salida = sys.argv[1:4]
    desde = sys.argv[4] if len(sys.argv) > 4 else "2020-01-01"
    n = int(sys.argv[5]) if len(sys.argv) > 5 else 300
    red = Red(carpeta, coord, desde=desde, hasta=None)
    import json
    obj = set(json.load(open(sys.argv[6]))) if len(sys.argv) > 6 else None
    df = validar(red, n=n, objetivos=obj)
    df.to_csv(salida, index=False)
    print(len(df), "filas;", df["mae"].notna().sum(), "con validación")
