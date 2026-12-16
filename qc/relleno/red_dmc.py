"""Arma la red combinada para el motor DMC: estaciones DMC (anuarios oficiales de extremas, rama datos series/tx|tn/{cod}/{año}.json)
como objetivos y vecinas, más las estaciones no DMC de agrometeorologia.cl (agromet/TA_MAX|TA_MIN) como vecinas.

Las estaciones de las redes DMC y MMA-DMC de agrometeorologia.cl se dejan fuera: son las mismas estaciones DMC (copia del mismo dato)
y, como vecinas, darían una correlación falsa casi perfecta con la estación objetivo.

Uso:  python qc/relleno/red_dmc.py <carpeta datos> <carpeta salida> [desde]
Salida: <salida>/TA_MAX|TA_MIN/AAAA.json.gz (formato del motor), <salida>/coordenadas.json, <salida>/objetivos.json
"""
import gzip, json, sys
from pathlib import Path

# Coordenadas que no están en los listados del servicio (catastro DMC, entregadas por Orlando el 12-12-2026)
EXTRA = [
    dict(codigo="950002", nombre="Arturo Prat, Base Antártica", lat=-(62 + 28 / 60 + 43 / 3600), lon=-(59 + 39 / 60 + 51 / 3600), alt=5.0),
    dict(codigo="950003", nombre="Bernardo O'Higgins, Base Antártica", lat=-(63 + 19 / 60 + 15 / 3600), lon=-(57 + 53 / 60 + 58 / 3600), alt=10.0),
    # estaciones con observador sin automática en la red: coordenadas del catastro de estaciones DMC
    dict(codigo="400009", nombre="Cañal Bajo, Osorno Ad.", lat=-(40 + 36 / 60 + 52 / 3600), lon=-(73 + 3 / 60 + 27 / 3600), alt=57.0),
    dict(codigo="430004", nombre="Alto Palena Ad.", lat=-(43 + 36 / 60 + 42 / 3600), lon=-(71 + 48 / 60 + 5 / 3600), alt=256.0),
    dict(codigo="470001", nombre="Lord Cochrane Ad.", lat=-(47 + 14 / 60 + 38 / 3600), lon=-(72 + 34 / 60 + 57 / 3600), alt=196.0),
]
VAR = {"tx": "TA_MAX", "tn": "TA_MIN"}


def armar(datos, salida, desde=2020):
    datos, salida = Path(datos), Path(salida)
    coord = {}
    for e in EXTRA + json.load(open(datos / "agromet/estaciones_dmc_servicio.json", encoding="utf-8")) + json.load(open(datos / "estaciones.json", encoding="utf-8")):
        if e.get("lat") is not None:
            coord.setdefault(str(e["codigo"]), dict(id=str(e["codigo"]), nombre=e["nombre"], red="DMC", lat=e["lat"], lon=e["lon"], alt=e.get("alt")))
    out = {v: {} for v in VAR.values()}
    objetivos = set()
    for corto, largo in VAR.items():
        for d in sorted((datos / "series" / corto).iterdir()):
            if d.name not in coord:
                continue
            for f in d.glob("*.json"):
                y = int(f.stem)
                if y < desde:
                    continue
                dias = json.loads(f.read_text())
                if dias:
                    objetivos.add(d.name)
                    out[largo].setdefault(y, {})[d.name] = {f"{y}-{md}": [v, 100.0] for md, v in dias.items() if v is not None}
    # SACLIM (TMaxima/TMinima): completa los días que el anuario aún no trae. Las antárticas y sinópticas
    # registran extremas de 12 h (TxAM/TxPM, TnAM/TnPM): la diaria es la mayor (o menor) de las dos.
    import csv, io
    for corto, largo, arch, f_ in (("tx", "TA_MAX", "TMaxima", max), ("tn", "TA_MIN", "TMinima", min)):
        for d in sorted((datos / "saclim").glob("*")) if (datos / "saclim").exists() else []:
            c = d.name
            if c not in coord:
                continue
            for g in sorted(d.glob(f"*/{arch}.csv.gz")):
                y = int(g.parent.name)
                if y < desde:
                    continue
                dia = {}
                for r in csv.DictReader(io.StringIO(gzip.open(g, "rt", encoding="utf-8").read()), delimiter=";"):
                    for k, v in r.items():
                        if k and k[:2] in ("Tx", "Tn") and v not in (None, ""):
                            try:
                                x = float(v.replace(",", "."))
                            except ValueError:
                                continue
                            dd, mm, aa = r["Fecha"].split("-")
                            dia.setdefault(f"{aa}-{mm}-{dd}", []).append(x)
                est = out[largo].setdefault(y, {}).setdefault(c, {})
                n = 0
                for f, L in dia.items():
                    if f not in est:
                        est[f] = [f_(L), 100.0]; n += 1
                if n:
                    objetivos.add(c)
    # no DMC de agrometeorologia.cl
    ag = {c["id"]: c for c in json.load(open(datos / "agromet/coordenadas.json", encoding="utf-8")) if c.get("lat") is not None}
    ag = {i: c for i, c in ag.items() if c.get("red") not in ("DMC", "MMA-DMC")}
    for i, c in ag.items():
        coord[i] = dict(id=i, nombre=c.get("nombre", i), red=c.get("red"), lat=c["lat"], lon=c["lon"], alt=c.get("alt"))
    for largo in VAR.values():
        for f in sorted((datos / "agromet" / largo).glob("*.json.gz")):
            y = int(f.name[:4])
            if y < desde:
                continue
            for i, dias in json.load(gzip.open(f)).items():
                if i in ag:
                    out[largo].setdefault(y, {})[i] = dias
    # reanálisis en el punto de cada estación objetivo (pseudo-estación RA-<cod>; el motor solo la usa para su propia estación)
    for f in sorted((datos / "relleno" / "reanalisis").glob("*.json")) if (datos / "relleno" / "reanalisis").exists() else []:
        c = f.stem
        if c not in objetivos:
            continue
        ra = json.loads(f.read_text()); i = "RA-" + c
        coord[i] = dict(coord[c], id=i, nombre="Reanálisis " + ra["fuente"] + " en " + c, red="REANALISIS")
        for corto, largo in VAR.items():
            for d, x in ra["tmax" if corto == "tx" else "tmin"].items():
                y = int(d[:4])
                if y >= desde:
                    out[largo].setdefault(y, {}).setdefault(i, {})[d] = [x, 100.0]
    for largo, años in out.items():
        (salida / largo).mkdir(parents=True, exist_ok=True)
        for y, est in años.items():
            with gzip.open(salida / largo / f"{y}.json.gz", "wt") as g:
                json.dump(est, g)
    usados = {i for a in out.values() for est in a.values() for i in est}
    json.dump([c for i, c in coord.items() if i in usados], open(salida / "coordenadas.json", "w"), ensure_ascii=False)
    json.dump(sorted(objetivos), open(salida / "objetivos.json", "w"))
    return len(objetivos), len(usados) - len(objetivos)


if __name__ == "__main__":
    o, n = armar(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2020)
    print(f"{o} estaciones DMC objetivo; {n} vecinas de otras redes")
