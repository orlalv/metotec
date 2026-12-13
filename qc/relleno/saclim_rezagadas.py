"""Baja de SACLIM (TMaxima, TMinima) el año en curso de las estaciones objetivo cuyo anuario viene atrasado más de 2 días
(antárticas, estaciones con anuario cortado). Así el relleno usa el dato medido aunque el anuario aún no lo publique.
Uso:  python qc/relleno/saclim_rezagadas.py <datos>"""
import datetime, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import series_h as SH

datos = Path(sys.argv[1]); hoy = datetime.date.today(); y = hoy.year
lim = (hoy - datetime.timedelta(days=3)).strftime("%m-%d")
cods = []
for d in sorted((datos / "series" / "tx").iterdir()):
    f = d / f"{y}.json"
    k = sorted(json.loads(f.read_text())) if f.exists() else []
    if not k or k[-1] < lim:
        cods.append(d.name)
print(len(cods), "estaciones con anuario atrasado:", ",".join(cods), flush=True)
if cods:
    print(SH.actualizar(str(datos), cods, y - (1 if hoy.month == 1 else 0), y, vars_=["TMaxima", "TMinima"]), flush=True)
