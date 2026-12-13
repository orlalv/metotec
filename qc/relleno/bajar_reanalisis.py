"""Baja Tmáx y Tmín diarias del reanálisis ERA5-Land (Open-Meteo, sin clave) en el punto de cada estación DMC objetivo.
Donde ERA5-Land no tiene dato (islas, costa), usa ERA5. Día en hora de Chile continental.
Guarda <datos>/relleno/reanalisis/{cod}.json = {"fuente": ..., "tmax": {"AAAA-MM-DD": v}, "tmin": {...}}.

Uso:  python qc/relleno/bajar_reanalisis.py <carpeta datos> [desde]
"""
import datetime, json, os, sys, time
from pathlib import Path
import requests
sys.path.insert(0, __file__.rsplit("/", 1)[0] + "/..")
from relleno.red_dmc import EXTRA

URL = "https://archive-api.open-meteo.com/v1/archive"


def pedir(lat, lon, d0, d1, modelo):
    for i in range(3):
        try:
            r = requests.get(URL, params=dict(latitude=lat, longitude=lon, start_date=d0, end_date=d1, models=modelo,
                                          daily="temperature_2m_max,temperature_2m_min", timezone="America/Santiago"), timeout=180)
        except requests.RequestException:
            time.sleep(30); continue
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(60); continue
        r.raise_for_status()
        return r.json()["daily"]
    return None


def main(datos, desde="2020-01-01"):
    datos = Path(datos); sal = datos / "relleno" / "reanalisis"; sal.mkdir(parents=True, exist_ok=True)
    coord = {}
    for e in EXTRA + json.load(open(datos / "agromet/estaciones_dmc_servicio.json", encoding="utf-8")) + json.load(open(datos / "estaciones.json", encoding="utf-8")):
        if e.get("lat") is not None:
            coord.setdefault(str(e["codigo"]), e)
    cods = sorted({p.name for v in ("tx", "tn") for p in (datos / "series" / v).iterdir()} & set(coord))
    # primero las estaciones que más dependen de niveles bajos (prioridad_reanalisis.txt); el cupo diario de Open-Meteo no alcanza para todas
    pri = [l.strip() for l in open(Path(__file__).with_name("prioridad_reanalisis.txt")) if l.strip()]
    cods = [c for c in pri if c in cods] + [c for c in cods if c not in pri]
    maximo = int(os.environ.get("MAX_ESTACIONES", "35")); hechas = 0
    hasta = str(datetime.date.today() - datetime.timedelta(days=6))
    for c in cods:
        if (sal / f"{c}.json").exists():
            viejo = json.loads((sal / f"{c}.json").read_text())
            ult = max(viejo["tmax"]) if viejo.get("tmax") else desde
            if viejo.get("fuente") == "era5_land_cds" or ult >= hasta:
                continue
            ini = str(datetime.date.fromisoformat(ult) - datetime.timedelta(days=5))     # actualización diaria: solo los días nuevos
            d = pedir(viejo["lat"], viejo["lon"], ini, hasta, viejo["fuente"])
            if d:
                for t, a, b in zip(d["time"], d["temperature_2m_max"], d["temperature_2m_min"]):
                    if a is not None: viejo["tmax"][t] = a
                    if b is not None: viejo["tmin"][t] = b
                (sal / f"{c}.json").write_text(json.dumps(viejo))
            continue
        if hechas >= maximo:
            break
        hechas += 1
        e = coord[c]; out = None
        for modelo in ("era5_land", "era5"):
            d = pedir(e["lat"], e["lon"], desde, hasta, modelo)
            if d is None:
                continue
            n = sum(x is not None for x in d["temperature_2m_max"])
            if n > 0.9 * len(d["time"]):
                out = dict(fuente=modelo, lat=e["lat"], lon=e["lon"],
                           tmax={t: x for t, x in zip(d["time"], d["temperature_2m_max"]) if x is not None},
                           tmin={t: x for t, x in zip(d["time"], d["temperature_2m_min"]) if x is not None})
                break
        if out:
            (sal / f"{c}.json").write_text(json.dumps(out))
            print(c, out["fuente"], len(out["tmax"]))
        else:
            print(c, "sin dato de reanálisis")
        time.sleep(1)


if __name__ == "__main__":
    main(*sys.argv[1:])
