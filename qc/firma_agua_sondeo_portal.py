"""Sondeo del portal de climatología (RE3017/RE5006): forma de descarga de minutarios. Imprime formularios, scripts y prueba URLs."""
import os, re, requests
B = "https://climatologia.meteochile.gob.cl"
s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0"
u, t = os.environ.get("DMC_USUARIO", ""), os.environ.get("DMC_TOKEN", "")
def ver(path, **kw):
    try:
        r = s.get(B + path, timeout=60, **kw)
    except Exception as e:
        print("ERR", path, e); return None
    ct = r.headers.get("content-type", "")
    print(f"== {path} -> {r.status_code} {ct} {len(r.content)}B")
    return r
for p in ["/application/requerimiento/producto/RE3017", "/application/requerimiento/producto/RE5006"]:
    r = ver(p)
    if not r: continue
    h = r.text
    for m in re.findall(r"<form[^>]*>", h, re.I): print("FORM", m)
    for m in re.findall(r"<(?:input|select|button)[^>]*>", h, re.I): print("IN", m[:200])
    for m in re.findall(r"<script[^>]*src=\"([^\"]+)\"", h, re.I): print("JS", m)
    for blk in re.findall(r"<script[^>]*>(.*?)</script>", h, re.S | re.I):
        if any(k in blk for k in ("ajax", "url", "href", "location", "submit", "fetch", "RE3017", "RE5006")):
            print("SCRIPT>>", re.sub(r"\s+", " ", blk)[:3000])
    i = h.find("Estaci"); print("FRAG", re.sub(r"\s+", " ", h[max(0, i-1500):i+4000]))
# rutas candidatas
for p in ["/application/productos/datosMinutariosMensuales/330020/2025/7",
          "/application/productos/RE3017/330020/2025/7",
          "/application/requerimiento/descarga/RE3017?codigo=330020&anio=2025&mes=7",
          "/application/servicios/getDatosMinutariosEma/330020/2025/7",
          "/application/servicios/getDatosEmaMinutarios/330020/2025/7",
          "/application/servicios/getDatosRecientesEma/330020/2025/7/10"]:
    r = ver(p, params={"usuario": u, "token": t})
    if r is not None: print("   ", re.sub(r"\s+", " ", r.text[:300]))
