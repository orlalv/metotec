"""C3T-DMC · Control de Comportamiento de la Curva de Temperatura (prototipo, NO conectado a las alertas en vivo).

Diseño: proyecto metotec, claude/control-comportamiento-diseno.md y claude/c3t-validacion.md (27-11-2026).
Revisa la FORMA de las últimas 24 h de temperatura y la usa como evidencia:
  ZB1 forma del ciclo diario (contra la curva típica del mes de la estación)
  ZB2 suavidad (escalones, valores aislados, mesetas, dientes de sierra)
  ZB3 correlación y diferencia con las vecinas (≤ 60 km, ≤ 800 m, −6,5 °C/km), con referencia de varios días (deriva)
  ZB4 coherencia interna (HR acompaña a T; Td ≤ T)
Veredicto: extremo_real / error_sensor / sensor_degradado / sin_efecto / sin_datos.
Marcas: ✓ pasa · ✕ falla · «·» no se evalúa o no confirma.
"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd

RADIO_KM, DZ_M, LAPSE = 60, 800, -6.5 / 1000
UTC_LOCAL = -3


def dist_km(a, b, c, d):
    p = math.pi / 180
    x = math.sin(a * p) * math.sin(c * p) + math.cos(a * p) * math.cos(c * p) * math.cos((b - d) * p)
    return 6371 * math.acos(max(-1, min(1, x)))


def vecinas_c3t(E):
    E = E.dropna(subset=["lat", "lon"])
    rows = E.to_dict("records"); V = {}
    for r in rows:
        V[str(r["codigo"])] = [str(s["codigo"]) for s in rows if s["codigo"] != r["codigo"]
                               and dist_km(r["lat"], r["lon"], s["lat"], s["lon"]) <= RADIO_KM
                               and abs((r.get("alt") or 0) - (s.get("alt") or 0)) <= DZ_M]
    return V


def curva_normal(N, mes):
    """N: json normal/<cod>.json → serie de 24 medias por hora UTC (o None)."""
    try:
        m = N["vars"]["Ts"]["mes"][str(mes)]
        return np.array([m[str(h)][0] for h in range(24)], dtype=float)
    except Exception:
        return None


def _r(a, b):
    ok = ~(np.isnan(a) | np.isnan(b))
    if ok.sum() < 8 or np.nanstd(a[ok]) < 1e-6 or np.nanstd(b[ok]) < 1e-6:
        return np.nan
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def zb2(t, x):
    """Suavidad sobre la serie cruda de 24 h (t en minutos desde el inicio)."""
    if len(x) < 30:
        return "·", "pocos datos"
    dt = np.diff(t); d = np.diff(x)
    lim = np.where(dt <= 2, 2.0, np.where(dt <= 10, 4.0, np.inf))
    big = np.abs(d) > lim
    if big.any():
        i = int(np.argmax(np.abs(d) * big))
        return "✕", f"cambio de {d[i]:+.1f} °C en {dt[i]:.0f} min"
    # meseta: ≥ 90 min idénticos
    run, best = 0, 0
    for i in range(1, len(x)):
        run = run + dt[i - 1] if x[i] == x[i - 1] else 0
        best = max(best, run)
    if best >= 90:
        return "✕", f"meseta de {best:.0f} min con el mismo valor"
    # dientes de sierra: en 1 h, muchos cambios de signo con saltos ≥ 0,8 °C
    s = pd.Series(d, index=pd.to_timedelta(t[1:], unit="m"))
    alt = (np.sign(d[1:]) * np.sign(d[:-1]) < 0) & (np.abs(d[1:]) >= 0.8) & (np.abs(d[:-1]) >= 0.8)
    if len(alt) and pd.Series(alt.astype(int), index=s.index[1:]).rolling("60min").sum().max() >= 6:
        return "✕", "dientes de sierra (ruido)"
    return "✓", "curva suave"


def evaluar_series(T, HR=None, Td=None, normal=None, vec=None, hist=None, extremo=True):
    """T, HR, Td: Series indexadas por momento (24 h hasta el momento evaluado).
    normal: 24 medias por hora UTC (o None). vec: DataFrame horario (columnas = vecinas ya corregidas por altura).
    hist: diferencia habitual estación − mediana de vecinas de días previos (Series por hora UTC) o None."""
    out = {}
    T = T.dropna()
    if len(T) < 30 or (T.index.max() - T.index.min()) < pd.Timedelta(hours=18):
        return "sin_datos", {"ZB": "· sin datos suficientes"}
    t0 = T.index.min(); tm = ((T.index - t0).total_seconds() / 60).to_numpy(); x = T.to_numpy(dtype=float)
    Th = T.resample("1h").mean()
    # ZB3 primero (ZB1 la usa para explicar formas raras)
    zb3, msg3, r3 = "·", "sin vecinas suficientes", np.nan
    if vec is not None and vec.shape[1] >= 2:
        med = vec.reindex(Th.index).median(axis=1, skipna=True)
        if med.notna().sum() >= 16:
            r3 = _r(Th.to_numpy(), med.to_numpy())
            dif = (Th - med).dropna()
            ref = None
            if hist is not None and len(hist):
                ref = pd.Series([hist.get(h, np.nan) for h in dif.index.hour], index=dif.index)
            dd = (dif - ref).abs() if ref is not None and ref.notna().sum() >= 8 else (dif - dif.median()).abs()
            dd = dd.dropna().sort_values(ascending=False)
            desv = float(dd.iloc[2]) if len(dd) >= 3 else 0.0      # al menos 3 horas apartadas (una hora sola puede ser inversión o brisa)
            der = dif.iloc[-3:].mean() - dif.iloc[:3].mean()
            der_hist = (dif - ref).mean() if ref is not None and ref.notna().sum() >= 8 else 0.0
            if desv > 5:
                zb3, msg3 = "✕", f"se aparta {desv:.1f} °C de su diferencia habitual con las vecinas"
            elif abs(der) > 4:
                zb3, msg3 = "✕", f"deriva {der:+.1f} °C frente a las vecinas en 24 h"
            elif abs(der_hist) > 3:
                zb3, msg3 = "✕", f"deriva {der_hist:+.1f} °C frente a la diferencia habitual de días previos"
            elif r3 >= 0.9:
                zb3, msg3 = "✓", f"r = {r3:.2f} con {vec.shape[1]} vecinas"
            else:
                zb3, msg3 = "·", f"r = {r3:.2f} (no confirma)"
    # ZB1 forma del ciclo diario
    zb1, msg1 = "·", "sin curva típica"
    if normal is not None and Th.notna().sum() >= 18:
        obs = np.array([Th[Th.index.hour == h].mean() for h in range(24)])
        amp_t = np.nanmax(normal) - np.nanmin(normal); amp_o = np.nanmax(obs) - np.nanmin(obs)
        if amp_t > 0 and amp_o < 0.35 * amp_t:
            zb1, msg1 = "·", "día de poca amplitud (nublado o lluvia)"
        else:
            r1 = _r(obs, normal)
            if r1 >= 0.6:
                zb1, msg1 = "✓", f"forma típica (r = {r1:.2f})"
            elif zb3 == "✓":
                zb1, msg1 = "·", f"forma atípica (r = {r1:.2f}) pero las vecinas la acompañan"
            else:
                zb1, msg1 = "✕", f"forma del ciclo atípica (r = {r1:.2f}): máximo a las {int(np.nanargmax(obs))} UTC"
    zb2_, msg2 = zb2(tm, x)
    # ZB4 coherencia interna
    zb4, msg4 = "·", "sin HR"
    if Td is not None and len(Td.dropna()):
        tdx = (Td.reindex(T.index) - T).max()
        if tdx > 0.5:
            zb4, msg4 = "✕", f"Td supera a T en {tdx:.1f} °C"
    if zb4 == "·" and HR is not None and HR.dropna().size >= 30:
        Hh = HR.resample("1h").mean().reindex(Th.index)
        if np.nanstd(Hh) < 1 and np.nanmax(Th) - np.nanmin(Th) > 3:
            zb4, msg4 = "✕", "HR no se mueve mientras T cambia (HR pegada)"
        else:
            r4 = _r(np.diff(Th.to_numpy()), np.diff(Hh.to_numpy()))
            zb4, msg4 = ("✓", f"HR acompaña a T (r = {r4:.2f})") if r4 <= -0.3 else ("·", f"HR no confirma (r = {r4:.2f})")
    marcas = {"ZB1": f"{zb1} {msg1}", "ZB2": f"{zb2_} {msg2}", "ZB3": f"{zb3} {msg3}", "ZB4": f"{zb4} {msg4}"}
    if zb2_ == "✕" or zb3 == "✕":
        ver = "error_sensor" if extremo else ("sensor_degradado" if zb2_ == "✕" else "error_sensor")
    elif zb1 == "✕" or zb4 == "✕":
        ver = "sin_efecto" if extremo else "sensor_degradado"
    elif zb3 == "✓" and zb2_ == "✓" and zb1 in "✓·" and zb4 in "✓·":
        ver = "extremo_real" if extremo else "sin_efecto"
    else:
        ver = "sin_efecto"
    return ver, marcas


class C3T:
    """Evalúa una estación en un momento con los datos de la rama datos (ema/… y normal/…)."""

    def __init__(self, raiz):
        self.raiz = Path(raiz)
        E = pd.read_json(self.raiz / "estaciones.json", dtype={"codigo": str}); E["codigo"] = E["codigo"].astype(str)
        self.E = E; self.alt = E.set_index("codigo")["alt"].to_dict(); self.V = vecinas_c3t(E); self._n = {}

    def normal(self, cod, mes):
        if cod not in self._n:
            f = self.raiz / f"normal/{cod}.json"
            self._n[cod] = json.loads(f.read_text()) if f.exists() else None
        return curva_normal(self._n[cod], mes) if self._n[cod] else None

    def cargar(self, d0, d1):
        fr = []
        for d in pd.date_range(pd.Timestamp(d0).floor("D"), pd.Timestamp(d1).floor("D")):
            for h in range(24):
                f = self.raiz / f"ema/{d:%Y/%m/%d}/{h:02d}.csv.gz"
                if f.exists():
                    try:
                        fr.append(pd.read_csv(f, dtype={"codigo": str}, usecols=lambda c: c in ("codigo", "momento", "T", "Td", "HR")))
                    except Exception:
                        pass
        D = pd.concat(fr, ignore_index=True); D["momento"] = pd.to_datetime(D["momento"])
        return D.drop_duplicates(["codigo", "momento"]).sort_values(["codigo", "momento"])

    def evaluar(self, cod, momento, D=None, extremo=True):
        m = pd.Timestamp(momento)
        D = self.cargar(m - pd.Timedelta(days=7), m) if D is None else D
        return evaluar_en(D, cod, m, self.V, self.alt, self.normal(cod, m.month), extremo)


def preparar_horario(D, alt):
    """Pivote horario de T ya corregida a nivel del mar (para restar alturas al comparar)."""
    H = D.set_index("momento").groupby("codigo")["T"].resample("1h").mean().unstack(0)
    return H


def evaluar_en(D, cod, m, V, alt, normal, extremo=True, H=None, serie=None):
    """serie: DataFrame propio (T, HR, Td) ya recortado/inyectado para la estación (si no, se toma de D)."""
    m = pd.Timestamp(m); w0 = m - pd.Timedelta(hours=24)
    if serie is None:
        g = D[D["codigo"] == cod].set_index("momento")
        serie = g.loc[w0:m]
    if H is None:
        H = preparar_horario(D[D["momento"] >= m - pd.Timedelta(days=8)], alt)
    a0 = alt.get(cod) or 0
    vs = [v for v in V.get(cod, []) if v in H.columns]
    vec = pd.DataFrame({v: H[v] + LAPSE * (a0 - (alt.get(v) or 0)) for v in vs}) if vs else None
    hist = None
    if vec is not None and cod in H:
        prev = H[cod].loc[m - pd.Timedelta(days=7):w0]
        medp = vec.loc[m - pd.Timedelta(days=7):w0].median(axis=1)
        dp = (prev - medp).dropna()
        if len(dp) >= 48:
            hist = dp.groupby(dp.index.hour).median().to_dict()
        vec = vec.loc[w0:m]
    return evaluar_series(serie["T"], serie.get("HR"), serie.get("Td"), normal, vec, hist, extremo)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--datos", default="datos"); ap.add_argument("--cod", required=True); ap.add_argument("--momento", required=True)
    a = ap.parse_args()
    v, mk = C3T(a.datos).evaluar(a.cod, a.momento)
    print(v); [print(" ", k, x) for k, x in mk.items()]
