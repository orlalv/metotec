"""Incendio cercano en datos HISTÓRICOS (series, extremas del observador, casos pasados).

Complementa a incendios_qc.py (en vivo, producto METOTEC de las últimas horas). Aquí se consulta el archivo de NOAA en AWS
(GOES-16 hasta el 6-abr-2025, GOES-19 desde el 7-abr-2025; producto ABI-L2-FDCF, disco completo cada 10 min).

Regla (binaria, no corrige):
- foco CONFIRMADO (máscara 10/11/30/31) a ≤ 5 km en la ventana ±3 h de la hora del dato → «influencia de incendio»:
  el extremo puede ser real; se marca y se excluye de normales y récords, pero no se corrige.
- solo focos de BAJA confianza (12–15 / 32–35) a ≤ 5 km → aviso informativo.
Uso: python qc/incendios_hist.py LAT LON AAAA-MM-DDTHH:MM [HORAS=3] [RADIO=5]"""
import sys, re, math, urllib.request
from datetime import datetime, timedelta
import numpy as np, netCDF4

CONF, BAJA = {10, 11, 30, 31}, {12, 13, 14, 15, 32, 33, 34, 35}
_geo = {}


def _bucket(t):
    return "noaa-goes19" if t >= datetime(2025, 4, 7) else "noaa-goes16"


def _km(a, b, c, e):
    p = math.pi / 180
    x = 0.5 - math.cos((c - a) * p) / 2 + math.cos(a * p) * math.cos(c * p) * (1 - math.cos((e - b) * p)) / 2
    return 12742 * math.asin(math.sqrt(x))


def _latlon(nc, lat0, lon0, R):
    pr = nc.variables["goes_imager_projection"]
    H = pr.perspective_point_height + pr.semi_major_axis
    req, rpol, lam0 = pr.semi_major_axis, pr.semi_minor_axis, math.radians(pr.longitude_of_projection_origin)
    XX, YY = np.meshgrid(nc.variables["x"][:], nc.variables["y"][:])
    a = np.sin(XX)**2 + np.cos(XX)**2 * (np.cos(YY)**2 + req**2 / rpol**2 * np.sin(YY)**2)
    b = -2 * H * np.cos(XX) * np.cos(YY); c = H**2 - req**2
    with np.errstate(invalid="ignore"):
        rs = (-b - np.sqrt(b**2 - 4 * a * c)) / (2 * a)
        sx, sy, sz = rs * np.cos(XX) * np.cos(YY), -rs * np.sin(XX), rs * np.cos(XX) * np.sin(YY)
        LAT = np.degrees(np.arctan(req**2 / rpol**2 * sz / np.sqrt((H - sx)**2 + sy**2)))
        LON = np.degrees(lam0 - np.arctan(sy / (H - sx)))
    sel = np.where((np.abs(LAT - lat0) < R / 111 + 0.05) & (np.abs(LON - lon0) < R / 90 + 0.05))
    return sel, LAT[sel], LON[sel]


def focos(lat0, lon0, t, horas=3, radio=5):
    """Lista de (hora UTC, máscara, km, potencia MW) a ≤ radio km entre t−horas y t+horas."""
    out = []
    h = t - timedelta(hours=horas)
    while h <= t + timedelta(hours=horas):
        bk = _bucket(h); B = f"https://{bk}.s3.amazonaws.com"
        pre = f"ABI-L2-FDCF/{h:%Y}/{h.timetuple().tm_yday:03d}/{h:%H}/"
        for k in re.findall(r"<Key>([^<]+)</Key>", urllib.request.urlopen(f"{B}/?list-type=2&prefix={pre}", timeout=60).read().decode()):
            ts = re.search(r"_s(\d{13})", k).group(1)
            ti = datetime.strptime(ts[:11], "%Y%j%H%M")
            if abs((ti - t).total_seconds()) > horas * 3600:
                continue
            nc = netCDF4.Dataset("x", memory=urllib.request.urlopen(f"{B}/{k}", timeout=120).read())
            key = (bk, lat0, lon0, radio)
            if key not in _geo:
                _geo[key] = _latlon(nc, lat0, lon0, radio)
            sel, la, lo = _geo[key]
            M = np.array(nc.variables["Mask"][:])[sel]
            P = nc.variables["Power"][:]; P = np.array(P.filled(np.nan) if hasattr(P, "filled") else P)[sel]
            for j in np.where(np.isin(M, list(CONF | BAJA)))[0]:
                d = _km(lat0, lon0, float(la[j]), float(lo[j]))
                if d <= radio:
                    out.append((f"{ti:%H:%M}", int(M[j]), round(d, 1), None if np.isnan(P[j]) else round(float(P[j]), 1)))
            nc.close()
        h += timedelta(hours=1)
    return out


def veredicto(F):
    if any(m in CONF for _, m, _, _ in F):
        return "influencia de incendio"
    return "aviso: foco de baja confianza" if F else "sin incendio"


if __name__ == "__main__":
    lat, lon, t = float(sys.argv[1]), float(sys.argv[2]), datetime.fromisoformat(sys.argv[3])
    hs = float(sys.argv[4]) if len(sys.argv) > 4 else 3
    R = float(sys.argv[5]) if len(sys.argv) > 5 else 5
    F = focos(lat, lon, t, hs, R)
    print(f"{t:%Y-%m-%d %H:%M} UTC ±{hs:g} h, ≤{R:g} km: {veredicto(F)} ({len(F)} detecciones)")
    for f in F:
        print("   ", f[0], "máscara", f[1], f"{f[2]} km", f"{f[3]} MW")
