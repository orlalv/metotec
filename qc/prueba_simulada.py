"""«Probar la prueba» (MeteoSwiss / ADEMP): errores inyectados en series reales del minutario de METOTEC.

Aims: medir, por variable y tipo de error, desde qué tamaño lo detectan las pruebas de una estación (rango, saltos,
  pegados, coherencia) y cuántas falsas alarmas dan en datos sin tocar.
Data: ventanas reales de 12 h (archivo datos/ema, dato cada 1–10 min) de toda la red; se inyecta UN error por ensayo.
Estimand: ¿hay alerta en la variable inyectada (y en la prueba esperada) cerca del error?
Methods: qc/pruebas.py tal como corre en vivo.
Performance: tasa de detección (POD) por tamaño, con IC de Wilson 95 %; falsas alarmas por ventana sana.
Uso: python qc/prueba_simulada.py --datos datos --dias 2026-11-10:2026-11-24 --n 400 --salida datos/simulacion"""
import argparse, gzip, io, json, math, random, sys
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import pruebas as P

VARS = ["T", "Td", "HR", "P_est", "ff10"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round(100 * (c - r) / d, 1), round(100 * (c + r) / d, 1))


def cargar(raiz, d0, d1):
    fr = []
    for d in pd.date_range(d0, d1):
        for h in range(24):
            f = Path(raiz) / f"ema/{d:%Y/%m/%d}/{h:02d}.csv.gz"
            if f.exists():
                try:
                    fr.append(pd.read_csv(f, dtype={"codigo": str}))
                except Exception:
                    pass
    D = pd.concat(fr, ignore_index=True)
    D["momento"] = pd.to_datetime(D["momento"])
    return D.drop_duplicates(["codigo", "momento"]).sort_values(["codigo", "momento"])


ALT = {}


def correr(W):
    al = []
    for f in (P.rango, P.saltos, P.pegados):
        try:
            al += f(W)
        except Exception as e:
            print("error", f.__name__, e)
    try:
        c = W["codigo"].iloc[0]
        al += [x for x in P.coherencia(W, pd.DataFrame({"codigo": [c], "alt": [ALT.get(c)]})) if ALT.get(c) is not None or x["var"] != "P_mar"]
    except Exception as e:
        print("error coherencia", e)
    return [a for a in al if a["nivel"] >= 1]


# (nombre, variable, tamaños, prueba(s) que deberían verlo, función que modifica la ventana)
def iny_aislado(W, v, x, i):
    W.loc[W.index[i], v] += x
def iny_escalon(W, v, x, i):
    W.loc[W.index[i:], v] += x
def iny_meseta(W, v, x, i):
    W.loc[W.index[i:i + 12], v] += x
def iny_pegado(W, v, x, i):
    k = W.index[W["momento"] >= W["momento"].max() - pd.Timedelta(hours=x)]
    W.loc[k, v] = W.loc[k[0], v]
def iny_deriva(W, v, x, i):
    t = (W["momento"] - W["momento"].min()).dt.total_seconds() / 3600
    W[v] = W[v] + x * t / 12
def iny_td_mayor(W, v, x, i):
    W.loc[W.index[i], "Td"] = W.loc[W.index[i], "T"] + x
def iny_escala(W, v, x, i):
    W[v] = W[v] * x
def iny_fuera(W, v, x, i):
    W.loc[W.index[i], v] = x

ERRORES = [
    ("valor aislado", "T", [1, 2, 3, 5, 8, 10], {"salto"}, iny_aislado),
    ("valor aislado", "Td", [1, 2, 4, 6, 10], {"salto"}, iny_aislado),
    ("valor aislado", "HR", [5, 10, 20, 30, 45], {"salto"}, iny_aislado),
    ("valor aislado", "P_est", [0.5, 1, 2, 4], {"salto"}, iny_aislado),
    ("valor aislado", "ff10", [5, 10, 15, 25], {"salto"}, iny_aislado),
    ("meseta (≈2 h desplazada)", "T", [1, 2, 3, 5, 8], {"salto", "escalon"}, iny_meseta),
    ("escalón permanente (sesgo)", "T", [1, 2, 3, 5, 8, 15], {"escalon", "salto"}, iny_escalon),
    ("escalón permanente (sesgo)", "P_est", [0.5, 1, 2, 4, 8], {"escalon", "salto"}, iny_escalon),
    ("sensor pegado (h)", "T", [1, 2, 3, 4], {"pegado"}, iny_pegado),
    ("sensor pegado (h)", "P_est", [1, 2, 3, 4], {"pegado"}, iny_pegado),
    ("deriva lenta (°C en 12 h)", "T", [0.5, 1, 2, 4], {"salto", "escalon", "pegado", "rango"}, iny_deriva),
    ("Td mayor que T (°C)", "Td", [0.3, 1, 3], {"coherencia"}, iny_td_mayor),
    ("factor de escala del viento", "ff10", [1.2, 1.5, 2.0], {"salto", "escalon", "rango"}, iny_escala),
    ("valor fuera de rango físico", "T", [-80, 70, 99], {"rango"}, iny_fuera),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", default="datos"); ap.add_argument("--dias", default="2026-11-10:2026-11-24")
    ap.add_argument("--n", type=int, default=300); ap.add_argument("--salida", default="datos/simulacion")
    a = ap.parse_args()
    random.seed(7); np.random.seed(7)
    d0, d1 = a.dias.split(":")
    D = cargar(a.datos, d0, d1)
    try:
        E = json.loads((Path(a.datos) / "estaciones.json").read_text())
        E = E.get("estaciones", E) if isinstance(E, dict) else E
        ALT.update({str(e.get("codigo")): e.get("alt") for e in E if e.get("alt") is not None})
    except Exception as e:
        print("sin altitudes:", e)
    print("filas", len(D), "estaciones", D["codigo"].nunique())
    # ventanas de 12 h por estación con buena cobertura (≥ 60 datos y todas las variables)
    D["ventana"] = D["momento"].dt.floor("12h")
    G = [g for _, g in D.groupby(["codigo", "ventana"]) if len(g) >= 60 and all(g[v].notna().mean() > 0.9 for v in VARS)]
    print("ventanas útiles", len(G))
    # 1) falsas alarmas en ventanas sanas
    muestra = random.sample(G, min(a.n * 2, len(G)))
    fa = {}
    for g in muestra:
        for al in correr(g.drop(columns="ventana").reset_index(drop=True)):
            fa[(al["prueba"], al["var"])] = fa.get((al["prueba"], al["var"]), 0) + 1
    filas = []
    # 2) detección por error y tamaño
    for nom, v, tams, esperadas, f in ERRORES:
        for x in tams:
            k = n = 0
            for g in random.sample(G, min(a.n, len(G))):
                W0 = g.drop(columns="ventana").reset_index(drop=True)
                base = {(al["prueba"], al["var"]) for al in correr(W0.copy())}
                W = W0.copy()
                cand = [j for j in range(len(W) // 3, 2 * len(W) // 3) if v != "ff10" or W["momento"].iloc[j].minute % 10 == 0]
                i = random.choice(cand)
                f(W, v, x, i)
                nuevas = {(al["prueba"], al["var"]) for al in correr(W)} - base
                n += 1
                k += any(p in esperadas and vv == v for p, vv in nuevas) or (nom.startswith("factor") and bool(nuevas))
            lo, hi = wilson(k, n)
            filas.append(dict(error=nom, var=v, tamano=x, ensayos=n, detectados=k, POD=round(100 * k / n, 1), IC95_bajo=lo, IC95_alto=hi))
            print(f"{nom:32s} {v:6s} {x:>6} → {100 * k / n:5.1f} %  ({k}/{n})")
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    R = pd.DataFrame(filas); R.to_csv(out / "deteccion.csv", index=False)
    nv = len(muestra)
    FA = pd.DataFrame([dict(prueba=p, var=v, alertas=c, ventanas=nv, por_100_ventanas=round(100 * c / nv, 2)) for (p, v), c in sorted(fa.items())])
    FA.to_csv(out / "falsas_alarmas.csv", index=False)
    (out / "resumen.json").write_text(json.dumps(dict(dias=a.dias, ventanas_utiles=len(G), ventanas_sanas=nv, ensayos_por_tamano=a.n,
                                                       semilla=7), ensure_ascii=False, indent=1))
    print("\nFALSAS ALARMAS (ventanas sanas de 12 h):\n", FA.to_string(index=False))


if __name__ == "__main__":
    main()
