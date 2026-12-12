"""Sondeo único: ¿cuántos días de extremas diarias entrega getEmaResumenDiario por estación, y desde qué fecha?

Guarda <datos>/sondeo_extremas.json: código, nombre, días con extrema máxima y mínima, primer y último día, y las claves
que trae el servicio (para ver si admite otros períodos). No guarda valores de temperatura.
"""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import dmc


def main(raiz="datos"):
    E, _ = dmc.leer(dmc.descargar())
    filas, claves = [], None
    for r in E.to_dict("records"):
        f = dict(codigo=r["codigo"], nombre=r["nombre"])
        try:
            js = dmc.descargar(f"getEmaResumenDiario/{r['codigo']}", timeout=90)
            datos = (js or {}).get("datos") or {}
            if claves is None:
                claves = {"raiz": sorted((js or {}).keys()), "datos": sorted(datos.keys())}
            te = datos.get("temperaturaExtremas") or {}
            dmax = sorted(d for d, x in te.items() if ((x or {}).get("maxima") or {}).get("valor") not in (None, ""))
            dmin = sorted(d for d, x in te.items() if ((x or {}).get("minima") or {}).get("valor") not in (None, ""))
            f.update(dias=len(te), n_max=len(dmax), n_min=len(dmin),
                     primero=min(te) if te else None, ultimo=max(te) if te else None)
        except Exception as e:
            f["error"] = str(e)[:120]
        filas.append(f)
        time.sleep(0.3)
    Path(raiz).mkdir(exist_ok=True)
    (Path(raiz) / "sondeo_extremas.json").write_text(json.dumps(dict(claves=claves, estaciones=filas), ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(filas), "estaciones;", sum(1 for f in filas if f.get("dias")), "con extremas")


if __name__ == "__main__":
    main(*sys.argv[1:])
