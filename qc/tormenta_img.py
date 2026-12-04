import re, io, math, urllib.request, numpy as np, pandas as pd, xarray as xr
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
LAT, LON, NOM = -37.40, -72.42, "María Dolores"
B = "https://noaa-goes19.s3.amazonaws.com"
def lista(h):
    x = urllib.request.urlopen(f"{B}/?list-type=2&prefix=ABI-L2-CMIPF/2026/321/{h:02d}/OR_ABI-L2-CMIPF-M6C13", timeout=60).read().decode()
    return re.findall(r"<Key>([^<]+)</Key>", x)
ks = [k for h in (15, 16, 17, 18) for k in lista(h)]
def t_de(k): s = re.search(r"_s(\d{13})", k).group(1); return pd.to_datetime(s[:7], format="%Y%j") + pd.Timedelta(hours=int(s[7:9]), minutes=int(s[9:11]))
ks = [k for k in ks if pd.Timestamp("2026-11-17 15:50") <= t_de(k) <= pd.Timestamp("2026-11-17 19:00")]
print(len(ks), flush=True)
def latlon(ds):
    p = ds["goes_imager_projection"].attrs; H = p["perspective_point_height"] + p["semi_major_axis"]
    req, rpol, l0 = p["semi_major_axis"], p["semi_minor_axis"], math.radians(p["longitude_of_projection_origin"])
    x = ds["x"].values; y = ds["y"].values; X, Y = np.meshgrid(x, y)
    a = np.sin(X)**2 + np.cos(X)**2 * (np.cos(Y)**2 + (req**2 / rpol**2) * np.sin(Y)**2)
    b = -2 * H * np.cos(X) * np.cos(Y); c = H**2 - req**2
    with np.errstate(invalid="ignore"):
        rs = (-b - np.sqrt(b**2 - 4 * a * c)) / (2 * a)
        sx = rs * np.cos(X) * np.cos(Y); sy = -rs * np.sin(X); sz = rs * np.cos(X) * np.sin(Y)
        lat = np.degrees(np.arctan((req**2 / rpol**2) * sz / np.sqrt((H - sx)**2 + sy**2))); lon = np.degrees(l0 - np.arctan(sy / (H - sx)))
    return lat, lon
frames = {}; serie = []
ventana = None
for k in ks:
    b = urllib.request.urlopen(f"{B}/{k}", timeout=300).read()
    ds = xr.open_dataset(io.BytesIO(b), engine="h5netcdf")
    if ventana is None:
        # recorte aproximado por índices usando la grilla completa una sola vez
        lat, lon = latlon(ds); d = (lat - LAT)**2 + ((lon - LON) * math.cos(math.radians(LAT)))**2
        i, j = np.unravel_index(np.nanargmin(d), d.shape); r = 60
        ventana = (slice(i - r, i + r), slice(j - r, j + r)); LA, LO = lat[ventana], lon[ventana]
        km = np.sqrt(((LA - LAT) * 111)**2 + ((LO - LON) * 111 * math.cos(math.radians(LAT)))**2)
    tb = ds["CMI"].values[ventana] - 273.15; t = t_de(k)
    serie.append((t, float(np.nanmin(tb[km <= 10]))))
    frames[t] = tb; print(t, serie[-1][1], flush=True)
pd.DataFrame(serie, columns=["t", "tope"]).to_csv("tope.csv", index=False)
cm = LinearSegmentedColormap.from_list("conv", [(0, "#f2f2f2"), (0.35, "#8c8c8c"), (0.5, "#2b6cb0"), (0.6, "#2bb5cf"), (0.68, "#38a169"), (0.75, "#ecc94b"), (0.83, "#e53e3e"), (0.92, "#f6f6f6"), (1, "#b794f4")])
sel = [t for t in sorted(frames) if t.minute in (0, 20, 40)][::1]
sel = [t for t in sel if pd.Timestamp("2026-11-17 16:20") <= t <= pd.Timestamp("2026-11-17 18:00")][:6]
fig, axs = plt.subplots(1, len(sel), figsize=(3.0 * len(sel), 3.4), facecolor="white")
for ax, t in zip(axs, sel):
    im = ax.pcolormesh(LO, LA, frames[t], cmap=cm.reversed(), vmin=-75, vmax=20, shading="auto")
    ax.plot(LON, LAT, "o", color="white", mec="black", ms=7); th = np.linspace(0, 2 * np.pi, 80)
    ax.plot(LON + 10 / (111 * math.cos(math.radians(LAT))) * np.cos(th), LAT + 10 / 111 * np.sin(th), "--", color="black", lw=1)
    tl = t - pd.Timedelta(hours=3); mn = dict(serie)[t]
    ax.set_title(f"{tl:%H:%M} local · tope {mn:.0f} °C", fontsize=11, color="#0B2545", fontweight="bold"); ax.set_xticks([]); ax.set_yticks([]); ax.set_aspect(1 / math.cos(math.radians(LAT)))
cb = fig.colorbar(im, ax=axs, fraction=0.012, pad=0.01); cb.set_label("Temperatura del tope (°C)")
fig.suptitle(f"GOES-19 infrarrojo (banda 13) · {NOM}, Los Ángeles · 17-nov-2026 · círculo 10 km", color="#0B2545", fontsize=13, fontweight="bold")
fig.savefig("tormenta_frames.png", dpi=150, bbox_inches="tight")
