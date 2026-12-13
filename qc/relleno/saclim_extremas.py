"""Baja de la base de datos SACLIM las extremas diarias (TMaxima, TMinima) de todas las estaciones DMC con coordenadas,
desde 2020. Complementa al anuario: hay estaciones que no están en el anuario o cuyo anuario viene cortado.
Reanudable: salta los años ya guardados (salvo el año en curso). Uso:  python qc/relleno/saclim_extremas.py <datos> [desde] [minutos]"""
import datetime, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import series_h as SH
from relleno.red_dmc import EXTRA

datos = Path(sys.argv[1]); desde = int(sys.argv[2]) if len(sys.argv) > 2 else 2020
limite = time.time() + 60 * int(sys.argv[3]) if len(sys.argv) > 3 else None
coord = {str(e["codigo"]) for e in EXTRA + json.load(open(datos / "agromet/estaciones_dmc_servicio.json", encoding="utf-8"))
         + json.load(open(datos / "estaciones.json", encoding="utf-8")) if e.get("lat") is not None}
cods = sorted(coord)
y = datetime.date.today().year
print(len(cods), "estaciones", flush=True)
print(SH.actualizar(str(datos), cods, desde, y - 1, vars_=["TMaxima", "TMinima"], solo_faltantes=True, limite=limite), flush=True)
print(SH.actualizar(str(datos), cods, y, y, vars_=["TMaxima", "TMinima"], limite=limite), flush=True)
