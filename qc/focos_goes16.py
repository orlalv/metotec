"""Focos de incendio GOES-16 (ABI-L2-FDCF, disco completo, NOAA en AWS) cerca de una estación en un período.
Uso: python qc/focos_goes16.py LAT LON AAAA-MM-DD HORA_DESDE HORA_HASTA [RADIO_KM]"""
import sys, re, math, io, urllib.request
import numpy as np, netCDF4
lat0, lon0, dia, h0, h1 = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
R = float(sys.argv[6]) if len(sys.argv) > 6 else 30
from datetime import date
y, m, d = map(int, dia.split("-")); doy = date(y, m, d).timetuple().tm_yday
B = "https://noaa-goes16.s3.amazonaws.com"
def km(a, b, c, e):
    p = math.pi / 180; x = 0.5 - math.cos((c - a) * p) / 2 + math.cos(a * p) * math.cos(c * p) * (1 - math.cos((e - b) * p)) / 2
    return 12742 * math.asin(math.sqrt(x))
idx = None; hallados = []
for h in range(h0, h1 + 1):
    lst = urllib.request.urlopen(f"{B}/?list-type=2&prefix=ABI-L2-FDCF/{y}/{doy:03d}/{h:02d}/").read().decode()
    for k in re.findall(r"<Key>([^<]+)</Key>", lst):
        nc = netCDF4.Dataset("x", memory=urllib.request.urlopen(f"{B}/{k}").read())
        if idx is None:
            pr = nc.variables["goes_imager_projection"]; H = pr.perspective_point_height + pr.semi_major_axis
            req, rpol, lam0 = pr.semi_major_axis, pr.semi_minor_axis, math.radians(pr.longitude_of_projection_origin)
            X, Y = nc.variables["x"][:], nc.variables["y"][:]
            XX, YY = np.meshgrid(X, Y)
            a = np.sin(XX)**2 + np.cos(XX)**2 * (np.cos(YY)**2 + req**2 / rpol**2 * np.sin(YY)**2)
            b = -2 * H * np.cos(XX) * np.cos(YY); c = H**2 - req**2
            with np.errstate(invalid="ignore"):
                rs = (-b - np.sqrt(b**2 - 4 * a * c)) / (2 * a)
                sx, sy, sz = rs * np.cos(XX) * np.cos(YY), -rs * np.sin(XX), rs * np.cos(XX) * np.sin(YY)
                LAT = np.degrees(np.arctan(req**2 / rpol**2 * sz / np.sqrt((H - sx)**2 + sy**2)))
                LON = np.degrees(lam0 - np.arctan(sy / (H - sx)))
            sel = np.where((np.abs(LAT - lat0) < R / 111 + 0.05) & (np.abs(LON - lon0) < R / 90 + 0.05))
            idx = (sel, LAT[sel], LON[sel])
        sel, la, lo = idx
        M = np.array(nc.variables["Mask"][:])[sel]; P = nc.variables["Power"][:]; P = np.array(P.filled(np.nan) if hasattr(P, "filled") else P)[sel]
        t = re.search(r"_s(\d{13})", k).group(1); hh = f"{int(t[7:9]):02d}:{int(t[9:11]):02d}"
        for j in np.where(np.isin(M, [10, 11, 12, 13, 14, 15, 30, 31, 32, 33, 34, 35]))[0]:
            dist = km(lat0, lon0, float(la[j]), float(lo[j]))
            if dist <= R:
                hallados.append((hh, int(M[j]), round(dist, 1), float(la[j]), float(lo[j]), None if np.isnan(P[j]) else round(float(P[j]), 1)))
        nc.close()
print(f"focos GOES-16 a ≤ {R} km de ({lat0}, {lon0}) el {dia} entre {h0} y {h1} UTC: {len(hallados)}")
for x in hallados: print("hora UTC", x[0], "| máscara", x[1], "| distancia km", x[2], "| lat/lon", round(x[3], 3), round(x[4], 3), "| potencia MW", x[5])
