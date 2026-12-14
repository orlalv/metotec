/* Gráficos y tablas del Super automático.
   - SG.alerta(box, e, H, grp, hora): gráficos de 24 h (minutario) de la variable de una alerta, con las alertas marcadas, y la tabla (cada 30 min o minuto a minuto ±30 min de la alerta).
   - SG.estacion(box, e, periodo): pestaña «Estación»: Hora (24 h por minuto), Día (2 días por hora), Semana (7 días por hora), Mes y Año (valores diarios).
   Fuentes: /api/minutarios (archivo horario de la rama «datos», desde el 8/11/2026) y datos/diario/AAAA/MM.json (resumen diario que arma el control en cada pasada). */
(function(){
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);
const RAW = "/api/datosraw?p=";   // mismo dominio: algunas redes bloquean raw.githubusercontent.com
const V = {T: ["Ts", "°C", "#e7b03b"], Td: ["Td", "°C", "#5aa9e6"], HR: ["HR", "%", "#5aa9e6"], P_est: ["QFE", "hPa", "#e7b03b"], P_mar: ["QFF", "hPa", "#5aa9e6"], ff10: ["Viento 10 min", "kt", "#e7b03b"], fx10: ["Racha", "kt", "#e5534b"],
  dd10: ["Dirección", "°", "#5aa9e6"], rr1m: ["Agua caída 1 min", "mm", "#5aa9e6"], rr6: ["RRR6 informada", "mm", "#e7b03b"], Tn12: ["Tn12 (mínima 12 h)", "°C", "#5aa9e6"], Tx12: ["Tx12 (máxima 12 h)", "°C", "#e5534b"],
  rrh: ["Agua caída (suma)", "mm", "#5aa9e6"],
  tmin: ["Ts mínima", "°C", "#5aa9e6"], tmax: ["Ts máxima", "°C", "#e5534b"], tmed: ["Ts media", "°C", "#e7b03b"], hrmed: ["HR media", "%", "#5aa9e6"], pest: ["QFE medio", "hPa", "#e7b03b"], pmar: ["QFF medio", "hPa", "#5aa9e6"],
  ffmax: ["Viento máx.", "kt", "#e7b03b"], fxmax: ["Racha máx.", "kt", "#e5534b"], rr: ["Agua caída del día", "mm", "#5aa9e6"]};
const GR = {tem: ["Temperaturas", [["T", "Td"], ["HR"]]], pre: ["Presiones", [["P_est"], ["P_mar"]]], vie: ["Viento", [["ff10", "fx10"], ["dd10"]]], pp: ["Agua caída", [["rr1m"], ["rr6"]]], ext: ["Extremas", [["T", "Tn12", "Tx12"]]]};
const f2 = v => v == null ? "—" : (Math.round(v * 100) / 100).toString();
const iso = t => new Date(t).toISOString().slice(0, 13);

// ---------------------------------------------------------------- datos
const CM = new Map();
async function minuto(cod, a, b){            // filas minutarias entre a y b (ms), en tramos de 48 h
  const k = `${cod}|${iso(a)}|${iso(b)}`; if (CM.has(k)) return CM.get(k);
  const tramos = []; for (let t = a; t < b; t += 48 * 3600e3) tramos.push([t, Math.min(t + 48 * 3600e3, b)]);
  const p = Promise.all(tramos.map(async ([x, y]) => { const r = await fetch(`/api/minutarios?cod=${cod}&desde=${iso(x)}&hasta=${iso(y)}`, {cache: "no-store"}); if (!r.ok) throw new Error(r.status); return r.json(); })).then(R => {
    const F = new Map();
    R.forEach(j => { const cab = (j.cab || "").split(","); (j.filas || []).forEach(l => { const v = l.split(","), o = {t: Date.parse(v[1].replace(" ", "T") + "Z")}; cab.forEach((c, i) => { if (i > 1) o[c] = v[i] === "" ? null : +v[i]; }); F.set(o.t, o); }); });
    return [...F.values()].filter(o => o.t > a && o.t <= b).sort((p, q) => p.t - q.t); });
  CM.set(k, p); p.catch(() => CM.delete(k)); return p;
}
function porHora(F){                           // un valor por hora: el del minuto 00 (o el primero), lluvia sumada, racha máxima
  const G = new Map(); F.forEach(o => { const h = Math.floor(o.t / 3600e3) * 3600e3; (G.get(h) || G.set(h, []).get(h)).push(o); });
  return [...G.entries()].map(([h, L]) => { const pr = L.find(o => new Date(o.t).getUTCMinutes() === 0) || L[0], o = {...pr, t: h};
    o.rrh = L.some(x => x.rr1m != null) ? Math.round(L.reduce((a, x) => a + (x.rr1m || 0), 0) * 10) / 10 : null; o.fx10 = Math.max(...L.map(x => x.fx10 ?? -1)); if (o.fx10 < 0) o.fx10 = null; return o; }).sort((a, b) => a.t - b.t);
}
const CD = new Map();
async function diarios(cod, a, b){             // valores diarios (resumen del control) entre a y b (ms)
  const meses = []; for (let d = new Date(Date.UTC(new Date(a).getUTCFullYear(), new Date(a).getUTCMonth(), 1)); d.getTime() <= b; d = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1))) meses.push(d.toISOString().slice(0, 7).replace("-", "/"));
  const out = [];
  await Promise.all(meses.map(async m => { if (!CD.has(m)) CD.set(m, fetch(`${RAW}diario/${m}.json`).then(r => r.ok ? r.json() : null).catch(() => null)); }));
  for (const m of meses){ const M = await CD.get(m); if (!M) continue;
    Object.entries(M.dias || {}).forEach(([d, E]) => { const v = E[cod]; if (!v) return; const t = Date.parse(d + "T12:00:00Z"); if (t < a || t > b) return; const o = {t}; M.campos.forEach((c, i) => o[c] = v[i]); out.push(o); }); }
  return out.sort((x, y) => x.t - y.t);
}

// ---------------------------------------------------------------- dibujo
(function(){ const st = document.createElement("style"); st.textContent = `.supgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(470px,1fr));gap:12px;margin-bottom:10px}
.supch{position:relative;background:var(--panel);border:1px solid var(--bd);border-radius:10px;padding:8px 10px 4px}.supch h5{margin:0 0 2px;font:700 13px var(--titulo,inherit);display:flex;flex-wrap:wrap;gap:4px 14px;align-items:baseline}
.supch .sgb{position:absolute;top:6px;right:8px;display:flex;gap:4px}.supch .sgb button{background:transparent;border:1px solid var(--bd);color:var(--mu);border-radius:6px;padding:1px 7px;font-size:13px;cursor:pointer}.supch .sgb button:hover{color:var(--tx);border-color:var(--mu)}
.sgmodal{position:fixed;inset:0;background:#000b;z-index:9999;display:flex;align-items:center;justify-content:center;padding:24px}.sgmodal .supch{width:min(1200px,96vw);padding:14px 16px 8px}.sgmodal .supch .sgb .ab{display:none}
.supch h5 small{font:500 11.5px inherit;color:var(--mu)}.supch h5 i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:-1px}.supch svg{display:block;width:100%;height:auto;cursor:crosshair}
.sgtip{position:absolute;pointer-events:none;background:var(--panel);border:1px solid var(--oro);border-radius:8px;padding:5px 9px;font-size:12px;line-height:1.45;white-space:nowrap;z-index:6;box-shadow:0 4px 14px rgba(0,0,0,.35)}.sgtip b{display:block;color:var(--oro);margin-bottom:1px}
.supkpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin:6px 0 12px}.supkpi div{background:var(--panel);border:1px solid var(--bd);border-radius:10px;padding:8px 12px}.supkpi b{display:block;font:700 19px var(--titulo,inherit)}.supkpi span{font-size:12px;color:var(--mu)}`; document.head.appendChild(st); })();
const CH = new Map(); let CHN = 0;
function ticks(lo, hi, n = 5){                 // marcas "redondas" del eje y
  const paso0 = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(paso0))), f = paso0 / mag, paso = (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag, T = [];
  for (let v = Math.ceil(lo / paso) * paso; v <= hi + 1e-9; v += paso) T.push(Math.round(v / paso) * paso);
  return {T, paso};
}
// línea suavizada: media móvil centrada cuando hay muchos minutos y curva cuadrática por los puntos medios
function suave(P, v, x, y){
  if (!P.length) return "";
  if (/^rr/.test(v)) return "M" + P.map(r => `${x(r.t).toFixed(1)},${y(r[v]).toFixed(1)}`).join("L");      // la lluvia no se suaviza: son pulsos del pluviómetro
  const m = 1, h = 0;        // sin media móvil: el suavizado solo redondea la línea, no esconde los picos
  const Q = m > 1 ? P.map((r, i) => { let s = 0, n = 0; for (let j = Math.max(0, i - h); j <= Math.min(P.length - 1, i + h); j++){ s += P[j][v]; n++; } return [x(r.t), y(s / n)]; }) : P.map(r => [x(r.t), y(r[v])]);
  let d = `M${Q[0][0].toFixed(1)},${Q[0][1].toFixed(1)}`;
  for (let i = 1; i < Q.length; i++){ const a = Q[i - 1], b = Q[i]; d += `Q${a[0].toFixed(1)},${a[1].toFixed(1)} ${((a[0] + b[0]) / 2).toFixed(1)},${((a[1] + b[1]) / 2).toFixed(1)}`; }
  return d + `L${Q[Q.length - 1][0].toFixed(1)},${Q[Q.length - 1][1].toFixed(1)}`;
}
function linea(F, vs, o = {}){
  const W = 640, Ht = 240, mi = 54, md = 16, mt = 14, mb = 28; if (!F.length) return "";
  const t0 = F[0].t, t1 = F[F.length - 1].t, x = t => mi + (t - t0) / ((t1 - t0) || 1) * (W - mi - md);
  const otros = (o.barras ? [] : o.otros || []).filter(q => q.F && q.F.length);
  const Z = F.flatMap(r => vs.map(v => r[v]).filter(y => y != null)).concat(otros.flatMap(q => q.F.map(r => r[vs[0]]).filter(y => y != null))); if (!Z.length) return "";
  // escala ajustada a las vecinas: si la estación está muy lejos de ellas (error grosero), no se deja que aplaste el gráfico
  let fuera = null, Zs = Z;
  if (otros.length && !o.cero && vs.length === 1){
    const N = otros.flatMap(q => q.F.map(r => r[vs[0]]).filter(y => y != null)), S = F.map(r => r[vs[0]]).filter(y => y != null);
    if (N.length > 5 && S.length){
      const nlo = Math.min(...N), nhi = Math.max(...N), sp = Math.max(nhi - nlo, 2), dentro = S.filter(y => y >= nlo - 3 * sp && y <= nhi + 3 * sp);
      if (dentro.length < S.length * .5){ const med = [...S].sort((a, b) => a - b)[Math.floor(S.length / 2)]; fuera = {med, abajo: med < nlo, ref: (nlo + nhi) / 2}; Zs = N.concat(dentro); }
    }
  }
  let lo = Math.min(...Zs), hi = Math.max(...Zs); if (o.cero) lo = Math.min(0, lo); if (hi - lo < 1e-6){ lo -= 1; hi += 1; } const pad = (hi - lo) * .1; if (!o.cero) lo -= pad; hi += pad;
  const y = v => mt + (1 - (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * (Ht - mt - mb), tk = ticks(lo, hi), dec = tk.paso < 1 ? (tk.paso < .1 ? 2 : 1) : 0;
  const ejes = tk.T.map(v => `<line x1="${mi}" x2="${W - md}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--bd)" stroke-width=".6" stroke-dasharray="${v === 0 ? "0" : "2 3"}"/><text x="${mi - 6}" y="${(y(v) + 3.5).toFixed(1)}" text-anchor="end" font-size="11" fill="var(--mu)">${v.toFixed(dec)}</text>`).join("");
  const largo = (t1 - t0) / 864e5, paso = largo <= 1.2 ? 3 * 3600e3 : largo <= 3 ? 6 * 3600e3 : largo <= 9 ? 864e5 : largo <= 40 ? 5 * 864e5 : 30 * 864e5, ej = [];
  for (let t = Math.ceil(t0 / paso) * paso; t <= t1; t += paso) ej.push(t);
  const etq = t => { const d = new Date(t).toISOString(); return largo <= 3 ? (d.slice(11, 13) === "00" && largo > 1.2 ? d.slice(8, 10) + "/" + d.slice(5, 7) : d.slice(11, 13) + "h") : d.slice(8, 10) + "/" + d.slice(5, 7); };
  const eje = ej.map(t => `<line x1="${x(t).toFixed(1)}" x2="${x(t).toFixed(1)}" y1="${mt}" y2="${Ht - mb}" stroke="var(--bd)" stroke-width=".4"/><text x="${x(t).toFixed(1)}" y="${Ht - 9}" text-anchor="middle" font-size="11" fill="var(--mu)">${etq(t)}</text>`).join("");
  const bw = Math.max(2, (W - mi - md) / Math.max(F.length, 1) * .72), y0 = y(Math.max(lo, 0));
  const dib = vs.map(v => { const c = V[v][2], P = F.filter(r => r[v] != null);
    if (o.barras) return P.map(r => `<rect x="${(x(r.t) - bw / 2).toFixed(1)}" y="${y(r[v]).toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0, y0 - y(r[v])).toFixed(1)}" fill="${c}" opacity=".85"/>`).join("");
    if (!P.length) return "";
    const pts = P.map(r => `${x(r.t).toFixed(1)},${y(r[v]).toFixed(1)}`), area = vs.length === 1 ? `<polygon points="${x(P[0].t).toFixed(1)},${y0.toFixed(1)} ${pts.join(" ")} ${x(P[P.length - 1].t).toFixed(1)},${y0.toFixed(1)}" fill="${c}" opacity=".13"/>` : "";
    return area + `<path fill="none" stroke="${c}" stroke-width="1.2" stroke-linejoin="round" d="${suave(P, v, x, y)}"/>`; }).join("");
  const ext = o.barras ? "" : (() => { const v = vs[0], P = F.filter(r => r[v] != null); if (!P.length) return ""; const mn = P.reduce((a, r) => r[v] < a[v] ? r : a), mx = P.reduce((a, r) => r[v] > a[v] ? r : a);
    const m = (r, up) => `<circle cx="${x(r.t).toFixed(1)}" cy="${y(r[v]).toFixed(1)}" r="3" fill="${V[v][2]}" stroke="var(--panel)" stroke-width="1"/><text x="${Math.min(Math.max(x(r.t), mi + 14), W - md - 14).toFixed(1)}" y="${(y(r[v]) + (up ? -7 : 14)).toFixed(1)}" text-anchor="middle" font-size="10.5" font-weight="700" fill="${V[v][2]}">${r[v].toFixed(dec > 0 ? 1 : 0)}</text>`;
    return (mx === mn ? "" : m(mx, true) + m(mn, false)); })();
  const dibO = otros.map(q => { const P = q.F.filter(r => r[vs[0]] != null && r.t >= t0 && r.t <= t1); return P.length ? `<path fill="none" stroke="${q.color}" stroke-width="1" stroke-opacity=".85" stroke-linejoin="round" d="${suave(P, vs[0], x, y)}"/>` : ""; }).join("");
  const mk = (o.marcas || []).filter(t => t >= t0 && t <= t1).map(t => `<line x1="${x(t).toFixed(1)}" x2="${x(t).toFixed(1)}" y1="${mt}" y2="${Ht - mb}" stroke="#e5534b" stroke-width="1.4" stroke-dasharray="4 3"/>`).join("") + (o.sel && o.sel >= t0 && o.sel <= t1 ? `<line x1="${x(o.sel).toFixed(1)}" x2="${x(o.sel).toFixed(1)}" y1="${mt}" y2="${Ht - mb}" stroke="var(--oro)" stroke-width="2.4"/>` : "");
  let extra = "", dh = 0;
  if (fuera){ const yy = fuera.abajo ? Ht - mb - 6 : mt + 12;
    extra += `<rect x="${mi}" y="${(fuera.abajo ? Ht - mb - 20 : mt).toFixed(1)}" width="${W - mi - md}" height="20" fill="#e5534b" opacity=".16"/><text x="${(mi + W - md) / 2}" y="${yy.toFixed(1)}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#e5534b">${fuera.abajo ? "▼" : "▲"} la estación está fuera de escala: ≈ ${fuera.med.toFixed(dec > 0 ? 1 : 0)} ${V[vs[0]][1]} (vecinas ≈ ${fuera.ref.toFixed(0)})</text>`; }
  if (otros.length && !o.barras && vs.length === 1){      // panel de diferencia con la mediana de las vecinas
    const v = vs[0], k = t => Math.round(t / 6e5), M = new Map();
    otros.forEach(q => q.F.forEach(r => { if (r[v] != null){ const kk = k(r.t); (M.get(kk) || M.set(kk, []).get(kk)).push(r[v]); } }));
    const D = F.filter(r => r[v] != null && M.has(k(r.t))).map(r => { const L = M.get(k(r.t)).sort((a, b) => a - b); return {t: r.t, d: r[v] - L[Math.floor(L.length / 2)]}; });
    if (D.length > 3){ dh = 84; const y1 = Ht + 18, y2 = Ht + dh - 6, dl = Math.min(0, ...D.map(r => r.d)), du = Math.max(0, ...D.map(r => r.d)), rg = (du - dl) || 1, yd = d => y2 - (d - dl) / rg * (y2 - y1);
      const pts = D.map(r => `${x(r.t).toFixed(1)},${yd(r.d).toFixed(1)}`).join(" "), last = D[D.length - 1].d;
      extra += `<line x1="${mi}" x2="${W - md}" y1="${yd(0).toFixed(1)}" y2="${yd(0).toFixed(1)}" stroke="var(--mu)" stroke-width=".8" stroke-dasharray="3 3"/><polyline points="${pts}" fill="none" stroke="#e5534b" stroke-width="1.4"/><text x="${mi}" y="${(y1 - 6).toFixed(1)}" font-size="10.5" fill="var(--mu)">diferencia con la mediana de las vecinas (${V[v][1]}) · ahora ${last >= 0 ? "+" : ""}${last.toFixed(1)}</text><text x="${mi - 6}" y="${(yd(0) + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="var(--mu)">0</text>`; }
  }
  const id = "c" + (++CHN); CH.set(id, {otros, F, vs, W, mi, md, t0, t1, mt, Ht, mb, y, x, lo, hi, dia: o.dia});
  if (CH.size > 80) CH.delete(CH.keys().next().value);
  return `<div class="supch" data-id="${id}"><div class="sgb"><button class="ab" data-sgz title="Ampliar">⤢</button><button data-sgd title="Descargar imagen (PNG)">⬇</button></div><h5 style="padding-right:70px">${vs.map(v => `<span><i style="background:${V[v][2]}"></i>${esc(V[v][0])} <small>(${V[v][1]})</small></span>`).join("")}${otros.map(q => `<span><i style="background:${q.color}"></i>${esc(q.nom)} <small>(${esc(V[vs[0]][0])}, punteado)</small></span>`).join("")}${(o.marcas || []).length ? '<small style="color:#e5534b">┆ alerta</small>' : ""}</h5>
    <svg viewBox="0 0 ${W} ${Ht + dh}">${ejes}${eje}${dib}${dibO}${ext}${mk}${extra}<line class="xh" y1="${mt}" y2="${Ht - mb}" stroke="var(--tx)" stroke-width="1" opacity="0" stroke-dasharray="3 3"/><g class="dots"></g></svg><div class="sgtip" hidden></div></div>`;
}
// ampliar / descargar un gráfico
function descargar(box){
  const svg = box.querySelector("svg"), cs = getComputedStyle(box), rs = n => cs.getPropertyValue(n).trim() || "#999";
  const leyenda = [...box.querySelectorAll("h5 span")].map(x => x.textContent.trim()).join("   ");
  let src = new XMLSerializer().serializeToString(svg).replace(/var\((--[\w-]+)\)/g, (_, n) => rs(n)).replace(/<g class="dots">.*?<\/g>/, "");
  const W = 1280, k = W / 640, H = 240 * k + 40, img = new Image();
  img.onload = () => { const c = document.createElement("canvas"); c.width = W; c.height = H; const g = c.getContext("2d");
    g.fillStyle = rs("--panel"); g.fillRect(0, 0, W, H); g.fillStyle = rs("--tx"); g.font = "600 17px sans-serif"; g.fillText(leyenda, 14, 26); g.drawImage(img, 0, 40, W, 240 * k);
    const a = document.createElement("a"); a.download = "grafico_" + (leyenda.split(" ")[0] || "metotec").replace(/[^\w-]/g, "") + ".png"; a.href = c.toDataURL("image/png"); a.click(); };
  img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(src.replace("<svg ", `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${240 * k}" `));
}
function ampliar(box){
  const m = document.createElement("div"); m.className = "sgmodal"; m.innerHTML = box.outerHTML; m.querySelector(".sgtip").hidden = true;
  const x = document.createElement("button"); x.textContent = "✕ Cerrar"; x.title = "Cerrar (Esc)"; x.style.cssText = "color:var(--oro);border-color:var(--oro)"; m.querySelector(".sgb").appendChild(x);
  x.addEventListener("click", () => m.remove());
  m.addEventListener("click", ev => { if (ev.target === m) m.remove(); }); document.body.appendChild(m);
  document.addEventListener("keydown", function f(e){ if (e.key === "Escape"){ m.remove(); document.removeEventListener("keydown", f); } });
}
document.addEventListener("click", ev => { const z = ev.target.closest("[data-sgz]"), d = ev.target.closest("[data-sgd]"); if (!z && !d) return; ev.stopPropagation(); const box = (z || d).closest(".supch"); z ? ampliar(box) : descargar(box); }, true);
const cercano = (F, t) => { let a = 0, b = F.length - 1; if (!F.length) return null; while (b - a > 1){ const m = (a + b) >> 1; (F[m].t < t ? a = m : b = m); } const r = Math.abs(F[a].t - t) <= Math.abs(F[b].t - t) ? F[a] : F[b]; return Math.abs(r.t - t) <= 36 * 3600e3 / 24 ? r : null; };
const COLV = ["#8bd17c", "#c792ea", "#ff9f6b", "#59d0c9", "#f2cc60", "#ff7b9c", "#79c0ff", "#d2a8ff", "#56d364", "#ffa657", "#a5d6ff", "#e3b341"];
const grid = L => `<div class="supgrid">${L.join("")}</div>`;
// al pasar el mouse: línea guía, puntos y recuadro con los valores de ese instante
document.addEventListener("mousemove", ev => {
  const svg = ev.target.closest && ev.target.closest(".supch svg"); if (!svg){ document.querySelectorAll(".supch .sgtip:not([hidden])").forEach(t => { t.hidden = true; const s = t.parentNode.querySelector("svg"); s.querySelector(".xh").setAttribute("opacity", 0); s.querySelector(".dots").innerHTML = ""; }); return; }
  const box = svg.parentNode, c = CH.get(box.dataset.id); if (!c) return;
  const r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) / r.width * c.W, t = c.t0 + (sx - c.mi) / (c.W - c.mi - c.md) * (c.t1 - c.t0);
  let a = 0, b = c.F.length - 1; while (b - a > 1){ const m = (a + b) >> 1; (c.F[m].t < t ? a = m : b = m); }
  const o = Math.abs(c.F[a].t - t) <= Math.abs(c.F[b].t - t) ? c.F[a] : c.F[b], xx = c.x(o.t);
  const xh = svg.querySelector(".xh"); xh.setAttribute("x1", xx); xh.setAttribute("x2", xx); xh.setAttribute("opacity", .7);
  svg.querySelector(".dots").innerHTML = c.vs.filter(v => o[v] != null).map(v => `<circle cx="${xx}" cy="${c.y(o[v])}" r="4" fill="${V[v][2]}" stroke="var(--panel)" stroke-width="1.5"/>`).join("");
  const tip = box.querySelector(".sgtip"); tip.hidden = false;
  tip.innerHTML = `<b>${fecha(o.t, c.dia)}${c.dia ? "" : " UTC"}</b>` + c.vs.map(v => `<span style="color:${V[v][2]}">●</span> ${esc(V[v][0])}: <b style="display:inline;color:var(--tx)">${o[v] == null ? "—" : f2(o[v])} ${V[v][1]}</b>`).join("<br>") +
    (c.otros || []).map(q => { const k = cercano(q.F, o.t); return `<br><span style="color:${q.color}">●</span> ${esc(q.nom)}: <b style="display:inline;color:var(--tx)">${k && k[c.vs[0]] != null ? f2(k[c.vs[0]]) + " " + V[c.vs[0]][1] : "—"}</b>`; }).join("");
  const px = (xx / c.W) * r.width, bw = box.getBoundingClientRect(), left = px + (svg.getBoundingClientRect().left - bw.left);
  tip.style.left = (left + 14 + tip.offsetWidth > bw.width ? left - tip.offsetWidth - 14 : left + 14) + "px"; tip.style.top = "38px";
});
const fecha = (t, dia) => { const s = new Date(t).toISOString(); return dia ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : `${s.slice(8, 10)}/${s.slice(5, 7)} ${s.slice(11, 16)}`; };
// tabla de comparación: la variable principal de la estación contra cada vecina elegida, la mediana de ellas y la diferencia
function tablaCmp(F, v, otros, sel){
  if (!otros.length) return `<p style="font-size:12px;color:var(--mu)">Elija estaciones cercanas arriba para compararlas en la tabla.</p>`;
  const med = a => { const b = a.filter(z => z != null).sort((p, q) => p - q); if (!b.length) return null; const k = b.length >> 1; return b.length % 2 ? b[k] : (b[k - 1] + b[k]) / 2; };
  const filas = F.map(o => { const vs = otros.map(q => { const k = cercano(q.F, o.t); return k && k[v] != null ? k[v] : null; }), m = med(vs), d = o[v] != null && m != null ? o[v] - m : null;
    return `<tr${sel && o.t === sel ? ' style="background:color-mix(in srgb,var(--oro) 18%,transparent)"' : ""}><td style="white-space:nowrap">${fecha(o.t)}</td><td class="n"><b>${f2(o[v])}</b></td>${vs.map(z => `<td class="n">${f2(z)}</td>`).join("")}<td class="n">${f2(m)}</td>
      <td class="n" style="${d != null && Math.abs(d) >= (V[v][1] === "hPa" ? 2 : V[v][1] === "%" ? 15 : 3) ? "color:var(--err);font-weight:700" : ""}">${d == null ? "—" : (d > 0 ? "+" : "") + f2(Math.round(d * 10) / 10)}</td></tr>`; }).join("");
  return `<div style="max-height:300px;overflow:auto"><table class="xtab"><tr><th>UTC</th><th>${esc(V[v][0])} estación <small>(${V[v][1]})</small></th>${otros.map(q => `<th style="color:${q.color}">${esc(q.nom)}</th>`).join("")}<th>Mediana vecinas</th><th>Diferencia</th></tr>${filas}</table></div>`;
}
const tabla = (F, cols, sel, dia) => `<div style="max-height:260px;overflow:auto"><table class="xtab"><tr><th>${dia ? "Día" : "UTC"}</th>${cols.map(v => `<th>${esc(V[v][0])}${V[v][1] ? ` <small>(${V[v][1]})</small>` : ""}</th>`).join("")}</tr>${F.map(o => `<tr${sel && o.t === sel ? ' style="background:color-mix(in srgb,var(--oro) 18%,transparent)"' : ""}><td style="white-space:nowrap">${fecha(o.t, dia)}</td>${cols.map(v => `<td class="n">${f2(o[v])}</td>`).join("")}</tr>`).join("")}</table></div>`;

// estaciones cercanas (con o sin observador) para comparar en los mismos gráficos
// si la alerta trae las vecinas que usó su cálculo (box.dataset.vecx), se muestran esas mismas; si no, las cercanas de la estación
const vecinas = (cod, box) => { if (box && box.dataset.vecx) try { return JSON.parse(box.dataset.vecx); } catch (x) {} return window.supVec ? window.supVec(cod) : []; };
const tope = box => box.dataset.vecx ? COLV.length : 4;
// la variable de la alerta va primero: su gráfico es el que se compara con las vecinas y la tabla muestra esa variable
const ordenar = (G, v) => { if (!v) return G; const i = G.findIndex(L => L.includes(v)); if (i < 0) return G; const L = [v, ...G[i].filter(x => x !== v)]; return [L, ...G.filter((_, j) => j !== i)]; };
function chipsVec(box, e){
  const V2 = vecinas(e.codigo, box), sel = (box.dataset.vec || "").split(",").filter(Boolean); if (!V2.length) return "";
  return `<div class="sgsub" style="align-items:center"><span style="font-size:12px;color:var(--mu)">${box.dataset.vecx ? "Vecinas usadas en el cálculo de la alerta:" : "Comparar con estaciones cercanas:"}</span>${V2.map(v => `<button data-vec="${v.codigo}" class="${sel.includes(v.codigo) ? "on" : ""}" title="${v.obs ? "con observador" : "sin observador"} · ${v.codigo}">${esc(v.nombre)}${v.obs ? " · obs." : ""}</button>`).join("")}</div>`;
}
async function cargarVec(box, e, traer){
  const V2 = vecinas(e.codigo, box), sel = (box.dataset.vec || "").split(",").filter(Boolean).filter(c => V2.some(v => v.codigo === c));
  return Promise.all(sel.map(async (c, i) => ({nom: (V2.find(v => v.codigo === c) || {}).nombre || c, color: COLV[i % COLV.length], F: await traer(c).catch(() => [])})));
}
// ---------------------------------------------------------------- alertas: gráfico de 24 h de la variable de la alerta
async function alerta(box, e, H, grp, hora){
  const fin = Date.parse(((window.supGen && window.supGen()) || new Date().toISOString().slice(0, 19)) + "Z");
  box.dataset.c = e.codigo; box.dataset.g = GR[grp] ? grp : "tem"; if (hora !== undefined) box.dataset.h = hora || "";
  const g = box.dataset.g, sel = box.dataset.h || "", ms = sel ? Date.parse(sel + ":00Z") : null;
  box.innerHTML = `<div class="sgsub">${Object.entries(GR).map(([k, [n]]) => `<button data-sg2="${k}" class="${k === g ? "on" : ""}">${n}</button>`).join("")}</div>${chipsVec(box, e)}<div class="supc" style="color:var(--mu)">Cargando…</div>`;
  let F, otros; try { F = await minuto(e.codigo, fin - 24 * 3600e3, fin); otros = await cargarVec(box, e, c => minuto(c, fin - 24 * 3600e3, fin)); } catch (x) { box.querySelector(".supc").textContent = "No se pudieron leer los datos (" + x.message + ")."; return; }
  if (box.dataset.c !== e.codigo || box.dataset.g !== g) return;
  const c = box.querySelector(".supc"); if (!F.length){ c.textContent = "Sin datos minutarios en las últimas 24 h."; return; }
  const marcas = H.filter(h => h.tipo === g).map(h => Date.parse(h.hora + ":00Z"));
  const GG = ordenar(GR[g][1], box.dataset.var), cols = GG.flat().filter((v, i, a) => a.indexOf(v) === i);
  const filas = ms ? F.filter(o => Math.abs(o.t - ms) <= 30 * 60e3) : F.filter(o => new Date(o.t).getUTCMinutes() % 30 === 0).reverse();
  c.style.color = "";
  c.innerHTML = grid(GG.map(vs => linea(F, vs, {marcas, sel: ms, otros}))) +
    `<div style="font-size:12px;color:var(--mu);margin:4px 0">${ms ? `Minuto a minuto, ±30 min de la alerta ${esc(fecha(ms))} UTC · <a href="#" data-sg2h="">volver a cada 30 min</a>` : "Cada 30 min (haga clic en una alerta para ver minuto a minuto)"}</div>` + tablaCmp(filas, GG[0][0], otros, ms);
}

// ---------------------------------------------------------------- pestaña «Estación»: Hora, Día, Semana, Mes, Año
const PER = {hora: ["Hora", "últimas 24 h, minuto a minuto"], dia: ["Día", "últimos 2 días, un valor por hora"], semana: ["Semana", "últimos 7 días, un valor por hora"], mes: ["Mes", "últimos 30 días, valores diarios"], anio: ["Año", "últimos 365 días, valores diarios"]};
const kpi = (n, t) => `<div><b>${n}</b><span>${esc(t)}</span></div>`;
const fmtF = (t, dia) => fecha(t, dia);
const mm = (L, v, f) => { const x = L.map(o => o[v]).filter(y => y != null); return x.length ? f(...x) : null; };
async function estacion(box, e, per){
  per = PER[per] ? per : "hora"; box.dataset.c = e.codigo; box.dataset.p = per;
  const fin = Date.parse(((window.supGen && window.supGen()) || new Date().toISOString().slice(0, 19)) + "Z");
  box.innerHTML = `<div class="sgsub">${Object.entries(PER).map(([k, [n]]) => `<button data-per="${k}" class="${k === per ? "on" : ""}">${n}</button>`).join("")}</div>${chipsVec(box, e)}<div class="supc" style="color:var(--mu)">Cargando…</div>`;
  const c = box.querySelector(".supc"), ok = () => box.dataset.c === e.codigo && box.dataset.p === per;
  const dias = {hora: 1, dia: 2, semana: 7, mes: 30, anio: 365}[per], a = fin - dias * 864e5, diario = per === "mes" || per === "anio";
  const traer = async c => { let X = diario ? await diarios(c, a, fin) : await minuto(c, a, fin); if (!diario && per !== "hora") X = porHora(X); return X; };
  let F, otros; try { F = await traer(e.codigo); otros = await cargarVec(box, e, traer); } catch (x) { if (ok()) c.textContent = "No se pudieron leer los datos (" + x.message + ")."; return; }
  if (!ok()) return;
  const desde = "8/11/2026", nota = `<p class="nota" style="color:var(--mu);font-size:12px;margin:2px 0 8px">${esc(PER[per][1])}. El archivo de datos minutarios parte el ${desde}${diario ? "; los valores diarios se acumulan desde esa fecha y se van completando con cada pasada del control" : ""}.</p>`;
  if (!F.length){ c.innerHTML = nota + `<p style="color:var(--sos)">Sin datos en ese período para esta estación.</p>`; return; }
  const dia1 = new Date(F[0].t).toISOString().slice(0, 10), falta = diario && F[0].t > a + 3 * 864e5 ? `<p style="color:var(--sos);font-size:12.5px">Hay datos desde el ${fecha(F[0].t, true)} (${F.length} días); el resto del período es anterior al archivo.</p>` : "";
  let kp, graf, cols;
  if (diario){
    kp = [kpi(f2(mm(F, "tmin", Math.min)) + " °C", "Ts mínima"), kpi(f2(mm(F, "tmax", Math.max)) + " °C", "Ts máxima"), kpi(f2(mm(F, "rr", (...x) => Math.round(x.reduce((p, q) => p + q, 0) * 10) / 10)) + " mm", "agua caída total"), kpi(f2(mm(F, "ffmax", Math.max)) + " kt", "viento máx."), kpi(f2(mm(F, "fxmax", Math.max)) + " kt", "racha máx."), kpi(F.length, "días con datos")];
    graf = grid([["tmax", "tmin", "tmed"], ["hrmed"], ["pest"], ["pmar"], ["ffmax", "fxmax"]].map(vs => linea(F, vs, {dia: true, otros})).concat(linea(F, ["rr"], {barras: true, cero: true, dia: true})));
    cols = ["tmin", "tmax", "tmed", "hrmed", "pest", "pmar", "ffmax", "fxmax", "rr"];
  } else {
    const rr = per === "hora" ? F.reduce((p, o) => p + (o.rr1m || 0), 0) : F.reduce((p, o) => p + (o.rrh || 0), 0);
    kp = [kpi(f2(mm(F, "T", Math.min)) + " °C", "Ts mínima"), kpi(f2(mm(F, "T", Math.max)) + " °C", "Ts máxima"), kpi(f2(Math.round(rr * 10) / 10) + " mm", "agua caída"), kpi(f2(mm(F, "ff10", Math.max)) + " kt", "viento máx."), kpi(f2(mm(F, "fx10", Math.max)) + " kt", "racha máx."), kpi(f2(mm(F, "P_est", Math.min)) + " – " + f2(mm(F, "P_est", Math.max)), "QFE (hPa)")];
    graf = grid([["T", "Td"], ["HR"], ["P_est"], ["P_mar"], ["ff10", "fx10"]].map(vs => linea(F, vs, {otros})).concat(linea(F, [per === "hora" ? "rr1m" : "rrh"], {barras: true, cero: true})));
    cols = per === "hora" ? ["T", "Td", "HR", "P_est", "P_mar", "ff10", "fx10", "dd10", "rr1m"] : ["T", "Td", "HR", "P_est", "P_mar", "ff10", "fx10", "dd10", "rrh"];
  }
  const filas = per === "hora" ? F.filter(o => new Date(o.t).getUTCMinutes() % 10 === 0).reverse() : [...F].reverse();
  c.style.color = ""; c.innerHTML = nota + falta + `<div class="supkpi">${kp.join("")}</div>${graf}<h4 style="margin:10px 0 4px">Tabla${per === "hora" ? " (cada 10 min)" : ""}</h4>` + tabla(filas, cols, 0, diario);
}

// los botones de período y de variable se resuelven aquí para cualquier caja .supbox
document.addEventListener("click", ev => {
  const bp = ev.target.closest("button[data-per]"), bg = ev.target.closest("button[data-sg2]"), a = ev.target.closest("a[data-sg2h]"), bv = ev.target.closest("button[data-vec]");
  const box = (bp || bg || a || bv) && (bp || bg || a || bv).closest(".supbox"); if (!box) return;
  const e = window.supEst && window.supEst(box.dataset.c); if (!e) return;
  if (bv){ const L = (box.dataset.vec || "").split(",").filter(Boolean), c = bv.dataset.vec, i = L.indexOf(c); if (i >= 0) L.splice(i, 1); else if (L.length < tope(box)) L.push(c); box.dataset.vec = L.join(",");
    return box.dataset.p && !box.dataset.g ? estacion(box, e, box.dataset.p) : alerta(box, e, e.hallazgos || [], box.dataset.g, box.dataset.h); }
  if (bp) return estacion(box, e, bp.dataset.per);
  if (a){ ev.preventDefault(); return alerta(box, e, e.hallazgos, box.dataset.g, ""); }
  alerta(box, e, e.hallazgos, bg.dataset.sg2, box.dataset.h);
});
window.SG = {minuto, alerta, estacion, GR, PER, diarioMes: async m => { if (!CD.has(m)) CD.set(m, fetch(`${RAW}diario/${m}.json`, {cache: "no-store"}).then(r => r.ok ? r.json() : null).catch(() => null)); const v = await CD.get(m); if (!v) CD.delete(m); return v; }};
})();
