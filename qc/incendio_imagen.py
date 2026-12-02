"""Imagen real GOES de un foco de incendio junto a una estación (para presentaciones).
Uso: python qc/incendio_imagen.py LAT LON AAAA-MM-DDTHH:MM SALIDA.png [NOMBRE]
Paneles: banda 2 (visible rojo, 0,5 km: humo) y banda 7 (3,9 µm, 2 km: calor), con los píxeles de foco FDCF marcados."""
import sys, re, math, urllib.request
from datetime import datetime
import numpy as np, netCDF4
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.patches import Circle

def bucket(t): return "noaa-goes19" if t >= datetime(2025, 4, 7) else "noaa-goes16"
def lista(B, pre): return re.findall(r"<Key>([^<]+)</Key>", urllib.request.urlopen(f"{B}/?list-type=2&prefix={pre}", timeout=60).read().decode())
def abrir(t, prod, banda=None):
    B = f"https://{bucket(t)}.s3.amazonaws.com"; pre = f"{prod}/{t:%Y}/{t.timetuple().tm_yday:03d}/{t:%H}/"
    ks = [k for k in lista(B, pre) if banda is None or f"M6C{banda:02d}" in k or f"M3C{banda:02d}" in k]
    k = min(ks, key=lambda k: abs((datetime.strptime(re.search(r"_s(\d{11})", k).group(1), "%Y%j%H%M") - t).total_seconds()))
    print("  ", k)
    return netCDF4.Dataset("x", memory=urllib.request.urlopen(f"{B}/{k}", timeout=600).read()), re.search(r"_s(\d{11})", k).group(1)

def xy(nc, lat, lon):
    pr = nc.variables["goes_imager_projection"]
    req, rpol, H = pr.semi_major_axis, pr.semi_minor_axis, pr.perspective_point_height + pr.semi_major_axis
    e = math.sqrt((req**2 - rpol**2) / req**2); l0 = math.radians(pr.longitude_of_projection_origin)
    la, lo = np.radians(lat), np.radians(lon)
    lc = np.arctan(rpol**2 / req**2 * np.tan(la)); rc = rpol / np.sqrt(1 - e**2 * np.cos(lc)**2)
    sx = H - rc * np.cos(lc) * np.cos(lo - l0); sy = -rc * np.cos(lc) * np.sin(lo - l0); sz = rc * np.sin(lc)
    return np.arcsin(-sy / np.sqrt(sx**2 + sy**2 + sz**2)), np.arctan(sz / sx)

def recorte(nc, var, lat0, lon0, dlat, dlon):
    X, Y = nc.variables["x"][:], nc.variables["y"][:]
    xs, ys = zip(*[xy(nc, a, b) for a in (lat0 - dlat, lat0 + dlat) for b in (lon0 - dlon, lon0 + dlon)])
    i0, i1 = sorted([int(np.abs(Y - max(ys)).argmin()), int(np.abs(Y - min(ys)).argmin())])
    j0, j1 = sorted([int(np.abs(X - min(xs)).argmin()), int(np.abs(X - max(xs)).argmin())])
    return np.array(nc.variables[var][i0:i1 + 1, j0:j1 + 1], dtype=float), X[j0:j1 + 1], Y[i0:i1 + 1]

lat0, lon0, t, out = float(sys.argv[1]), float(sys.argv[2]), datetime.fromisoformat(sys.argv[3]), sys.argv[4]
nom = sys.argv[5] if len(sys.argv) > 5 else "Estación"
dlat, dlon = 0.30, 0.36
fd, s = abrir(t, "ABI-L2-FDCF"); M, Xf, Yf = recorte(fd, "Mask", lat0, lon0, dlat, dlon)
P, _, _ = recorte(fd, "Power", lat0, lon0, dlat, dlon)
c2, _ = abrir(t, "ABI-L2-CMIPF", 2); R2, X2, Y2 = recorte(c2, "CMI", lat0, lon0, dlat, dlon)
c7, _ = abrir(t, "ABI-L2-CMIPF", 7); T7, X7, Y7 = recorte(c7, "CMI", lat0, lon0, dlat, dlon)
sx, sy = xy(fd, lat0, lon0)
km = 35786e3 + 6378137  # aprox: radianes de escaneo → km en superficie (sin corrección de oblicuidad)
def ext(X, Y): return [(X[0] - sx) * 35786, (X[-1] - sx) * 35786, (Y[-1] - sy) * 35786, (Y[0] - sy) * 35786]
fac = 1 / math.cos(math.radians(abs(lat0)))  # la imagen se estira en N-S a esta latitud; se usa solo para el círculo
fig, ax = plt.subplots(1, 2, figsize=(14, 6.6), facecolor="white")
ax[0].imshow(np.clip(R2, 0, 1)**0.6, cmap="gray", extent=ext(X2, Y2), vmin=0, vmax=1)
ax[0].set_title("Visible (banda 2): humo", fontsize=15, color="#192941", fontweight="bold")
im = ax[1].imshow(T7 - 273.15, cmap="inferno", extent=ext(X7, Y7), vmin=np.nanpercentile(T7 - 273.15, 2), vmax=np.nanmax(T7 - 273.15))
ax[1].set_title("Infrarrojo 3,9 µm (banda 7): calor", fontsize=15, color="#192941", fontweight="bold")
cb = fig.colorbar(im, ax=ax[1], fraction=0.04, pad=0.02); cb.set_label("Temperatura de brillo (°C)")
conf = np.isin(M, [10, 11, 30, 31]); baja = np.isin(M, [12, 13, 14, 15, 32, 33, 34, 35])
dx = abs(Xf[1] - Xf[0]) * 35786 / 2; dy = abs(Yf[1] - Yf[0]) * 35786 / 2
mx = 0
for a in ax:
    for (i, j) in zip(*np.where(conf | baja)):
        x, y = (Xf[j] - sx) * 35786, (Yf[i] - sy) * 35786
        a.add_patch(plt.Rectangle((x - dx, y - dy), 2 * dx, 2 * dy, fill=False, ec="#00E5FF" if conf[i, j] else "#FFD400", lw=2.2))
    a.plot(0, 0, marker="^", ms=13, mfc="#009999", mec="white", mew=2)
    a.add_patch(Circle((0, 0), 5, fill=False, ec="white", ls="--", lw=1.5))
    a.text(0.8, -1.8, nom, color="white", fontsize=13, fontweight="bold")
    a.set_xticks([]); a.set_yticks([])
pw = np.nanmax(np.where(conf, P, np.nan)) if conf.any() else float("nan")
hora = datetime.strptime(s, "%Y%j%H%M")
fig.suptitle(f"GOES-16 · {hora:%d-%m-%Y %H:%M} UTC · foco confirmado (celeste) · potencia máx. {pw:.0f} MW · círculo 5 km", fontsize=13, color="#192941")
fig.tight_layout(); fig.savefig(out, dpi=170)
print("listo", out, "focos conf", int(conf.sum()), "baja", int(baja.sum()), "MW", pw)
