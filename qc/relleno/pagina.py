"""Datos para la página de consulta del relleno: últimos N días de Tmáx y Tmín de cada estación DMC objetivo,
observados o estimados (valor, rango 80/95 %, nivel, método y vecinas con su valor de ese día).

Uso:  python qc/relleno/pagina.py <carpeta red combinada> <salida.json> [dias]
"""
import datetime, json, sys
import numpy as np
sys.path.insert(0, __file__.rsplit("/", 1)[0] + "/..")
from relleno.motor import Red, RANGO

NIVEL = {1: "alta", 2: "media", 3: "baja", 4: "reanálisis", 5: "hueco corto", 6: "ciclo anual"}


def r1(x):
    return None if x is None or x != x else round(float(x), 1)


def serie(red, c, v, d0, d1, vec):
    s = red.pos[c]; L = []
    for d in range(d0, d1 + 1):
        f = str(red.fechas[d])
        if not np.isnan(red.X[v][s, d]):
            L.append([f, r1(red.X[v][s, d])]); continue
        r = red.estimar(v, c, f)
        if not r:
            L.append([f, None]); continue
        vs = []
        for i, rr, val in r["vecinas"]:
            mm = red.meta[i]
            vec[i] = dict(nombre=mm["nombre"].strip(), red=mm.get("red"), lat=round(mm["lat"], 3), lon=round(mm["lon"], 3), alt=mm.get("alt"))
            vs.append([i, round(rr, 2), r1(val)])
        L.append([f, r1(r["valor"]), r["nivel"], r1(r["rango80"][0]), r1(r["rango80"][1]), r1(r["rango95"][0]), r1(r["rango95"][1]), vs])
    return L


def completo(red, c, d0, d1):
    """Serie completa de una estación (para buscar por fecha): días, valores/estimaciones y vecinas cercanas con sus valores."""
    m = red.meta[c]; s = red.pos[c]; vec = {}
    e = dict(id=c, nombre=m["nombre"].strip(), lat=round(m["lat"], 3), lon=round(m["lon"], 3), alt=m.get("alt"), desde=str(red.fechas[d0]), cerca={})
    for v in RANGO:
        e[v] = serie(red, c, v, d0, d1, vec)
        L = []
        for j in red.vecinas(v, s, 200.0, 1000.0)[:6]:
            i = red.ids[j]; mm = red.meta[i]
            vec[i] = dict(nombre=mm["nombre"].strip(), red=mm.get("red"), lat=round(mm["lat"], 3), lon=round(mm["lon"], 3), alt=mm.get("alt"))
            L.append([i, round(float(red.R[v][s, j]), 2), [r1(x) for x in red.X[v][j, d0:d1 + 1]]])
        e["cerca"][v] = L
    e["vecinas"] = vec
    return e


def main(carpeta, salida, dias=45):
    red = Red(carpeta, f"{carpeta}/coordenadas.json")
    obj = json.load(open(f"{carpeta}/objetivos.json"))
    # último día con algún dato en la red
    # último día en que al menos la mitad de las estaciones ya tiene su extrema (los días más nuevos aún no llegan)
    ult = min(int(np.where((~np.isnan(red.X[v][[red.pos[c] for c in obj]])).mean(0) >= 0.5)[0].max()) for v in RANGO)
    # nunca el día de hoy: la extrema aún no termina y las vecinas no la tienen (hora de Chile, UTC−4)
    ayer = np.datetime64(datetime.datetime.utcnow() - datetime.timedelta(hours=4), "D") - np.timedelta64(1, "D")
    ult = min(ult, int((ayer - red.d0).astype(int)))
    d0 = max(0, ult - int(dias) + 1)
    est, vec = [], {}
    for c in obj:
        m = red.meta[c]; s = red.pos[c]
        e = dict(id=c, nombre=m["nombre"].strip(), lat=r1(m["lat"]), lon=round(m["lon"], 3), alt=m.get("alt"), tmax=[], tmin=[])
        e["lat"] = round(m["lat"], 3)
        for v in RANGO:
            for d in range(d0, ult + 1):
                f = str(red.fechas[d])
                if not np.isnan(red.X[v][s, d]):
                    e[v].append([f, r1(red.X[v][s, d])])
                    continue
                r = red.estimar(v, c, f)
                if not r:
                    e[v].append([f, None]); continue
                vs = []
                for i, rr, val in r["vecinas"]:
                    mm = red.meta[i]
                    vec[i] = dict(nombre=mm["nombre"].strip(), red=mm.get("red"), lat=round(mm["lat"], 3), lon=round(mm["lon"], 3), alt=mm.get("alt"))
                    vs.append([i, round(rr, 2), r1(val)])
                e[v].append([f, r1(r["valor"]), r["nivel"], r1(r["rango80"][0]), r1(r["rango80"][1]), r1(r["rango95"][0]), r1(r["rango95"][1]), vs])
        est.append(e)
    # vecinas candidatas (para dibujar alrededor aunque ese día no se usen): las 6 mejores por variable, con su valor del día
    for e in est:
        s = red.pos[e["id"]]; e["cerca"] = {}
        for v in RANGO:
            L = []
            for j in red.vecinas(v, s, 200.0, 1000.0)[:6]:
                i = red.ids[j]; mm = red.meta[i]
                vec[i] = dict(nombre=mm["nombre"].strip(), red=mm.get("red"), lat=round(mm["lat"], 3), lon=round(mm["lon"], 3), alt=mm.get("alt"))
                L.append([i, round(float(red.R[v][s, j]), 2), [r1(x) for x in red.X[v][j, d0:ult + 1]]])
            e["cerca"][v] = L
    # una serie completa por estación (desde el inicio de la red), para buscar cualquier fecha
    import os
    dest = os.path.join(os.path.dirname(salida) or ".", "est"); os.makedirs(dest, exist_ok=True)
    for c in obj:
        json.dump(completo(red, c, 0, ult), open(os.path.join(dest, f"{c}.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    out = dict(generado=datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%MZ"), desde=str(red.fechas[d0]), hasta=str(red.fechas[ult]), inicio=str(red.fechas[0]),
               niveles=NIVEL, estaciones=est, vecinas=vec)
    json.dump(out, open(salida, "w"), ensure_ascii=False, separators=(",", ":"))
    falt = sum(1 for e in est for v in RANGO for x in e[v] if len(x) > 2)
    print(f"{len(est)} estaciones, {red.fechas[d0]}..{red.fechas[ult]}, {falt} días estimados")


if __name__ == "__main__":
    main(*sys.argv[1:])
