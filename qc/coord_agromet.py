"""Coordenadas de las estaciones de la historia agromet (datos/agromet/estaciones.json).

Uso:  python qc/coord_agromet.py --datos <carpeta de la rama datos> [--red-dmc archivo.json]

Salida en <datos>/agromet/:
  coordenadas.json               una entrada por estación enlazada: id, nombre, red, lat, lon, alt, fuente, detalle
  coordenadas_no_enlazadas.json  las que no se pudieron enlazar con certeza, con el motivo
  coordenadas_resumen.json       cuántas por cada vía y cuántas sin coordenadas

Vías (no se inventa ninguna coordenada):
  1. Redes no DMC (INIA, CEAZA, SERVIMET, ARAUCO, …): catálogo qc/externas/cat del KV (lo arma qc/externas.py desde
     agrometeorologia.cl). Se enlaza por número: INIA-81 ↔ INIA:81, EXT-1044 ↔ <sigla>:1044. Se acepta solo si el
     nombre coincide; si el número no calza, se busca por nombre dentro de la misma red (una sola coincidencia).
  2. Redes DMC y MMA-DMC: estaciones del servicio de la DMC (getDatosRecientesRedEma + datos/estaciones.json), por nombre
     y comuna. Se acepta solo con una coincidencia clara (puntaje alto y sin empate con otra estación). Si
     agrometeorologia.cl publica coordenadas para esa estación, se exige además que estén a ≤ 5 km (verificación).
"""
import argparse, gzip, json, math, os, re, sys, time, unicodedata
from pathlib import Path
import requests

sys.path.insert(0, os.path.dirname(__file__))
BASE = "https://agrometeorologia.cl/"
H = {"User-Agent": "Mozilla/5.0 (metotec; contacto.metotec@gmail.com)"}
DMC_REDES = {"DMC", "MMA-DMC"}
VACIAS = {"de", "del", "la", "las", "el", "los", "y", "estacion", "est", "dmc", "mma", "ap", "ad", "aeropuerto", "aerodromo",
          "aerod", "aerop", "sector", "fundo", "inia", "ex", "em", "ema"}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def fichas(s):
    return {t for t in norm(s).split() if t not in VACIAS and len(t) > 1}


GENERICAS = {"liceo", "escuela", "agricola", "universidad", "cerro", "observatorio", "astronomico", "instituto", "regimiento",
             "hacienda", "parque", "centro", "climatologica", "meteorologica", "santiago", "chile", "rio", "san", "santa", "villa", "puerto", "pto"}


def parecido(a, b):
    """Parecido de nombres (Jaccard con peso): las palabras genéricas (liceo, escuela, cerro…) pesan 0,25 y además
    se exige compartir al menos una palabra distintiva; si no, 0."""
    A, B = fichas(a), fichas(b)
    if not A or not B or not ((A & B) - GENERICAS):
        return 0.0
    w = lambda S: sum(0.25 if t in GENERICAS else 1.0 for t in S)
    return w(A & B) / w(A | B)


def km(a, b, c, d):
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def kv_get(clave):
    acc, tok, ns = (os.environ.get(k) for k in ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "KV_ID"))
    if not (acc and tok and ns):
        return None
    r = requests.get(f"https://api.cloudflare.com/client/v4/accounts/{acc}/storage/kv/namespaces/{ns}/values/{clave}",
                     headers={"Authorization": f"Bearer {tok}"}, timeout=90)
    return r.json() if r.ok else None


def agromet_items():
    """Coordenadas que publica agrometeorologia.cl para TODAS sus estaciones (incluidas DMC y MMA-DMC): {(sigla, id): ficha}."""
    tmp = None
    for p in ("TA", "PP", "HR"):
        m = re.search(r"tmp\s*=\s*(tmp_\d+)", requests.get(BASE + p, headers=H, timeout=60).text)
        if m:
            tmp = m.group(1); break
    out = {}
    if not tmp:
        return out
    for var in ("ta", "pp"):
        try:
            D = requests.get(f"{BASE}json/{tmp}/items-{var}.json", headers=H, timeout=180, params={"_": int(time.time() * 1000)}).json()
        except Exception:
            continue
        for e in D:
            try:
                out.setdefault((e.get("institucion_sigla"), str(e.get("id"))), dict(nombre=e.get("nombre"), lat=float(e["latitud"]), lon=float(e["longitud"])))
            except (KeyError, TypeError, ValueError):
                pass
    return out


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", required=True)
    ap.add_argument("--red-dmc", help="respuesta de getDatosRecientesRedEma ya descargada (si no, se descarga)")
    a = ap.parse_args()
    raiz = Path(a.datos)
    est = json.loads((raiz / "agromet" / "estaciones.json").read_text(encoding="utf-8"))

    # catálogo de externas (redes no DMC)
    cat = kv_get("qc/externas/cat") or {}
    C = {e["id"]: e for e in cat.get("estaciones", [])}
    por_red = {}
    for e in C.values():
        por_red.setdefault(e["inst"], []).append(e)

    # estaciones de la DMC con coordenadas (servicio en vivo + archivo de la rama datos)
    import dmc
    js = json.load(open(a.red_dmc, encoding="utf-8")) if a.red_dmc else dmc.descargar()
    E, _ = dmc.leer(js)
    print(f"servicio DMC: {len(E)} estaciones, {int(E['lat'].notna().sum()) if len(E) else 0} con coordenadas")
    DM = {r.codigo: dict(codigo=r.codigo, nombre=r.nombre, lat=r.lat, lon=r.lon, alt=r.alt) for r in E.itertuples() if r.lat is not None and r.lat == r.lat}
    # copia de la lista completa del servicio (getDatosRecientesRedEma; solo código, nombre y coordenadas):
    # el servicio a veces responde con menos estaciones
    g = raiz / "agromet" / "estaciones_dmc_servicio.json"
    if g.exists():
        for e in json.loads(g.read_text(encoding="utf-8")):
            DM.setdefault(str(e["codigo"]), e)
    f = raiz / "estaciones.json"
    if f.exists():
        for e in json.loads(f.read_text(encoding="utf-8")):
            if e.get("lat") is not None:
                DM.setdefault(str(e["codigo"]), dict(codigo=str(e["codigo"]), nombre=e["nombre"], lat=e["lat"], lon=e["lon"], alt=e.get("alt")))

    try:
        AG = agromet_items()
    except Exception:
        AG = {}

    ok, no, via = [], [], {}
    for s in est:
        sid, red, nom, com = s["id"], s.get("red", ""), s.get("nombre", ""), s.get("comuna", "")
        n = sid.split("-", 1)[1]
        res = None
        if red not in DMC_REDES:
            sigla = "INIA" if sid.startswith("INIA-") else red
            c = C.get(f"{sigla}:{n}")
            if c and parecido(c["nombre"], nom) >= 0.5:
                res = dict(lat=c["lat"], lon=c["lon"], alt=c.get("alt"), fuente="catalogo_externas", detalle=f'{c["id"]} «{c["nombre"]}»')
            else:
                cand = sorted(((parecido(e["nombre"], nom), e) for e in por_red.get(sigla, [])), key=lambda x: -x[0])
                if cand and cand[0][0] >= 0.75 and (len(cand) == 1 or cand[1][0] < cand[0][0] - 0.25):
                    e = cand[0][1]
                    res = dict(lat=e["lat"], lon=e["lon"], alt=e.get("alt"), fuente="catalogo_externas_por_nombre", detalle=f'{e["id"]} «{e["nombre"]}»')
                else:
                    motivo = ("el número existe en el catálogo pero el nombre no coincide: " + f'«{c["nombre"]}»') if c else \
                             ("no está en el catálogo actual de externas (estación inactiva o retirada)" if not cand or cand[0][0] < 0.5 else
                              f'nombre parecido pero no seguro: «{cand[0][1]["nombre"]}» ({cand[0][0]:.2f})')
        else:
            q = nom + " " + com
            cand = []
            for d in DM.values():
                p = parecido(d["nombre"], nom)
                if com and fichas(com) & fichas(d["nombre"]):
                    p = max(p, parecido(d["nombre"], q))
                cand.append((p, d))
            cand.sort(key=lambda x: -x[0])
            ref = AG.get((red, n))
            motivo = None
            claro = cand and cand[0][0] > 0 and (len(cand) == 1 or cand[1][0] < cand[0][0] - 0.2)
            if claro:
                d = cand[0][1]
                dist = km(ref["lat"], ref["lon"], d["lat"], d["lon"]) if ref else None
                # solo calza por la comuna (p. ej. «Rancagua»): exige la verificación de agrometeorologia.cl
                solo_comuna = not ((fichas(nom) & fichas(d["nombre"])) - GENERICAS)
                fuerte = cand[0][0] >= 0.5 and not solo_comuna
                if not ((fuerte and (dist is None or dist <= 5)) or (cand[0][0] >= 0.3 and dist is not None and dist <= 5)):
                    claro = False
                    motivo = (f'nombre coincide con {d["codigo"]} «{d["nombre"]}», pero agrometeorologia.cl la ubica a {dist:.0f} km' if dist is not None and dist > 5
                              else f'coincidencia débil con {d["codigo"]} «{d["nombre"]}» ({cand[0][0]:.2f}) y sin coordenada de agrometeorologia.cl para verificar')
            if claro:
                    res = dict(lat=d["lat"], lon=d["lon"], alt=d.get("alt"), fuente="servicio_DMC_por_nombre",
                               detalle=f'{d["codigo"]} «{d["nombre"]}»' + (f"; verificado con agrometeorologia.cl a {dist:.1f} km" if dist is not None else "; sin verificación de agrometeorologia.cl"))
            if not res and not motivo:
                motivo = ("sin estación DMC parecida" if not cand or cand[0][0] < 0.5 else
                          f'coincidencia dudosa: «{cand[0][1]["nombre"]}» ({cand[0][0]:.2f}) / «{cand[1][1]["nombre"]}» ({cand[1][0]:.2f})')
        if res:
            ok.append(dict(id=sid, nombre=nom, comuna=com, red=red, **res))
            via[res["fuente"]] = via.get(res["fuente"], 0) + 1
        else:
            ref = AG.get(("INIA" if sid.startswith("INIA-") else red, n))
            no.append(dict(id=sid, nombre=nom, comuna=com, red=red, motivo=motivo,
                           coordenada_en_agrometeorologia=(dict(lat=ref["lat"], lon=ref["lon"], nombre=ref["nombre"]) if ref else None)))

    resumen = dict(generado=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), total=len(est), enlazadas=len(ok),
                   sin_coordenadas=len(no), por_via=via,
                   sin_coordenadas_por_red={r: sum(1 for x in no if x["red"] == r) for r in sorted({x["red"] for x in no})},
                   catalogo_externas=len(C), estaciones_dmc=len(DM), agrometeorologia_items=len(AG))
    out = raiz / "agromet"
    (out / "coordenadas.json").write_text(json.dumps(ok, ensure_ascii=False, indent=0), encoding="utf-8")
    (out / "coordenadas_no_enlazadas.json").write_text(json.dumps(no, ensure_ascii=False, indent=0), encoding="utf-8")
    (out / "coordenadas_resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resumen, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
