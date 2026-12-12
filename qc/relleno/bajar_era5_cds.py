"""Baja ERA5-Land (Copernicus CDS) de Tmáx y Tmín diarias para la grilla de Chile continental, mes a mes,
y guarda solo el valor en el punto de cada estación DMC del relleno. Reanudable: salta los meses ya guardados.

Clave: variable de entorno CDS_API_KEY (secreto de GitHub). Nunca se escribe en archivos.
Guarda <datos>/relleno/cds/{tmax|tmin}/AAAA-MM.json = {cod: {"AAAA-MM-DD": valor}} y arma
<datos>/relleno/reanalisis/{cod}.json (fuente era5_land_cds) para las estaciones con dato en tierra;
las que quedan fuera de la grilla terrestre (islas, Antártica) conservan lo bajado de Open-Meteo.

Uso:  python qc/relleno/bajar_era5_cds.py <carpeta datos> [desde AAAA-MM] [max_meses]
"""
import datetime, json, os, sys, tempfile, zipfile
from pathlib import Path
import numpy as np
sys.path.insert(0, __file__.rsplit("/", 1)[0] + "/..")
from relleno.red_dmc import EXTRA

AREA = [-17.0, -76.0, -56.0, -66.0]          # N, O, S, E (Chile continental)
STAT = {"tmax": "daily_maximum", "tmin": "daily_minimum"}


def estaciones(datos):
    coord = {}
    for e in EXTRA + json.load(open(datos / "agromet/estaciones_dmc_servicio.json", encoding="utf-8")) + json.load(open(datos / "estaciones.json", encoding="utf-8")):
        if e.get("lat") is not None:
            coord.setdefault(str(e["codigo"]), e)
    cods = {p.name for v in ("tx", "tn") for p in (datos / "series" / v).iterdir()} & set(coord)
    return {c: coord[c] for c in sorted(cods)}


def abrir(ruta):
    import xarray as xr
    if zipfile.is_zipfile(ruta):
        d = tempfile.mkdtemp(); zipfile.ZipFile(ruta).extractall(d)
        ruta = next(Path(d).glob("*.nc"))
    return xr.open_dataset(ruta)


def mes(cliente, var, y, m, E):
    req = {"variable": ["2m_temperature"], "year": str(y), "month": [f"{m:02d}"],
           "day": [f"{d:02d}" for d in range(1, 32)], "daily_statistic": STAT[var],
           "time_zone": "utc-04:00", "frequency": "1_hourly", "area": AREA}
    f = tempfile.mktemp(suffix=".nc")
    cliente.retrieve("derived-era5-land-daily-statistics", req, f)
    ds = abrir(f)
    nv = [k for k in ds.data_vars][0]; da = ds[nv]
    tdim = [d for d in da.dims if "time" in d][0]
    lat = "latitude" if "latitude" in da.dims else "lat"; lon = "longitude" if "longitude" in da.dims else "lon"
    out = {}
    for c, e in E.items():
        if not (AREA[2] <= e["lat"] <= AREA[0] and AREA[1] <= e["lon"] <= AREA[3]):
            continue
        s = da.sel({lat: e["lat"], lon: e["lon"]}, method="nearest")
        vals = s.values - 273.15
        if np.isnan(vals).all():                                # celda de mar: probar las 8 vecinas de tierra
            s = da.sel({lat: slice(e["lat"] + 0.15, e["lat"] - 0.15), lon: slice(e["lon"] - 0.15, e["lon"] + 0.15)}).mean([lat, lon], skipna=True)
            vals = s.values - 273.15
        fechas = [str(t)[:10] for t in s[tdim].values]
        out[c] = {d: round(float(v), 2) for d, v in zip(fechas, vals) if v == v}
    return out


def main(datos, desde="2020-01", max_meses="200"):
    import cdsapi
    datos = Path(datos); E = estaciones(datos)
    cli = cdsapi.Client(url="https://cds.climate.copernicus.eu/api", key=os.environ["CDS_API_KEY"], quiet=True)
    y, m = map(int, desde.split("-")); hoy = datetime.date.today(); hechos = 0
    while (y, m) <= (hoy.year, hoy.month) and hechos < int(max_meses):
        for var in STAT:
            f = datos / "relleno" / "cds" / var / f"{y}-{m:02d}.json"
            actual = (y, m) >= ((hoy - datetime.timedelta(days=40)).year, (hoy - datetime.timedelta(days=40)).month)
            if f.exists() and not actual:
                continue
            try:
                o = mes(cli, var, y, m, E)
            except Exception as ex:
                print(var, y, m, "falló:", str(ex)[:200], flush=True); continue
            f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(o))
            hechos += 1
            print(var, f"{y}-{m:02d}", len(o), "estaciones", flush=True)
        m += 1
        if m == 13: y, m = y + 1, 1
    # armar la serie por estación
    sal = datos / "relleno" / "reanalisis"; sal.mkdir(parents=True, exist_ok=True)
    S = {}
    for var in STAT:
        for f in sorted((datos / "relleno" / "cds" / var).glob("*.json")):
            for c, d in json.loads(f.read_text()).items():
                S.setdefault(c, {"tmax": {}, "tmin": {}})[var].update(d)
    n = 0
    for c, d in S.items():
        if len(d["tmax"]) > 300:
            e = E[c]
            (sal / f"{c}.json").write_text(json.dumps(dict(fuente="era5_land_cds", lat=e["lat"], lon=e["lon"], **d))); n += 1
    print(n, "estaciones con ERA5-Land de Copernicus")


if __name__ == "__main__":
    main(*sys.argv[1:])
