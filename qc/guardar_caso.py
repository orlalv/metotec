"""Guarda un caso de revisión con todo lo que se pierde con el tiempo (para documentarlo después).
Uso: python qc/guardar_caso.py --cod 330021 --lat -33.39 --lon -70.79 --desde 2026-11-30T03 --hasta 2026-11-30T11 --nombre pudahuel_SAT1 --salida datos/casos
Guarda: casillas SACLIM del periodo (DMC), imágenes CIRA «capas de nubes» (SLIDER) por hora, GOES infrarrojo y GeoColor (NASA GIBS) por hora, y LEEME.md."""
import argparse, json, math, os, sys, io, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from PIL import Image, ImageDraw
SL = "https://slider.cira.colostate.edu/data/"
GIBS = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/"
def get(u, t=60):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "metotec.cl caso QC"}), timeout=t).read()
def escaneo(lat, lon):
    lon0, H, req, rpol, e, ext = -75.2 * math.pi / 180, 42164160, 6378137, 6356752.31414, 0.0818191910435, 0.151872
    la, lo = math.radians(lat), math.radians(lon); pc = math.atan(rpol**2 / req**2 * math.tan(la)); rc = rpol / math.sqrt(1 - e**2 * math.cos(pc)**2)
    sx = H - rc * math.cos(pc) * math.cos(lo - lon0); sy = -rc * math.cos(pc) * math.sin(lo - lon0); sz = rc * math.sin(pc)
    return (math.asin(-sy / math.sqrt(sx*sx + sy*sy + sz*sz)) + ext) / (2 * ext), (ext - math.atan(sz / sx)) / (2 * ext)
def circulos(im, cx, cy, rad):
    d = ImageDraw.Draw(im)
    for r, w in rad: d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(0, 0, 0), width=w + 3); d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 59, 48), width=w)
    d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=(255, 59, 48), outline=(255, 255, 255), width=2)
def cira(lat, lon, t, tiempos, R=170, K=3):
    best = min(tiempos, key=lambda n: abs(datetime.strptime(str(n), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc) - t))
    if abs(datetime.strptime(str(best), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc) - t) > timedelta(minutes=40): return None, None
    n = str(best); z, T = 3, 678; W = T * 2**z; cx, cy = escaneo(lat, lon); px, py = cx * W, cy * W
    im = Image.new("RGB", (2 * R, 2 * R)); x0, y0 = px - R, py - R
    for ty in range(int(y0 // T), int((py + R) // T) + 1):
        for tx in range(int(x0 // T), int((px + R) // T) + 1):
            try: tile = Image.open(io.BytesIO(get(f"{SL}imagery/{n[:4]}/{n[4:6]}/{n[6:8]}/goes-19---full_disk/cloud_layers_cira_clavr-x/{n}/0{z}/{ty:03d}_{tx:03d}.png"))).convert("RGB")
            except Exception as e: print("tesela", e); continue
            im.paste(tile, (int(tx * T - x0), int(ty * T - y0)))
    im = im.resize((2 * R * K, 2 * R * K), Image.NEAREST)
    kx, ky = escaneo(lat + 10 / 111.2, lon); k10 = math.hypot((kx - cx) * W, (ky - cy) * W) * K
    circulos(im, R * K, R * K, [(k10 * 3, 3), (k10, 3)]); return im, n
def merc(lat, lon, z):
    n = 2**z; x = (lon + 180) / 360 * n; y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n; return x, y
def gibs(lat, lon, t, capa, niv, z, ext):
    iso = t.strftime("%Y-%m-%dT%H:%M:00Z"); x, y = merc(lat, lon, z); im = Image.new("RGB", (768, 768)); bx, by = int(x) - 1, int(y) - 1
    for dy in range(3):
        for dx in range(3):
            try: im.paste(Image.open(io.BytesIO(get(f"{GIBS}{capa}/default/{iso}/{niv}/{z}/{by+dy}/{bx+dx}.{ext}"))).convert("RGB"), (dx * 256, dy * 256))
            except Exception as e: print("gibs", capa, e)
    cx, cy = (x - bx) * 256, (y - by) * 256; mpp = 156543.03 * math.cos(math.radians(lat)) / 2**z
    S = 3; im = im.resize((768 * S, 768 * S), Image.NEAREST); circulos(im, cx * S, cy * S, [(30000 / mpp * S, 3), (10000 / mpp * S, 3)])
    c = 300; return im.crop((int(cx * S - c * S / 1.5), int(cy * S - c * S / 1.5), int(cx * S + c * S / 1.5), int(cy * S + c * S / 1.5)))
def main():
    a = argparse.ArgumentParser(); [a.add_argument("--" + k, required=True) for k in ("cod", "lat", "lon", "desde", "hasta", "nombre", "salida")]; a.add_argument("--nota", default="")
    o = a.parse_args(); lat, lon = float(o.lat), float(o.lon)
    d0 = datetime.strptime(o.desde, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc); d1 = datetime.strptime(o.hasta, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
    sal = Path(o.salida) / f"{d0:%Y-%m-%d}_{o.cod}_{o.nombre}"; (sal / "img").mkdir(parents=True, exist_ok=True)
    try:
        import dmc; obs = dmc.descargar(f"getRecientesSaclim/{o.cod}", timeout=90); obs = json.loads(obs) if isinstance(obs, (str, bytes)) else obs
        (sal / "saclim_recientes.json").write_text(json.dumps(obs, ensure_ascii=False, default=str)); print("casillas SACLIM guardadas")
    except Exception as e: print("SACLIM", e)
    try: tiempos = [int(x) for x in __import__("re").findall(r"\d{14}", get(SL + "json/goes-19/full_disk/cloud_layers_cira_clavr-x/latest_times_5760.json").decode())]
    except Exception as e: tiempos = []; print("CIRA tiempos", e)
    t = d0; filas = []
    while t <= d1:
        h = f"{t:%Y%m%d_%H}"; reg = {"hora": f"{t:%Y-%m-%d %H:00} UTC"}
        if tiempos:
            im, n = cira(lat, lon, t, tiempos)
            if im: im.save(sal / "img" / f"cira_capas_{h}.png"); reg["cira"] = n
        for k, capa, niv, z, ext in (("ir", "GOES-East_ABI_Band13_Clean_Infrared", "GoogleMapsCompatible_Level6", 6, "png"), ("geocolor", "GOES-East_ABI_GeoColor", "GoogleMapsCompatible_Level7", 7, "jpeg")):
            try: gibs(lat, lon, t, capa, niv, z, ext).save(sal / "img" / f"goes_{k}_{h}.png"); reg[k] = True
            except Exception as e: print(k, e)
        filas.append(reg); print(reg); t += timedelta(hours=1)
    (sal / "caso.json").write_text(json.dumps(dict(codigo=o.cod, lat=lat, lon=lon, desde=o.desde, hasta=o.hasta, nombre=o.nombre, nota=o.nota, horas=filas), ensure_ascii=False, indent=1))
    (sal / "LEEME.md").write_text(f"# Caso {o.nombre} · {o.cod} · {o.desde} a {o.hasta} UTC\n\n{o.nota}\n\nImágenes en img/: CIRA capas de nubes (NOAA/CIRA RAMMB SLIDER), GOES-19 infrarrojo banda 13 y GeoColor (NASA GIBS). Círculos rojos de 10 y 30 km.\nCasillas: saclim_recientes.json (getRecientesSaclim, DMC).\n")
if __name__ == "__main__": main()
