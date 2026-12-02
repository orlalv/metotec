"""Control de OCURRENCIA climatológica del fenómeno (tiempo presente ww del SYNOP), 2016–2025.

Idea: lo mismo que el límite climatológico de un valor (nivel 1c), pero para fenómenos. Con validación cruzada por año
(cada año se compara con los otros nueve, para no usar el propio dato como referencia):
- NUNCA VISTO: el fenómeno no aparece en la estación en ninguno de los otros años → sospechoso.
- RARO: en ese mes, en los otros años, salió en < 0,1 % de las observaciones (y ≤ 2 veces) → informativo.
Además, niebla y neblina contra Ts − Td: distribución por estación y casos fuera del p99,9 de toda la red.
Entrada: datos/ww/{cod}/{año}.csv.gz (hora, ww, W1, W2, N, ..., VV, Ts, Td). Salida: datos/ocurrencia/."""
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd

CAT = [  # (nombre, códigos ww)
    ("humo o polvo en suspensión", [4, 5, 6]), ("polvo o arena levantados / remolinos", [7, 8, 9, 30, 31, 32, 33, 34, 35]),
    ("neblina", [10]), ("niebla", list(range(40, 50))), ("niebla en bancos o baja", [11, 12, 28]),
    ("llovizna", list(range(50, 60))), ("lluvia", list(range(60, 70))), ("nieve o aguanieve", list(range(70, 80)) + [83, 84, 85, 86, 26]),
    ("chubasco", [80, 81, 82, 25]), ("granizo", [87, 88, 89, 90, 27, 93, 94, 96, 99]),
    ("tormenta", [17, 29, 91, 92, 95, 97, 98]), ("relámpago sin trueno", [13]), ("tromba / turbonada", [18, 19]),
    ("precipitación a la vista", [14, 15, 16]), ("ventisca / nieve levantada", [36, 37, 38, 39]),
]
C = {c: n for n, cs in CAT for c in cs}
MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def leer(raiz):
    fr = []
    for f in sorted(Path(raiz, "ww").glob("*/[0-9][0-9][0-9][0-9].csv.gz")):
        try:
            d = pd.read_csv(f)
        except Exception:
            continue
        d["codigo"] = f.parent.name
        fr.append(d)
    D = pd.concat(fr, ignore_index=True)
    D["hora"] = pd.to_datetime(D["hora"], errors="coerce")
    D = D.dropna(subset=["hora"]).drop_duplicates(["codigo", "hora"], keep="last")
    D["ww"] = pd.to_numeric(D["ww"], errors="coerce")
    D["cat"] = D["ww"].map(C)
    D["anio"], D["mes"] = D["hora"].dt.year, D["hora"].dt.month
    for v in ("Ts", "Td", "VV"):
        D[v] = pd.to_numeric(D.get(v), errors="coerce")
    D["dep"] = D["Ts"] - D["Td"]
    return D


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--datos", default="datos"); ap.add_argument("--salida", default="datos/ocurrencia")
    ap.add_argument("--estaciones", default="datos/estaciones.json")
    a = ap.parse_args()
    nom = {}
    try:
        nom = {str(e["codigo"]): e.get("nombre") for e in json.loads(Path(a.estaciones).read_text())}
    except Exception:
        pass
    D = leer(a.datos)
    print("observaciones", len(D), "estaciones", D["codigo"].nunique(), "con fenómeno", D["cat"].notna().sum())
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    # totales por estación, año, mes (todas las observaciones) y por fenómeno
    tot = D.groupby(["codigo", "anio", "mes"]).size().rename("n")
    fen = D.dropna(subset=["cat"]).groupby(["codigo", "anio", "mes", "cat"]).size().rename("k")
    casos = []
    T = tot.to_dict(); Fd = fen.to_dict()
    anios_de = D.groupby("codigo")["anio"].unique().to_dict()
    tot_cm = D.groupby(["codigo", "mes"]).size().to_dict()
    fen_cmc = D.dropna(subset=["cat"]).groupby(["codigo", "mes", "cat"]).size().to_dict()
    fen_cc = D.dropna(subset=["cat"]).groupby(["codigo", "cat"]).size().to_dict()
    fen_cac = D.dropna(subset=["cat"]).groupby(["codigo", "anio", "cat"]).size().to_dict()
    for (cod, anio, mes, cat), k in Fd.items():
        if len(set(anios_de[cod]) - {anio}) < 5:
            continue
        en_otros = fen_cc.get((cod, cat), 0) - fen_cac.get((cod, anio, cat), 0)
        n_otros_mes = tot_cm.get((cod, mes), 0) - T.get((cod, anio, mes), 0)
        k_otros_mes = fen_cmc.get((cod, mes, cat), 0) - k
        if en_otros == 0:
            grado = "nunca visto"
        elif n_otros_mes and k_otros_mes <= 2 and k_otros_mes / n_otros_mes < 0.001:
            grado = "raro en el mes"
        else:
            continue
        obs = D[(D.codigo == cod) & (D.anio == anio) & (D.mes == mes) & (D.cat == cat)].sort_values("hora")
        casos.append(dict(codigo=cod, nombre=nom.get(cod), anio=anio, mes=MESES[mes - 1], fenomeno=cat, grado=grado, veces=int(k),
                          ww=",".join(sorted({str(int(x)) for x in obs.ww})), primera=str(obs.hora.iloc[0]),
                          en_otros_anios_total=int(en_otros), en_otros_anios_ese_mes=int(k_otros_mes), obs_otros_anios_ese_mes=int(n_otros_mes),
                          Ts=obs.Ts.iloc[0], Td=obs.Td.iloc[0], VV=obs.VV.iloc[0]))
    K = pd.DataFrame(casos).sort_values(["grado", "codigo", "anio"])
    K.to_csv(out / "casos.csv", index=False)
    # frecuencia climatológica por estación y fenómeno (para la regla en vivo)
    F = (D.dropna(subset=["cat"]).groupby(["codigo", "mes", "cat"]).size() / D.groupby(["codigo", "mes"]).size()).rename("frec").reset_index()
    F.to_csv(out / "frecuencia_estacion_mes.csv", index=False)
    # niebla / neblina contra Ts − Td
    rows = []
    for cat, ww in (("niebla", range(40, 50)), ("neblina", [10])):
        x = D[D.ww.isin(list(ww))]["dep"].dropna()
        rows.append(dict(fenomeno=cat, n=len(x), p50=x.quantile(.5), p90=x.quantile(.9), p99=x.quantile(.99), p999=x.quantile(.999), max=x.max(),
                         pct_dep_le_1=round(100 * (x <= 1).mean(), 1), pct_dep_le_2=round(100 * (x <= 2).mean(), 1)))
    N = pd.DataFrame(rows).round(2); N.to_csv(out / "niebla_neblina_dep.csv", index=False)
    # casos de niebla con Ts−Td fuera del p99,9 (más dudosos)
    lim = float(N.set_index("fenomeno").loc["niebla", "p999"])
    Z = D[D.ww.isin(range(40, 50)) & (D.dep > lim)][["codigo", "hora", "ww", "Ts", "Td", "dep", "VV"]].copy()
    Z["nombre"] = Z.codigo.map(nom); Z.sort_values("dep", ascending=False).to_csv(out / "niebla_seca.csv", index=False)
    # nieve, aguanieve o niebla engelante con temperatura imposible (coherencia física, reglas tipo AWI/OMM)
    nv = D[(D.ww.isin(list(range(70, 80)) + [83, 84, 85, 86, 26]) & (D.Ts > 8)) | (D.ww.isin([48, 49, 56, 57, 66, 67]) & (D.Ts > 3))]
    nv = nv[["codigo", "hora", "ww", "Ts", "Td", "VV"]].copy(); nv["nombre"] = nv.codigo.map(nom)
    nv.sort_values("Ts", ascending=False).to_csv(out / "nieve_o_hielo_calido.csv", index=False)
    # probabilidad de niebla/neblina según Ts−Td (por tramo de 0,5 °C)
    D["tramo"] = (D["dep"].clip(0, 15) // 0.5) * 0.5
    P = D.dropna(subset=["tramo"]).groupby("tramo").agg(obs=("ww", "size"), niebla=("ww", lambda s: s.between(40, 49).sum()), neblina=("ww", lambda s: (s == 10).sum()))
    P["pct_niebla"] = (100 * P.niebla / P.obs).round(2); P["pct_neblina"] = (100 * P.neblina / P.obs).round(2)
    P.to_csv(out / "prob_niebla_por_dep.csv")
    res = dict(observaciones=int(len(D)), estaciones=int(D.codigo.nunique()), anios=f"{D.anio.min()}–{D.anio.max()}",
               nunca_visto=int((K.grado == "nunca visto").sum()) if len(K) else 0, raro=int((K.grado == "raro en el mes").sum()) if len(K) else 0,
               niebla_lim_p999=lim, nieve_o_hielo_calido=int(len(nv)))
    (out / "resumen.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(res, ensure_ascii=False, default=str)); print(N.to_string(index=False))
    print(K.head(60).to_string(index=False) if len(K) else "sin casos")


if __name__ == "__main__":
    main()
