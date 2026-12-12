"""Baja el anuario público de Tmáx y Tmín diarias de las estaciones de cods_anuario.txt y lo guarda en <datos>/series/{tx|tn}/{cod}/{año}.json
(el mismo formato que usa qc/series.py). Solo baja lo que falta, así que se puede relanzar y continúa donde quedó.

Uso:  python qc/relleno/bajar_anuarios.py <datos> [desde] [hasta]"""
import sys
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import series as SR

def main(raiz="datos", desde=1990, hasta=None):
    cods = [c for c in (Path(__file__).parent / "cods_anuario.txt").read_text().strip().split(",") if c]
    print(len(cods), "estaciones;", desde, "a", hasta or date.today().year, flush=True)
    print(SR.actualizar(raiz, cods, int(desde), int(hasta or date.today().year), solo_faltantes=True), flush=True)
    # el año en curso siempre se vuelve a bajar: el archivo existe pero le faltan los días nuevos
    a = date.today().year
    print(SR.actualizar(raiz, cods, a - (1 if date.today().month == 1 else 0), a, solo_faltantes=False), flush=True)

if __name__ == "__main__":
    main(*sys.argv[1:])
