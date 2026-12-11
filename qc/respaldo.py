"""Relleno del archivo minutario con los respaldos que guarda el Worker de Cloudflare.

El Worker («Mis alertas», cada 5 min) guarda cada 30 min la respuesta completa del servicio getDatosRecientesRedEma en el KV
(respaldo/red/AAAAMMDDTHHMM, gzip, se borra sola a los 3 días). Cada hora del servicio trae los últimos 60 minutos, así que
dos respaldos por hora cubren todo el minutario. Si el control de GitHub se detiene, la pasada siguiente aplica aquí los
respaldos que faltan y el archivo ema/AAAA/MM/DD/HH.csv.gz queda completo (los duplicados se descartan en archivar).
Los respaldos ya aplicados se anotan en respaldo/aplicados.json para no repetirlos.
"""
import gzip, json, os
from pathlib import Path
import requests
import dmc

API = "https://api.cloudflare.com/client/v4/accounts/{acc}/storage/kv/namespaces/{ns}"
MAX_POR_PASADA = 12


def _cfg():
    acc, tok, ns = (os.environ.get(k) for k in ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "KV_ID"))
    return (API.format(acc=acc, ns=ns), {"Authorization": f"Bearer {tok}"}) if acc and tok and ns else (None, None)


def claves():
    base, h = _cfg()
    if not base:
        return []
    out, cur = [], None
    while True:
        p = {"prefix": "respaldo/red/", "limit": 1000} | ({"cursor": cur} if cur else {})
        r = requests.get(base + "/keys", headers=h, params=p, timeout=60); r.raise_for_status()
        j = r.json(); out += [k["name"] for k in j.get("result", [])]
        cur = (j.get("result_info") or {}).get("cursor")
        if not cur:
            return sorted(out)


def aplicar(raiz, archivar, max_n=MAX_POR_PASADA):
    """Aplica los respaldos pendientes. Devuelve {aplicados, pendientes, horas}."""
    base, h = _cfg()
    if not base:
        return {"estado": "sin credenciales de Cloudflare"}
    f = Path(raiz) / "respaldo" / "aplicados.json"
    hechos = set(json.load(open(f))) if f.exists() else set()
    todas = claves()
    pend = [k for k in todas if k not in hechos]
    n_h, aplicados = 0, []
    for k in pend[:max_n]:
        r = requests.get(base + "/values/" + k, headers=h, timeout=120)
        if r.status_code == 404:
            aplicados.append(k); continue
        r.raise_for_status()
        js = json.loads(gzip.decompress(r.content))
        E, D = dmc.leer(js)
        if len(D):
            n_h += archivar(D, raiz)
        aplicados.append(k)
    vivos = set(todas)
    hechos = (hechos & vivos) | set(aplicados)          # se olvidan los que el KV ya borró
    f.parent.mkdir(parents=True, exist_ok=True)
    json.dump(sorted(hechos), open(f, "w"), indent=0)
    return {"aplicados": len(aplicados), "pendientes": max(0, len(pend) - len(aplicados)), "horas": n_h}
