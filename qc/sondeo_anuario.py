"""Sondeo único: ¿el anuario público (…/anual/temperaturaMaximaAnual/{cod}/{año}) trae extremas de las estaciones automáticas?

Prueba la Tmáx de cada estación en dos años (2018 y 2024), con 6 consultas en paralelo y guarda <datos>/sondeo_anuario.json con los días con dato por estación y año.
No guarda valores de temperatura."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import series as SR


def probar(c):
    f = {"codigo": c}
    for a in (2018, 2024):
        try:
            t = SR.descargar(c, "tx", a, timeout=20)
            f[f"tx{a}"] = sum(1 for x in t.values() if isinstance(x, (int, float)))
        except Exception as e:
            f[f"tx{a}"] = "error " + str(e)[:60]
    return f


def main(raiz="datos"):
    from concurrent.futures import ThreadPoolExecutor
    cods = sorted({e["codigo"] for e in json.load(open(Path(raiz) / "estaciones.json", encoding="utf-8"))} |
                  {p.name for p in (Path(raiz) / "ema15").iterdir() if p.is_dir()} | {p.name for p in (Path(raiz) / "saclim").iterdir() if p.is_dir()})
    with ThreadPoolExecutor(6) as ex:
        out = list(ex.map(probar, cods))
    (Path(raiz) / "sondeo_anuario.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out), "estaciones;", sum(1 for f in out if isinstance(f.get("tx2024"), int) and f["tx2024"] > 0), "con Tmáx 2024")


if __name__ == "__main__":
    main(*sys.argv[1:])
