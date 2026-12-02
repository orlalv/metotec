"""EXACTO-DMC · nivel 2 (una sola estación), corrida ampliada: 1.000 ensayos por caso.

Tipo B: errores inyectados en ventanas reales de 12 h del minutario METOTEC (toda la red, 10–24 nov 2026).
Tipo A: casos simulados difíciles (calma con presión estable, HR saturada, helada) para medir solo falsas alarmas.
Mismas pruebas que en vivo (qc/pruebas.py: rango, saltos, pegados, coherencia). No toca las alertas en vivo.

Salidas (--salida):
  deteccion.csv        tipo, error, var, tamano, ensayos, detectados, POD, IC95_bajo, IC95_alto, POD_300, cambio_pts
  desglose.csv         detección por condición (día/noche, zona, estación)
  falsas_alarmas.csv   tipo (B/A), caso, prueba, var, alertas, ventanas, ensayos, por_100_ventanas, IC95
  fa_detalle.csv       cada alerta en ventana «sana» (tipo B) para revisar si era un error real de la red
  resumen.json
Uso (por partes, para correr en paralelo):
  python qc/prueba_simulada_v2.py --datos datos --parte 0 --partes 4 --salida /tmp/p0
  python qc/prueba_simulada_v2.py --unir /tmp/p0 /tmp/p1 ... --salida datos/simulacion"""
import argparse, json, math, random, sys
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import pruebas as P

SEMILLA = 20261202
VARS = ["T", "Td", "HR", "P_est", "ff10"]
GROSEROS = {"valor fuera de rango físico", "Td mayor que T (°C)", "sensor pegado (h)"}   # criterio ≥ 95 % (pegado: desde el umbral)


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


META = {}


def correr(W):
    al = []
    for f in (P.rango, P.saltos, P.pegados):
        try:
            al += f(W)
        except Exception as e:
            print("error", f.__name__, e)
    try:
        c = W["codigo"].iloc[0]; alt = META.get(c, {}).get("alt")
        al += [x for x in P.coherencia(W, pd.DataFrame({"codigo": [c], "alt": [alt]})) if alt is not None or x["var"] != "P_mar"]
    except Exception as e:
        print("error coherencia", e)
    return [a for a in al if a["nivel"] >= 1]


def iny_aislado(W, v, x, i): W.loc[W.index[i], v] += x
def iny_escalon(W, v, x, i): W.loc[W.index[i:], v] += x
def iny_meseta(W, v, x, i): W.loc[W.index[i:i + 12], v] += x
def iny_pegado(W, v, x, i):
    k = W.index[W["momento"] >= W["momento"].max() - pd.Timedelta(hours=x)]
    W.loc[k, v] = W.loc[k[0], v]
def iny_td_mayor(W, v, x, i): W.loc[W.index[i], "Td"] = W.loc[W.index[i], "T"] + x
def iny_fuera(W, v, x, i): W.loc[W.index[i], v] = x
def iny_hr(W, v, x, i): W.loc[W.index[i:], "HR"] = (W.loc[W.index[i:], "HR"] + x).clip(upper=100)

PEG = [1, 2, 2.5, 3, 3.5, 4]
ERRORES = [
    ("valor fuera de rango físico", "T", [-80, 70, 99], {"rango"}, iny_fuera),
    ("Td mayor que T (°C)", "Td", [0.3, 1, 3], {"coherencia"}, iny_td_mayor),
    ("sensor pegado (h)", "T", PEG, {"pegado"}, iny_pegado),
    ("sensor pegado (h)", "Td", PEG, {"pegado"}, iny_pegado),
    ("sensor pegado (h)", "P_est", PEG, {"pegado"}, iny_pegado),
    ("sensor pegado (h)", "HR", [2, 4, 6, 8, 10], {"pegado"}, iny_pegado),
    ("sensor pegado (h)", "ff10", PEG, {"pegado"}, iny_pegado),
    ("sensor pegado (h)", "Rad", PEG, {"pegado"}, iny_pegado),
    ("HR que no calza con T y Td (Magnus)", "HR", [-30, -20, -10, 5, 10, 20], {"coherencia"}, iny_hr),
    ("valor aislado", "T", [1, 2, 3, 5, 8, 10], {"salto"}, iny_aislado),
    ("valor aislado", "Td", [1, 2, 4, 6, 10], {"salto"}, iny_aislado),
    ("valor aislado", "HR", [5, 10, 20, 30, 45], {"salto"}, iny_aislado),
    ("valor aislado", "P_est", [0.5, 1, 2, 4], {"salto"}, iny_aislado),
    ("valor aislado", "ff10", [5, 10, 15, 25], {"salto"}, iny_aislado),
    ("meseta (≈2 h desplazada)", "T", [1, 2, 3, 5, 8], {"salto", "escalon"}, iny_meseta),
    ("escalón permanente (sesgo)", "T", [1, 2, 3, 5, 8, 15], {"escalon", "salto"}, iny_escalon),
    ("escalón permanente (sesgo)", "P_est", [0.5, 1, 2, 4, 8], {"escalon", "salto"}, iny_escalon),
]
CASOS = [(e, v, x, esp, f) for (e, v, tams, esp, f) in ERRORES for x in tams]


def ventanas(D):
    D = D.copy(); D["ventana"] = D["momento"].dt.floor("12h")
    return [g.drop(columns="ventana").reset_index(drop=True) for _, g in D.groupby(["codigo", "ventana"])
            if len(g) >= 60 and all(g[v].notna().mean() > 0.9 for v in VARS)]


def condicion(W, i):
    c = W["codigo"].iloc[0]; t = W["momento"].iloc[i]; hl = (t.hour - 3) % 24
    m = META.get(c, {})
    try:
        z = P.zona(m["lat"], m.get("alt") or 0)
    except Exception:
        z = "sin dato"
    return ("día" if 7 <= hl < 20 else "noche"), z, c


def hr(T, Td):
    es = lambda x: np.exp(17.62 * x / (243.12 + x))
    return (100 * es(Td) / es(T)).clip(upper=100).round(0)


# ---------------------------------------------------------------- tipo A: casos simulados difíciles (solo falsas alarmas)
def sinteticos(G, n, rng):
    out = {}
    def base():
        W = G[rng.integers(len(G))].copy()
        return W
    def calma(W):
        W["ff10"] = 0.0
        if "dd10" in W: W["dd10"] = W["dd10"].iloc[0]
        p0 = W["P_est"].iloc[0]; t = (W["momento"] - W["momento"].min()).dt.total_seconds() / 3600
        W["P_est"] = (p0 + 0.03 * t + rng.normal(0, 0.02, len(W))).round(1)      # presión estable real (cambia < 0,4 hPa en 12 h)
        return W
    def saturada(W):
        t = (W["momento"] - W["momento"].min()).dt.total_seconds() / 3600
        W["T"] = (8 + 0.15 * np.sin(t / 3) + rng.normal(0, 0.05, len(W))).round(1); W["Td"] = W["T"] - 0.2; W["HR"] = 100.0
        return W
    def helada(W):
        t = (W["momento"] - W["momento"].min()).dt.total_seconds() / 3600
        W["T"] = (-2.0 - 0.04 * t + rng.normal(0, 0.03, len(W))).round(1); W["Td"] = (W["T"] - 1.5).round(1)
        W["HR"] = hr(W["T"], W["Td"])
        return W
    for nom, f in [("calma y presión estable", calma), ("HR en saturación real", saturada), ("helada con T casi constante", helada)]:
        fa = {}
        for _ in range(n):
            W = f(base())
            for key in {(al["prueba"], al["var"]) for al in correr(W)}:      # ventanas con alerta (no alertas)
                fa[key] = fa.get(key, 0) + 1
        out[nom] = fa
    return out


def parte(a):
    rng = np.random.default_rng(SEMILLA); random.seed(SEMILLA)
    d0, d1 = a.dias.split(":")
    D = cargar(a.datos, d0, d1)
    try:
        E = json.loads((Path(a.datos) / "estaciones.json").read_text()); E = E.get("estaciones", E) if isinstance(E, dict) else E
        META.update({str(e.get("codigo")): e for e in E})
    except Exception as e:
        print("sin metadatos:", e)
    G = ventanas(D); print("filas", len(D), "ventanas útiles", len(G))
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    det, des = [], []
    for ci, (e, v, x, esp, f) in enumerate(CASOS):
        if ci % a.partes != a.parte or (a.solo and a.solo not in e):
            continue
        r = random.Random(SEMILLA + ci); k = n = 0; cond = []
        for _ in range(a.n):
            W0 = G[r.randrange(len(G))]
            if v not in W0 or W0[v].notna().mean() < 0.9:
                continue
            base = {(al["prueba"], al["var"]) for al in correr(W0.copy())}
            W = W0.copy()
            cand = [j for j in range(len(W) // 3, 2 * len(W) // 3) if v != "ff10" or W["momento"].iloc[j].minute % 10 == 0]
            i = r.choice(cand); f(W, v, x, i)
            ok = any(p in esp and vv == v for p, vv in {(al["prueba"], al["var"]) for al in correr(W)} - base)
            n += 1; k += ok
            dn, z, c = condicion(W, len(W) - 1 if f is iny_pegado else i); cond.append((dn, z, c, ok))
        lo, hi = wilson(k, n)
        det.append(dict(tipo="B", error=e, var=v, tamano=x, ensayos=n, detectados=k, POD=round(100 * k / n, 1) if n else None, IC95_bajo=lo, IC95_alto=hi))
        C = pd.DataFrame(cond, columns=["dianoche", "zona", "codigo", "ok"])
        for col in ["dianoche", "zona", "codigo"]:
            for g, s in C.groupby(col):
                l2, h2 = wilson(int(s.ok.sum()), len(s))
                des.append(dict(error=e, var=v, tamano=x, por=col, grupo=g, ensayos=len(s), detectados=int(s.ok.sum()), POD=round(100 * s.ok.mean(), 1), IC95_bajo=l2, IC95_alto=h2))
        print(f"{e:30s} {v:6s} {x:>6} → {100 * k / max(n, 1):5.1f} % ({k}/{n})", flush=True)
    pd.DataFrame(det).to_csv(out / "deteccion.csv", index=False); pd.DataFrame(des).to_csv(out / "desglose.csv", index=False)
    if a.parte == 0 and not a.sin_fa:      # falsas alarmas (tipo B y A) solo en la parte 0
        sanas = random.Random(SEMILLA - 1).sample(range(len(G)), min(a.n_sanas, len(G)))
        fa, detalle = {}, []
        for j in sanas:
            W = G[j]
            als = correr(W.copy())
            for key in {(al["prueba"], al["var"]) for al in als}:            # ventanas con alerta (no alertas)
                fa[key] = fa.get(key, 0) + 1
            for al in als:
                detalle.append(dict(codigo=W["codigo"].iloc[0], desde=W["momento"].min(), hasta=W["momento"].max(), prueba=al["prueba"], var=al["var"],
                                    nivel=al["nivel"], mensaje=al.get("msg") or al.get("mensaje") or "", revisado="", error_real=""))
        nv = len(sanas); filas = []
        for (p, v), c in sorted(fa.items()):
            lo, hi = wilson(c, nv)
            filas.append(dict(tipo="B", caso="ventanas reales sanas", prueba=p, var=v, alertas=c, ventanas=nv, ensayos=nv, por_100_ventanas=round(100 * c / nv, 2), IC95_bajo=lo, IC95_alto=hi))
        for caso, d in sinteticos(G, a.n_sint, rng).items():
            if not d:
                filas.append(dict(tipo="A", caso=caso, prueba="(ninguna)", var="", alertas=0, ventanas=a.n_sint, ensayos=a.n_sint, por_100_ventanas=0.0, IC95_bajo=0.0, IC95_alto=wilson(0, a.n_sint)[1]))
            for (p, v), c in sorted(d.items()):
                lo, hi = wilson(c, a.n_sint)
                filas.append(dict(tipo="A", caso=caso, prueba=p, var=v, alertas=c, ventanas=a.n_sint, ensayos=a.n_sint, por_100_ventanas=round(100 * c / a.n_sint, 2), IC95_bajo=lo, IC95_alto=hi))
        pd.DataFrame(filas).to_csv(out / "falsas_alarmas.csv", index=False); pd.DataFrame(detalle).to_csv(out / "fa_detalle.csv", index=False)
        (out / "resumen.json").write_text(json.dumps(dict(dias=a.dias, ventanas_utiles=len(G), ventanas_sanas=nv, ensayos_por_caso=a.n, sinteticos_por_caso=a.n_sint,
                                                           semilla=SEMILLA, partes=a.partes), ensure_ascii=False, indent=1))


def unir(a):
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    viejo = out / "deteccion.csv"
    V = pd.read_csv(viejo) if viejo.exists() else pd.DataFrame()
    if len(V):
        (out / "n300").mkdir(exist_ok=True)
        for f in ["deteccion.csv", "falsas_alarmas.csv", "resumen.json"]:
            if (out / f).exists():
                (out / "n300" / f).write_bytes((out / f).read_bytes())
    R = pd.concat([pd.read_csv(Path(p) / "deteccion.csv") for p in a.unir], ignore_index=True)
    orden = {(e, v, x): i for i, (e, v, x, _, _) in enumerate(CASOS)}
    R["o"] = [orden.get((e, v, float(x) if not isinstance(x, str) else x), 999) for e, v, x in zip(R.error, R["var"], R.tamano)]
    R = R.sort_values("o").drop(columns="o")
    if len(V):
        m = V.set_index(["error", "var", "tamano"])["POD"].to_dict()
        R["POD_300"] = [m.get((e, v, x)) for e, v, x in zip(R.error, R["var"], R.tamano)]
        R["cambio_pts"] = (R.POD - R.POD_300).round(1)
    def criterio(r):
        if r.error not in GROSEROS:
            return ""
        if r.error == "sensor pegado (h)" and r.tamano < (10 if r["var"] == "HR" else 3):
            return ""        # bajo el umbral de la regla: 0 % por diseño
        return "✓" if r.POD >= 95 else "✗"
    R["criterio"] = R.apply(criterio, axis=1)
    R.to_csv(out / "deteccion.csv", index=False)
    pd.concat([pd.read_csv(Path(p) / "desglose.csv") for p in a.unir], ignore_index=True).to_csv(out / "desglose.csv", index=False)
    for f in ["falsas_alarmas.csv", "fa_detalle.csv", "resumen.json"]:
        src = Path(a.unir[0]) / f
        if src.exists():
            (out / f).write_bytes(src.read_bytes())
    FA = pd.read_csv(out / "falsas_alarmas.csv"); FA["criterio"] = np.where(FA.por_100_ventanas <= 2, "✓", "✗"); FA.to_csv(out / "falsas_alarmas.csv", index=False)
    print(R.to_string(index=False)); print(FA.to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", default="datos"); ap.add_argument("--dias", default="2026-11-10:2026-11-24")
    ap.add_argument("--n", type=int, default=1000); ap.add_argument("--n_sanas", type=int, default=1000); ap.add_argument("--n_sint", type=int, default=200)
    ap.add_argument("--parte", type=int, default=0); ap.add_argument("--partes", type=int, default=1)
    ap.add_argument("--solo", default=""); ap.add_argument("--sin_fa", action="store_true")
    ap.add_argument("--unir", nargs="*"); ap.add_argument("--salida", default="datos/simulacion")
    a = ap.parse_args()
    unir(a) if a.unir else parte(a)
