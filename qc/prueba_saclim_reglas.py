"""Banco de pruebas de las reglas de SACLIM (tipo C): cada regla activa se evalúa sobre todas las observaciones reales archivadas
(datos/sensorial) con el mismo evaluador que corre en vivo (sensorial.reglas_sistema). Por regla: si se puede evaluar,
en cuántas observaciones aplica, cuántas veces se dispara y un ejemplo. Señala reglas que nunca aplican, que nunca se disparan
o que se disparan demasiado (posible regla mal escrita). Uso: python qc/prueba_saclim_reglas.py datos salida"""
import gzip, json, sys
from collections import Counter, defaultdict
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import sensorial as SEN


def main():
    raiz, sal = Path(sys.argv[1]), Path(sys.argv[2]); sal.mkdir(parents=True, exist_ok=True)
    apl, disp, ej = Counter(), Counter(), {}
    nobs = 0
    for f in sorted(raiz.glob("sensorial/*/*/*.json.gz")):
        for cod, hs in json.loads(gzip.decompress(f.read_bytes())).items():
            for h, o in hs.items():
                if not isinstance(o, dict):
                    continue
                nobs += 1
                claves = {(el.lower(), c.lower()) for el, cs in o.items() if not el.startswith("_") and isinstance(cs, dict) for c in cs}
                for r, code, refs, conhash in SEN._COMP:
                    if code is not None and refs and all((e.lower(), c.lower()) in claves for e, c in refs):
                        apl[str(r["id"])] += 1
                try:
                    for _, rid, niv, msg in SEN.reglas_sistema(o):
                        disp[str(rid)] += 1
                        ej.setdefault(str(rid), f"{cod} {f.parts[-3]}-{f.parts[-2]}-{f.name[:2]} {h}")
                except Exception as e:
                    print("error", cod, h, e)
    filas = []
    comp = {str(r["id"]): code for r, code, _, _ in SEN._COMP}
    for r in SEN.REGLAS:
        i = str(r["id"]); a, d = apl[i], disp[i]
        if not r.get("vig"):
            est = "desactivada"
        elif i in SEN.IGNORAR_SISTEMA:
            est = "ignorada en METOTEC"
        elif comp.get(i) is None:
            est = "no evaluable (fórmula no traducible)"
        elif a == 0:
            est = "nunca aplica"
        elif d == 0:
            est = "aplica y nunca se dispara"
        elif a and d / a > 0.05:
            est = "se dispara mucho (> 5 %)"
        else:
            est = "normal"
        filas.append(dict(id=i, tipo=r["m"].split(":")[0].strip(), mensaje=r["m"].split(":", 1)[-1].strip(), vigente=r.get("vig"), bloqueante=r.get("obl"),
                          aplica=a, disparos=d, por_1000=round(1000 * d / a, 2) if a else None, estado=est, ejemplo=ej.get(i, "")))
    R = pd.DataFrame(filas).sort_values(["estado", "por_1000"], ascending=[True, False])
    R.to_csv(sal / "saclim_reglas_banco.csv", index=False)
    res = dict(observaciones=nobs, reglas=len(R), **R.estado.value_counts().to_dict())
    (sal / "saclim_reglas_resumen.json").write_text(json.dumps(res, ensure_ascii=False, indent=1)); print(res)


if __name__ == "__main__":
    main()
