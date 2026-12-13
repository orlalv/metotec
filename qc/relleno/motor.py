"""Motor de estimación de Tmáx y Tmín diarias en una estación, a partir de sus vecinas.

Datos: historia diaria de agrometeorologia.cl (<carpeta>/TA_MAX/AAAA.json.gz, <carpeta>/TA_MIN/AAAA.json.gz; {id: {"AAAA-MM-DD": [valor, %datos]}})
y coordenadas de cada estación (coordenadas.json: id, lat, lon, alt). Día en UTC−4 fijo (como entrega el sitio).

Método (el mismo de la herramienta web de prueba):
  1. Anomalía = valor − ciclo anual de la estación (constante + 2 armónicos).
  2. Vecinas: a ≤100 km, |Δaltura| ≤500 m, ≥365 días en común, ordenadas por correlación de anomalías.
  3. Estimación: regresión lineal múltiple de la anomalía de la estación sobre la de hasta K vecinas (r ≥ RMIN) que tengan dato ese día.
     Valor = ciclo anual + anomalía estimada. Error = desviación residual del ajuste.
  4. Respaldo: si no hay vecinas buenas y el hueco es de 1–2 días, interpolación lineal de anomalías (error mayor).
Un valor estimado nunca reemplaza a uno observado, y las estimaciones no se usan como vecinas de otras.
"""
import datetime, gzip, json
from pathlib import Path
import numpy as np

RANGO = {"tmax": (-30.0, 50.0), "tmin": (-40.0, 40.0)}
ARCH = {"tmax": "TA_MAX", "tmin": "TA_MIN"}
RADIO_KM, DALT_M, MIN_COMUN = 100.0, 500.0, 365
# Multiplicadores del error (σ) para el rango; calibrados escondiendo ~57.000 días reales de estaciones DMC (cobertura real 80 % y 95 %).
K80, K95 = 1.05, 1.9


def _base(doy):
    w = 2 * np.pi * doy / 365.25
    return np.stack([np.ones_like(w), np.sin(w), np.cos(w), np.sin(2 * w), np.cos(2 * w)], 1)


class Red:
    def __init__(self, carpeta, coordenadas, desde="2020-01-01", hasta=None, min_pct=80.0):
        carpeta = Path(carpeta)
        C = {c["id"]: c for c in json.load(open(coordenadas, encoding="utf-8")) if c.get("lat") is not None}
        self.d0 = np.datetime64(desde)
        hasta = np.datetime64(hasta) if hasta else np.datetime64(datetime.date.today())
        self.nd = int((hasta - self.d0).astype(int)) + 1
        self.fechas = self.d0 + np.arange(self.nd).astype("timedelta64[D]")
        self.ids = sorted(C)
        self.meta = {i: C[i] for i in self.ids}
        self.pos = {i: k for k, i in enumerate(self.ids)}
        S = len(self.ids)
        self.lat = np.array([C[i]["lat"] for i in self.ids]); self.lon = np.array([C[i]["lon"] for i in self.ids])
        self.esRA = np.array([i.startswith("RA-") for i in self.ids])
        self.alt = np.array([C[i].get("alt") or 0.0 for i in self.ids])
        self.X = {v: np.full((S, self.nd), np.nan) for v in RANGO}
        a0, a1 = int(str(self.d0)[:4]), int(str(hasta)[:4])
        for v in RANGO:
            for y in range(a0, a1 + 1):
                f = carpeta / ARCH[v] / f"{y}.json.gz"
                if not f.exists():
                    continue
                for ident, dias in json.load(gzip.open(f)).items():
                    if ident not in self.pos:
                        continue
                    for d, x in dias.items():
                        try:
                            datetime.date.fromisoformat(d)
                        except ValueError:
                            continue
                        val, pct = x[0], x[1]
                        if val is None or (pct is not None and pct < min_pct) or not RANGO[v][0] <= val <= RANGO[v][1]:
                            continue
                        j = int((np.datetime64(d) - self.d0).astype(int))
                        if 0 <= j < self.nd:
                            self.X[v][self.pos[ident], j] = val
        doy = ((self.fechas - self.fechas.astype("datetime64[Y]")).astype(int) + 1).astype(float)
        self.B = _base(doy)
        p = np.pi / 180
        dl = (self.lat[:, None] - self.lat[None]) * p / 2; dn = (self.lon[:, None] - self.lon[None]) * p / 2
        h = np.sin(dl) ** 2 + np.cos(self.lat[:, None] * p) * np.cos(self.lat[None] * p) * np.sin(dn) ** 2
        self.dist = 12742 * np.arcsin(np.sqrt(h))
        self.dalt = self.alt[None] - self.alt[:, None]
        self.coef, self.A, self.R, self.N, self.sdI = {}, {}, {}, {}, {}
        for v in RANGO:
            self._preparar(v)
        self._fit = {}

    def _preparar(self, v):
        X = self.X[v]; S = len(X)
        C = np.full((S, 5), np.nan); A = np.full_like(X, np.nan); sdI = np.full(S, np.nan)
        for s in range(S):
            ok = ~np.isnan(X[s])
            if ok.sum() < 365:
                continue
            c = np.linalg.lstsq(self.B[ok], X[s, ok], rcond=None)[0]
            C[s] = c; A[s] = X[s] - self.B @ c
            a = A[s]; e = a[1:-1] - 0.5 * (a[:-2] + a[2:]); e = e[~np.isnan(e)]
            if len(e) > 30:
                sdI[s] = np.sqrt(np.mean(e ** 2))
        M = (~np.isnan(A)).astype(float); Z = np.nan_to_num(A)
        n = M @ M.T; sx = Z @ M.T; sxx = (Z ** 2) @ M.T; sxy = Z @ Z.T
        with np.errstate(invalid="ignore", divide="ignore"):
            cov = sxy - sx * sx.T / n; vx = sxx - sx ** 2 / n; vy = vx.T
            R = cov / np.sqrt(vx * vy)
        self.coef[v], self.A[v], self.R[v], self.N[v], self.sdI[v] = C, A, R, n, sdI
        self.sdA = getattr(self, "sdA", {}); self.sdA[v] = np.nanstd(A, axis=1)

    def vecinas(self, v, s, radio=RADIO_KM, dalt=DALT_M):
        ok = (self.dist[s] <= radio) & (np.abs(self.dalt[s]) <= dalt) & (self.N[v][s] >= MIN_COMUN) & ~np.isnan(self.R[v][s])
        ok[s] = False
        ok &= self.esRA == False
        idx = np.where(ok)[0]
        return idx[np.argsort(-self.R[v][s, idx])]

    def _ajuste(self, v, s, js, excl=None, clave=None):
        k = (v, s, js, clave)
        if k in self._fit:
            return self._fit[k]
        y = self.A[v][s]; Xv = self.A[v][list(js)].T
        m = ~np.isnan(y) & ~np.isnan(Xv).any(1)
        if excl is not None:
            m &= ~excl
        res = None
        if m.sum() >= MIN_COMUN:
            D = np.c_[np.ones(m.sum()), Xv[m]]
            cf = np.linalg.lstsq(D, y[m], rcond=None)[0]
            r = y[m] - D @ cf
            res = (cf, float(np.sqrt(np.sum(r ** 2) / max(1, m.sum() - D.shape[1]))))
        self._fit[k] = res
        return res

    def _rango(self, valor, err):
        return dict(rango80=(valor - K80 * err, valor + K80 * err), rango95=(valor - K95 * err, valor + K95 * err))

    def estimar(self, v, ident, fecha, excl=None, clave=None, niveles=(1, 2, 3, 4, 5, 6), **kw):
        """Estimación por niveles de confianza; entre los niveles disponibles se queda con el de menor error.
        1 alta: vecinas r >= 0,80 (100 km, ±500 m)
        2 media: vecinas 0,60 <= r < 0,80 (100 km, ±500 m)
        3 baja: vecinas r >= 0,50 hasta 200 km y ±1.000 m (la anomalía ya descuenta la diferencia de altura)
        4 reanálisis: regresión sobre la anomalía de ERA5-Land (o ERA5) en el punto de la estación
        5 hueco corto: interpolación de la anomalía en huecos de 1–2 días (sirve a estaciones aisladas)
        6 mínima: valor típico de la estación para ese día del año (ciclo anual); error = desviación de sus anomalías."""
        s = self.pos[ident]; d = int((np.datetime64(fecha) - self.d0).astype(int))
        if not 0 <= d < self.nd or np.isnan(self.coef[v][s, 0]):
            return None
        cand = []
        for nv, extra in ((1, dict(rmin=0.80, imax=0)), (5, dict(rmin=9.0, imax=2)), (2, dict(rmin=0.60, imax=0)), (3, dict(rmin=0.50, imax=0, radio=200.0, dalt=1000.0))):
            if nv in niveles:
                r = self._estimar1(v, ident, fecha, excl=excl, clave=clave, **{**kw, **extra})
                if r: cand.append(dict(r, nivel=nv))
        j = self.pos.get("RA-" + ident)
        if 4 in niveles and j is not None and not np.isnan(self.A[v][j, d]):
            aj = self._ajuste(v, s, (j,), excl, clave)
            if aj:
                cf, sg = aj; clim = float(self.B[d] @ self.coef[v][s]); val = clim + cf[0] + cf[1] * self.A[v][j, d]
                cand.append(dict(valor=val, error=sg, **self._rango(val, sg), metodo="reanálisis", vecinas=[(self.ids[j], float(self.R[v][s, j]), float(self.X[v][j, d]))], nivel=4))
        if 6 in niveles and not np.isnan(self.sdA[v][s]):
            clim = float(self.B[d] @ self.coef[v][s]); e = float(self.sdA[v][s])
            cand.append(dict(valor=clim, error=e, **self._rango(clim, e), metodo="ciclo anual", vecinas=[], nivel=6))
        return min(cand, key=lambda c: (c["error"], c["nivel"])) if cand else None

    def _estimar1(self, v, ident, fecha, k=3, rmin=0.80, imax=2, excl=None, clave=None, radio=RADIO_KM, dalt=DALT_M):
        """Estima el valor de v ('tmax'|'tmin') en la estación `ident` el día `fecha` (aaaa-mm-dd), sin mirar el dato observado de ese día
        si `excl` lo marca. Devuelve dict(valor, error, metodo, vecinas) o None."""
        s = self.pos[ident]; d = int((np.datetime64(fecha) - self.d0).astype(int))
        if not 0 <= d < self.nd or np.isnan(self.coef[v][s, 0]):
            return None
        clim = float(self.B[d] @ self.coef[v][s])
        disp = [j for j in self.vecinas(v, s, radio, dalt) if self.R[v][s, j] >= rmin and not np.isnan(self.A[v][j, d])][:k]
        while disp:
            aj = self._ajuste(v, s, tuple(disp), excl, clave)
            if aj:
                cf, sg = aj
                an = cf[0] + sum(cf[t + 1] * self.A[v][j, d] for t, j in enumerate(disp))
                return dict(valor=clim + an, error=sg, **self._rango(clim + an, sg), metodo="vecinas", vecinas=[(self.ids[j], float(self.R[v][s, j]), float(self.X[v][j, d])) for j in disp])
            disp.pop()
        a = self.A[v][s]
        if excl is not None:
            a = np.where(excl, np.nan, a)
        l, r = d - 1, d + 1
        while l >= 0 and np.isnan(a[l]): l -= 1
        while r < self.nd and np.isnan(a[r]): r += 1
        if l >= 0 and r < self.nd and 1 <= r - l - 1 <= imax and not np.isnan(self.sdI[v][s]):
            an = a[l] + (a[r] - a[l]) * (d - l) / (r - l)
            e = float(self.sdI[v][s] * np.sqrt(r - l - 1))
            return dict(valor=clim + an, error=e, **self._rango(clim + an, e), metodo="interpolación", vecinas=[])
        return None

    def consulta(self, v, ident, fecha, **kw):
        """Valor de la extrema: observado si existe; si no, estimado con su error y de dónde sale."""
        s = self.pos[ident]; d = int((np.datetime64(fecha) - self.d0).astype(int))
        if 0 <= d < self.nd and not np.isnan(self.X[v][s, d]):
            return dict(valor=float(self.X[v][s, d]), error=None, metodo="observado", vecinas=[])
        return self.estimar(v, ident, fecha, **kw)
