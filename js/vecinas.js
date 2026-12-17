/* Herramientas · Vecinas de una estación: las mismas vecinas que usa el control (qc/pruebas.py vecinas_de:
   hasta 120 km y hasta 500 m de diferencia de altura, ordenadas por distancia, máximo 12). */
window.VECI = (() => {
  let getR, el, mapa, capa, cod = null;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const km = (a, b) => { const r = Math.PI / 180, dLa = (b.lat - a.lat) * r, dLo = (b.lon - a.lon) * r;
    const h = Math.sin(dLa / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLo / 2) ** 2; return 6371 * 2 * Math.asin(Math.sqrt(h)); };
  const COLN = ["#3fb950", "#d29922", "#f85149", "#8b949e"];
  const f1 = x => x == null ? "—" : (+x).toFixed(1);
  const hora = h => h ? `${h.slice(8, 10)}/${h.slice(5, 7)} ${h.slice(11, 16)}` : "—";

  function init(g, contenedor){
    getR = g; el = contenedor;
    if (!el.dataset.listo){
      el.dataset.listo = 1;
      el.innerHTML = `<div style="padding:14px 18px">
        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
          <b style="font-size:15px">Vecinas de una estación</b>
          <div style="position:relative"><input id="veQ" autocomplete="off" placeholder="Nombre o código de la estación" style="width:340px;padding:6px 10px;border-radius:7px;border:1px solid var(--bd);background:transparent;color:inherit">
          <div id="veL" hidden style="position:absolute;top:100%;left:0;width:340px;max-height:300px;overflow:auto;z-index:1000;margin-top:3px;background:var(--panel,#161b22);border:1px solid var(--bd);border-radius:7px;box-shadow:0 6px 18px rgba(0,0,0,.4)"></div></div>
          <small style="color:var(--mu)">Las mismas vecinas que usa el control: hasta 120 km y hasta 500 m de diferencia de altura, por distancia (máximo 12).</small>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:18px;align-items:flex-start">
          <div id="veMapa" style="flex:0 0 440px;height:560px;border-radius:8px;border:1px solid var(--bd)"></div>
          <div id="veTab" style="flex:1 1 560px;min-width:0"></div>
          <div id="veExt" style="flex:1 1 400px;min-width:0"></div>
        </div>
        <div id="veCmp" style="margin-top:22px;border-top:1px solid var(--bd);padding-top:14px"></div></div>`;
      mapa = L.map("veMapa", {zoomControl: true}).setView([-33.5, -71], 5);
      L.tileLayer(typeof capaMapa === "function" ? capaMapa() : "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {attribution: "© OpenStreetMap", maxZoom: 13}).addTo(mapa);
      capa = L.layerGroup().addTo(mapa);
      let ancho = 0;          // el mapa nace con la pestaña oculta (tamaño 0): al tomar su tamaño real se reacomoda y se vuelve a encuadrar
      new ResizeObserver(() => { const w = el.querySelector("#veMapa").clientWidth; if (!w || w === ancho) return; ancho = w; mapa.invalidateSize(false); encuadrar(); }).observe(el.querySelector("#veMapa"));
      const q = el.querySelector("#veQ"), lista = el.querySelector("#veL");
      const sin = t => t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
      const hallar = () => { const v = sin(q.value.trim()); if (!v) return [];
        return est().filter(x => x.codigo.startsWith(v) || sin(x.nombre).includes(v)).slice(0, 12); };
      const mostrar = () => { const H = hallar(); lista.hidden = !H.length;
        lista.innerHTML = H.map((x, i) => `<div data-op="${x.codigo}" style="padding:6px 10px;cursor:pointer;font-size:13px${i ? ";border-top:1px solid var(--bd)" : ""}"><b>${esc(x.nombre)}</b> <small style="color:var(--mu)">${x.codigo}</small></div>`).join(""); };
      const elegir = c => { if (!c) return; cod = c; q.value = (est().find(x => x.codigo === c) || {}).nombre || c; lista.hidden = true; pintar(); };
      q.addEventListener("input", mostrar); q.addEventListener("focus", mostrar);
      q.addEventListener("keydown", ev => { if (ev.key === "Enter"){ const H = hallar(); H.length && elegir(H[0].codigo); } else if (ev.key === "Escape") lista.hidden = true; });
      lista.addEventListener("mousedown", ev => { const o = ev.target.closest("[data-op]"); if (o){ ev.preventDefault(); elegir(o.dataset.op); } });
      lista.addEventListener("mouseover", ev => { lista.querySelectorAll("[data-op]").forEach(o => o.style.background = o.contains(ev.target) ? "color-mix(in srgb,var(--oro) 20%,transparent)" : ""); });
      q.addEventListener("blur", () => setTimeout(() => lista.hidden = true, 150));
      el.addEventListener("click", ev => { const t = ev.target.closest("[data-ve]"); if (t){ ev.preventDefault(); elegir(t.dataset.ve); } });
    }
    pintar();
  }
  const est = () => ((getR() || {}).estaciones || []).map(e => ({...e, nombre: (e.nombre || e.codigo).trim()}));


  let caja = null, EXTS = [], EXTP = null;
  const CHILE = [[-44, -74], [-18, -68]];
  function encuadrar(){ mapa.fitBounds(caja || CHILE, {padding: [30, 30], maxZoom: 9, animate: false}); }
  function pintar(){
    mapa.invalidateSize();
    const tab = el.querySelector("#veTab"); capa.clearLayers();
    const E = est(), e = E.find(x => x.codigo === cod);
    el.querySelector("#veExt").innerHTML = "";
    if (!e){ caja = null; encuadrar(); tab.innerHTML = `<p style="color:var(--mu)">Escriba el nombre o el código de una estación.</p>`; return; }
    if (e.lat == null){ tab.innerHTML = `<p><b>${esc(e.nombre)}</b> (${e.codigo}) no tiene coordenadas en el catálogo: no se le pueden buscar vecinas.</p>`; return; }
    const V = (e.vecinas || []).map(c => E.find(x => x.codigo === c)).filter(Boolean).map(x => ({...x, d: km(e, x), dz: (x.alt ?? 0) - (e.alt ?? 0)}));
    const pto = (x, r, col, borde) => L.circleMarker([x.lat, x.lon], {radius: r, color: borde, weight: 2, fillColor: col, fillOpacity: .9});
    V.forEach(x => { L.polyline([[e.lat, e.lon], [x.lat, x.lon]], {color: "#58a6ff", weight: 1.5, opacity: .7, dashArray: "4 4"}).addTo(capa);
      pto(x, 7, COLN[x.nivel] || COLN[3], "#1f6feb").bindTooltip(`${esc(x.nombre)} · ${Math.round(x.d)} km`).on("click", () => { cod = x.codigo; pintar(); }).addTo(capa); });
    pto(e, 10, COLN[e.nivel] || COLN[3], "#000").bindTooltip(esc(e.nombre), {permanent: true, direction: "top", offset: [0, -8]}).addTo(capa);
    caja = [[e.lat, e.lon], ...V.map(x => [x.lat, x.lon])]; encuadrar();
    const v = x => x.valores || {};
    const fila = (x, yo) => `<tr${yo ? ' style="font-weight:700;background:color-mix(in srgb,var(--oro) 14%,transparent)"' : ""}>
      <td><span style="color:${COLN[x.nivel] || COLN[3]}">●</span> ${yo ? esc(x.nombre) : `<a href="#" data-ve="${x.codigo}" style="color:inherit">${esc(x.nombre)}</a>`}<br><small style="color:var(--mu)">${x.codigo}</small></td>
      <td style="text-align:right">${yo ? "—" : Math.round(x.d)}</td><td style="text-align:right">${x.alt ?? "—"}${yo || x.alt == null || e.alt == null ? "" : ` <small style="color:var(--mu)">(${x.dz >= 0 ? "+" : ""}${Math.round(x.dz)})</small>`}</td>
      <td style="text-align:right">${f1(v(x).T)}</td><td style="text-align:right">${v(x).HR == null ? "—" : Math.round(v(x).HR)}</td><td style="text-align:right">${f1(v(x).rr1h)}</td>
      <td style="text-align:right">${f1(v(x).ff10)}</td><td>${hora(x.hora)}</td><td>${esc(x.estado || "")}</td></tr>`;
    tab.innerHTML = `<div style="margin-bottom:8px"><b style="font-size:15px">${esc(e.nombre)}</b> <span style="color:var(--mu)">${e.codigo} · ${e.alt ?? "?"} m · ${V.length} vecina${V.length === 1 ? "" : "s"}${e.aislada ? " · <b style='color:#d29922'>aislada (menos de 3 vecinas): el control la compara con el modelo</b>" : ""}</span></div>
      ${V.length ? "" : `<p style="color:var(--mu)">No tiene estaciones DMC a menos de 120 km con menos de 500 m de diferencia de altura.</p>`}
      <table style="width:100%;border-collapse:collapse;font-size:13px" class="vetab">
      <tr style="color:var(--mu);text-align:left"><th>Estación</th><th style="text-align:right">km</th><th style="text-align:right">Altura m</th><th style="text-align:right">Ts °C</th><th style="text-align:right">HR %</th><th style="text-align:right">Lluvia 1 h mm</th><th style="text-align:right">Viento kt</th><th>Último dato UTC</th><th>Estado</th></tr>
      ${fila(e, true)}${V.sort((a, b) => a.d - b.d).map(x => fila(x, false)).join("")}</table>
      <p style="color:var(--mu);font-size:12px;margin-top:8px">Clic en una vecina DMC (tabla o mapa) para ver las suyas.</p>`;
    el.querySelector("#veExt").innerHTML = `<p style="color:var(--mu);font-size:12px">Buscando vecinas externas…</p>`;
    estilo(tab); EXTS = []; EXTP = externas(e).catch(() => {}); CMP.montar(e, V);
  }
  const estilo = t => t.querySelectorAll(".vetab td,.vetab th").forEach(c => { c.style.padding = "5px 8px"; c.style.borderBottom = "1px solid var(--bd)"; });

  // externas (INIA, CEAZA…): el mismo criterio que qc/externas_vec.py vecinas_ext: ≤ 80 km, ≤ 400 m de altura, las 4 más cercanas
  const EXT_KM = 80, EXT_DZ = 400, EXT_TOPE = 4;
  async function externas(e){
    const box = el.querySelector("#veExt"), yo = cod;
    const d = window.EXTV ? await EXTV.datos() : null;
    if (yo !== cod || !box) return;
    if (!d){ box.innerHTML = `<p style="color:var(--mu);font-size:12px">No se pudieron cargar las vecinas externas.</p>`; return; }
    const X = [...d.cat.values()].filter(x => x.alt != null && e.alt != null).map(x => ({...x, d: km(e, x), dz: x.alt - e.alt}))
      .filter(x => x.d <= EXT_KM && Math.abs(x.dz) <= EXT_DZ).sort((a, b) => a.d - b.d).slice(0, EXT_TOPE);
    EXTS = X;
    const ult = id => { const m = d.pp.get(id); if (!m || !m.size) return null; const t = Math.max(...m.keys()); return {mm: m.get(t), h: new Date(t).toISOString().slice(0, 16).replace("T", " ")}; };
    X.forEach(x => { L.polyline([[e.lat, e.lon], [x.lat, x.lon]], {color: "#a371f7", weight: 1.5, opacity: .7, dashArray: "2 5"}).addTo(capa);
      L.circleMarker([x.lat, x.lon], {radius: 6, color: "#a371f7", weight: 2, fillColor: "#a371f7", fillOpacity: .35}).bindTooltip(`${esc(x.nombre)} (${esc(x.inst)}) · ${Math.round(x.d)} km`).addTo(capa); });
    if (X.length){ caja = capa.getLayers().filter(l => l.getLatLng).map(l => l.getLatLng()); encuadrar(); }
    box.innerHTML = `<div style="margin-bottom:8px"><b style="font-size:15px">Vecinas externas</b> <span style="color:var(--mu);font-size:12px">· hasta 80 km y 400 m de diferencia de altura, las 4 más cercanas (así entran al control, con menor peso) · <span style="color:#a371f7">●</span> en el mapa</span></div>
      ${X.length ? `<table style="width:100%;border-collapse:collapse;font-size:13px" class="vetab"><tr style="color:var(--mu);text-align:left"><th>Estación</th><th>Institución</th><th style="text-align:right">km</th><th style="text-align:right">Altura m</th><th style="text-align:right">Lluvia última hora mm</th><th>Hora UTC</th></tr>
      ${X.map(x => { const u = ult(x.id); return `<tr><td>${esc(x.nombre)}<br><small style="color:var(--mu)">${esc(x.id)}</small></td><td>${esc(x.inst)}</td><td style="text-align:right">${Math.round(x.d)}</td><td style="text-align:right">${Math.round(x.alt)} <small style="color:var(--mu)">(${x.dz >= 0 ? "+" : ""}${Math.round(x.dz)})</small></td><td style="text-align:right">${u ? f1(u.mm) : "—"}</td><td>${u ? hora(u.h) : "—"}</td></tr>`; }).join("")}</table>`
        : `<p style="color:var(--mu);font-size:12px">Sin estaciones externas activas a menos de 80 km y 400 m de diferencia de altura.</p>`}`;
    estilo(box);
  }
  // ---------------------------------------------------------------- comparar en una fecha
  const CMP = (() => {
    const UMB = {T: 3, Td: 4, HR: 20, P_mar: 3, ff10: 10};          // diferencia con la mediana de la hora que se marca
    const VARS = [["T", "Ts °C"], ["Td", "Td °C"], ["HR", "HR %"], ["P_est", "QFE hPa"], ["P_mar", "QFF hPa"], ["ff10", "Viento kt"], ["dd10", "Dirección °"]];
    const MINU0 = "2026-11-08";
    let st = {fecha: new Date(Date.now() - 864e5).toISOString().slice(0, 10), vista: "hor", var: "T"}, cache = {}, filas = [], est0 = null;
    const n = v => v === "" || v == null ? null : (isFinite(+v) ? +v : null);
    const gz = async p => { const r = await fetch("/api/datosraw?p=" + p); if (!r.ok) return null; const b = await r.arrayBuffer();
      try { return await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).text(); } catch (e){ return new TextDecoder().decode(b); } };
    const js = async p => { const r = await fetch("/api/datosraw?p=" + p); return r.ok ? r.json() : null; };
    const csv = (tx, sep) => { if (!tx) return []; const L = tx.trim().split("\n"), c = L[0].split(sep); return L.slice(1).map(l => { const v = l.split(sep), o = {}; c.forEach((k, i) => o[k] = v[i]); return o; }); };
    const sig = f => new Date(Date.parse(f + "T00:00Z") + 864e5).toISOString().slice(0, 10);

    function montar(e, V){
      est0 = e; filas = [{cod: e.codigo, nombre: e.nombre, yo: true, t: "dmc"}, ...V.map(x => ({cod: x.codigo, nombre: x.nombre, km: x.d, t: "dmc"}))];
      const c = el.querySelector("#veCmp");
      c.innerHTML = `<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <b style="font-size:15px">Comparar en una fecha</b>
        <input type="date" id="cmF" value="${st.fecha}" max="${new Date().toISOString().slice(0, 10)}" style="padding:5px 8px;border-radius:7px;border:1px solid var(--bd);background:transparent;color:inherit">
        <span class="cmT">${[["hor", "Datos horarios"], ["pp", "Precipitación"], ["ext", "Extremas"]].map(([k, t]) => `<button data-cv="${k}" style="margin-right:4px;padding:5px 11px;border-radius:7px;border:1px solid var(--bd);cursor:pointer;background:${st.vista === k ? "var(--oro)" : "transparent"};color:${st.vista === k ? "var(--on,#fff)" : "inherit"}">${t}</button>`).join("")}</span>
        <select id="cmV" style="padding:5px 8px;border-radius:7px;border:1px solid var(--bd);background:var(--panel);color:inherit${st.vista === "hor" ? "" : ";display:none"}">${VARS.map(([k, t]) => `<option value="${k}"${k === st.var ? " selected" : ""}>${t}</option>`).join("")}</select>
        <small style="color:var(--mu)">Horas en UTC. Se marca en rojo lo que se aparta de la mediana de la hora.</small></div>
        <div id="cmOut" style="margin-top:10px;overflow-x:auto"></div>`;
      c.querySelector("#cmF").onchange = ev => { st.fecha = ev.target.value; cargar(); };
      c.querySelector("#cmV").onchange = ev => { st.var = ev.target.value; dibujar(); };
      c.querySelectorAll("[data-cv]").forEach(b => b.onclick = () => { st.vista = b.dataset.cv; montar(est0, V); });
      cargar();
    }

    async function cargar(){
      const out = el.querySelector("#cmOut"), yo = est0 && est0.codigo, f = st.fecha;
      if (!f) return; out.innerHTML = `<p style="color:var(--mu)">Cargando ${f}…</p>`;
      // externas: esperar a que estén elegidas (se buscan en paralelo)
      await EXTP;
      const F = [...filas, ...EXTS.map(x => ({cod: x.id, nombre: x.nombre + " (" + x.inst + ")", km: x.d, t: "ext"}))];
      const k = f + "|" + F.map(x => x.cod).join(",");
      if (!cache[k]){
        const D = {}; F.forEach(x => D[x.cod] = {h: {}, pp: {}, ext: null, fuente: ""});
        const dmc = F.filter(x => x.t === "dmc").map(x => x.cod);
        const T0 = Date.parse(f + "T00:00Z");
        if (f >= MINU0){                          // archivo minutario: horarios, lluvia por hora y extremas del día
          const ant = new Date(T0 - 36e5).toISOString().slice(0, 13);
          const r = await fetch(`/api/minutarios?cod=${dmc.join(",")}&desde=${ant}&hasta=${sig(f)}T00`); const j = r.ok ? await r.json() : null;
          const cab = j && j.cab ? j.cab.split(",") : [];
          (j ? j.filas : []).forEach(l => { const v = l.split(","), o = {}; cab.forEach((c, i) => o[c] = v[i]); const d = D[o.codigo]; if (!d) return;
            const m = o.momento, dia = m.slice(0, 10), hh = +m.slice(11, 13), mm = +m.slice(14, 16);
            const tm = Date.parse(m.replace(" ", "T") + "Z"), hc = Math.round((tm - T0) / 36e5), dif = Math.abs(tm - T0 - hc * 36e5);
            if (hc >= 0 && hc <= 23 && dif <= 15 * 6e4 && (!d.dh || d.dh[hc] == null || dif < d.dh[hc])){ d.h[hc] = o; (d.dh = d.dh || {})[hc] = dif; }
            const rr = n(o.rr1m), hf = Math.ceil((Date.parse(m.replace(" ", "T") + "Z") - T0) / 36e5);     // hora que termina: (HH-1, HH]
            if (rr != null && hf >= 1 && hf <= 24) d.pp[hf] = (d.pp[hf] || 0) + rr;
            const T = n(o.T); if (dia === f && T != null && !(hh === 0 && mm === 0 && tm < T0)){ d.ext = d.ext || {tx: -1e9, tn: 1e9}; if (T > d.ext.tx){ d.ext.tx = T; d.ext.htx = m.slice(11, 16); } if (T < d.ext.tn){ d.ext.tn = T; d.ext.htn = m.slice(11, 16); } }
            d.fuente = "minutario"; });
          dmc.forEach(c => { for (let h = 1; h <= 24; h++) if (D[c].fuente && D[c].pp[h] == null) D[c].pp[h] = 0; });
        } else {                                  // antes del minutario: cada 15 min (ema15) y RRR6 (lluvia15)
          const [y, mo] = [f.slice(0, 4), f.slice(5, 7)], s2 = sig(f);
          await Promise.all(dmc.map(async c => {
            const A = csv(await gz(`ema15/${c}/${y}/${mo}.csv.gz`), ";").filter(o => o.momento && o.momento.startsWith(f));
            A.forEach(o => { const hh = +o.momento.slice(11, 13), mm = +o.momento.slice(14, 16); if (mm === 0) D[c].h[hh] = o;
              const T = n(o.T); if (T != null){ const x = D[c].ext = D[c].ext || {tx: -1e9, tn: 1e9}; if (T > x.tx){ x.tx = T; x.htx = o.momento.slice(11, 16); } if (T < x.tn){ x.tn = T; x.htn = o.momento.slice(11, 16); } } });
            if (A.length) D[c].fuente = "cada 15 min";
            const P = [...csv(await gz(`lluvia15/${c}/${y}/${mo}.csv.gz`), ";"), ...(s2.slice(5, 7) !== mo ? csv(await gz(`lluvia15/${c}/${s2.slice(0, 4)}/${s2.slice(5, 7)}.csv.gz`), ";") : [])];
            P.forEach(o => { const t = o.momento || ""; [[f + " 06:00", 6], [f + " 12:00", 12], [f + " 18:00", 18], [s2 + " 00:00", 24]].forEach(([q, h]) => { if (t.startsWith(q)) D[c].pp[h] = n(o.rr6); }); });
          }));
        }
        await Promise.all(dmc.map(async c => {      // extremas oficiales (SACLIM) de las estaciones con observador
          const fd = f.slice(8, 10) + "-" + f.slice(5, 7) + "-" + f.slice(0, 4);
          const [tx, tn] = await Promise.all(["TMaxima", "TMinima"].map(v => gz(`saclim/${c}/${f.slice(0, 4)}/${v}.csv.gz`)));
          const a = csv(tx, ";").find(o => o.Fecha === fd), b = csv(tn, ";").find(o => o.Fecha === fd);
          if (a || b) D[c].sac = {tx: a ? n(a.TxPM) : null, htx: a ? (a.FechaHora || "").slice(11) : "", tn: b ? n(b.TnAM) : null, htn: b ? (b.FechaHora || "").slice(11) : ""};
        }));
        const ext = F.filter(x => x.t === "ext");
        if (ext.length){
          const [pa, pb, ta] = await Promise.all([js(`ext/pp/${f.slice(0, 4)}/${f.slice(5, 7)}/${f.slice(8, 10)}.json`), js(`ext/pp/${sig(f).slice(0, 4)}/${sig(f).slice(5, 7)}/${sig(f).slice(8, 10)}.json`), js(`ext/ta/${f.slice(0, 4)}/${f.slice(5, 7)}/${f.slice(8, 10)}.json`)]);
          ext.forEach(x => { const d = D[x.cod];
            Object.entries((pa || {})[x.cod] || {}).forEach(([h, v]) => +h > 0 && (d.pp[+h] = v)); const z = ((pb || {})[x.cod] || {})["00"]; if (z != null) d.pp[24] = z;
            Object.entries((ta || {})[x.cod] || {}).forEach(([h, v]) => { d.h[+h] = {T: v}; if (v != null){ const e = d.ext = d.ext || {tx: -1e9, tn: 1e9}; if (v > e.tx){ e.tx = v; e.htx = h + ":00"; } if (v < e.tn){ e.tn = v; e.htn = h + ":00"; } } });
            if (pa || ta) d.fuente = "externa (horaria)"; });
        }
        cache[k] = {F, D};
      }
      if (yo === (est0 && est0.codigo) && f === st.fecha) { CUR = cache[k]; dibujar(); }
    }
    let CUR = null;
    const med = a => { const b = a.filter(x => x != null).sort((x, y) => x - y); return b.length ? b[b.length >> 1] : null; };
    const celda = (v, m, u, txt) => { const malo = u && m != null && v != null && Math.abs(v - m) > u;
      return `<td style="text-align:right;padding:4px 6px;border-bottom:1px solid var(--bd)${malo ? ";background:#f8514940;font-weight:700" : ""}">${txt}</td>`; };
    const nom = x => `<td style="padding:4px 8px;border-bottom:1px solid var(--bd);white-space:nowrap${x.yo ? ";font-weight:700" : ""}">${x.t === "ext" ? '<span style="color:#a371f7">●</span> ' : ""}${esc(x.nombre)}${x.km != null ? ` <small style="color:var(--mu)">${Math.round(x.km)} km</small>` : ""}</td>`;
    const PAL = ["#58a6ff", "#3fb950", "#e3b341", "#f778ba", "#39c5cf", "#ff7b72", "#a5d6ff", "#7ee787", "#ffa657", "#db61a2", "#79c0ff", "#d29922"];
    const PEXT = ["#a371f7", "#2dd4bf", "#f0abfc", "#c4b5fd", "#fb923c", "#94a3b8"];
    const color = (x, i) => x.yo ? "#E8783A" : x.t === "ext" ? PEXT[i % PEXT.length] : PAL[i % PAL.length];
    const GR = [];                                                    // gráficos de la vista actual (para ampliar, ocultar series y el cursor)
    function grafico(F, serie, xs, etq, unidad, titulo, marcas){        // serie(x) → [valor por cada xs] (null = sin dato); marcas(x) → [{x (posición en xs, con decimales), v, max, h}]
      const S = F.map(x => serie(x)), MK = F.map(x => marcas ? marcas(x) : []);
      if (![...S.flat(), ...MK.flat().map(m => m.v)].some(v => v != null)) return "";
      let ie = 0, id = 0; const cols = F.map(x => color(x, x.t === "ext" ? ie++ : id++));
      const k = GR.push({F, S, MK, xs, etq, unidad, titulo, cols, off: new Set()}) - 1;
      return `<div class="vgr" data-gi="${k}" style="position:relative;margin-top:12px;cursor:zoom-in" title="Clic para ampliar">${svg(GR[k], 1200, 380, false)}</div>${leyenda(k)}`;
    }
    function leyenda(k){ const G = GR[k];
      return `<div class="vley" data-gi="${k}" style="display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;margin:6px 0 0 52px">${G.F.map((x, i) => `<span data-si="${i}" title="Clic para ocultar o mostrar" style="white-space:nowrap;cursor:pointer;user-select:none;${G.off.has(i) ? "opacity:.35;text-decoration:line-through" : ""}"><span style="display:inline-block;width:20px;height:0;border-top:${x.yo ? 3 : 2}px ${x.t === "ext" ? "dashed" : "solid"} ${G.cols[i]};vertical-align:middle;margin-right:5px"></span>${x.yo ? "<b>" + esc(x.nombre) + "</b>" : esc(x.nombre)}</span>`).join("")}</div>`; }
    function curva(P){                                             // curva suave que no se pasa de los valores (monótona, Fritsch–Carlson)
      if (P.length < 3) return P.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join("");
      const n_ = P.length, dx = [], m = [], t = [];
      for (let i = 0; i < n_ - 1; i++){ dx[i] = P[i + 1][0] - P[i][0]; m[i] = (P[i + 1][1] - P[i][1]) / dx[i]; }
      t[0] = m[0]; t[n_ - 1] = m[n_ - 2];
      for (let i = 1; i < n_ - 1; i++) t[i] = m[i - 1] * m[i] <= 0 ? 0 : 3 * (dx[i - 1] + dx[i]) / ((2 * dx[i] + dx[i - 1]) / m[i - 1] + (dx[i] + 2 * dx[i - 1]) / m[i]);
      let d = `M${P[0][0].toFixed(1)},${P[0][1].toFixed(1)}`;
      for (let i = 0; i < n_ - 1; i++){ const h = dx[i] / 3;
        d += `C${(P[i][0] + h).toFixed(1)},${(P[i][1] + t[i] * h).toFixed(1)} ${(P[i + 1][0] - h).toFixed(1)},${(P[i + 1][1] - t[i + 1] * h).toFixed(1)} ${P[i + 1][0].toFixed(1)},${P[i + 1][1].toFixed(1)}`; }
      return d;
    }
    function svg(G, W, Hh, grande){
      const {F, S, MK, xs, etq, unidad, titulo, cols, off} = G, f = grande ? 1.3 : 1, mm = unidad === "mm";
      const ml = 50 * f, mr = 24, mt = 40 * f, mb = 30 * f, vis = F.map((x, i) => i).filter(i => !off.has(i));
      const V = vis.flatMap(i => [...S[i], ...MK[i].map(m => m.v)]).filter(v => v != null);
      if (!V.length) return `<svg viewBox="0 0 ${W} ${Hh}" style="width:100%;height:auto"></svg>`;
      let lo = Math.min(...V), hi = Math.max(...V); if (hi === lo){ hi += 1; lo -= 1; }
      const nt = grande ? 7 : 5, bruto = (hi - lo) / nt, mag = 10 ** Math.floor(Math.log10(bruto)), paso = [1, 2, 2.5, 5, 10].map(q => q * mag).find(q => q >= bruto);
      lo = mm ? 0 : Math.floor(lo / paso) * paso; hi = Math.ceil(hi / paso) * paso; if (hi - lo < paso * 2) hi = lo + paso * 2;
      const X = i => ml + (W - ml - mr) * (xs.length === 1 ? .5 : i / (xs.length - 1)), Y = v => mt + (Hh - mt - mb) * (1 - (v - lo) / (hi - lo));
      const dec = paso >= 1 ? 0 : 1;
      let g = `<svg viewBox="0 0 ${W} ${Hh}" data-ml="${ml}" data-mr="${mr}" data-mt="${mt}" data-mb="${mb}" data-lo="${lo}" data-hi="${hi}" style="width:100%;height:auto;display:block;font:${11.5 * f}px system-ui,sans-serif;shape-rendering:geometricPrecision">
        <text x="${ml}" y="${17 * f}" fill="currentColor" style="font-weight:600;font-size:${14 * f}px">${esc(titulo)}</text>
        <text x="${ml}" y="${17 * f + 15 * f}" fill="var(--mu)" style="font-size:${11 * f}px">${esc(unidad)}</text>`;
      for (let v = lo; v <= hi + 1e-9; v += paso) g += `<line x1="${ml}" x2="${W - mr}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="currentColor" stroke-opacity="${Math.abs(v - lo) < 1e-9 ? .35 : .08}" stroke-width="1"/><text x="${ml - 8}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end" fill="var(--mu)">${v.toFixed(dec)}</text>`;
      const salto = xs.length > 16 && !grande ? 2 : 1;
      xs.forEach((x, i) => i % salto === 0 && (g += `<text x="${X(i).toFixed(1)}" y="${(Hh - mb + 18 * f).toFixed(1)}" text-anchor="middle" fill="var(--mu)">${etq(x)}</text>`));
      const orden = vis.sort((a, b) => (F[a].yo ? 1 : 0) - (F[b].yo ? 1 : 0));
      orden.forEach(i => { const x = F[i], c = cols[i], tramos = [[]];
        S[i].forEach((v, q) => v == null ? tramos.push([]) : tramos[tramos.length - 1].push([X(q), Y(v)]));
        const d = tramos.filter(t => t.length).map(t => mm ? t.map((p, k) => (k ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join("") : curva(t)).join("");
        if (x.yo && !mm) g += `<path d="${d}" fill="none" stroke="${c}" stroke-opacity=".18" stroke-width="${8 * f}" stroke-linejoin="round" stroke-linecap="round"/>`;
        g += `<path d="${d}" fill="none" stroke="${c}" stroke-width="${(x.yo ? 2.6 : 1.5) * f}" stroke-opacity="${x.yo ? 1 : .8}" stroke-linejoin="round" stroke-linecap="round"${x.t === "ext" ? ` stroke-dasharray="${5 * f} ${4 * f}"` : ""}><title>${esc(x.nombre)}</title></path>`; });
      orden.forEach(i => { const x = F[i], c = cols[i];                 // máxima ▲ y mínima ▼ en su hora exacta; el valor solo en la estación elegida
        MK[i].forEach(m => { const cx = X(m.x), cy = Y(m.v), t = (x.yo ? 5.5 : 4.2) * f, up = m.max;
          const pts = up ? `${cx - t},${cy - 3} ${cx + t},${cy - 3} ${cx},${cy - 3 - t * 1.7}` : `${cx - t},${cy + 3} ${cx + t},${cy + 3} ${cx},${cy + 3 + t * 1.7}`;
          g += `<polygon points="${pts}" fill="${c}" stroke="var(--fondo,#0f1215)" stroke-width="1" stroke-linejoin="round"><title>${esc(x.nombre)} · ${up ? "máxima" : "mínima"} ${m.v.toFixed(1)} °C a las ${esc(m.h)} UTC</title></polygon>`;
          if (x.yo) g += `<text x="${cx}" y="${(up ? cy - 9 - t * 1.6 : cy + 16 + t * 1.6).toFixed(1)}" text-anchor="middle" fill="${c}" style="font-weight:700;font-size:${12.5 * f}px;paint-order:stroke;stroke:var(--fondo,#0f1215);stroke-width:4px">${m.v.toFixed(1)}</text>`; }); });
      g += `<g class="vcurg" opacity="0"><line class="vcur" x1="0" x2="0" y1="${mt}" y2="${Hh - mb}" stroke="currentColor" stroke-opacity=".35" stroke-width="1"/><g class="vpts"></g></g></svg>`;
      return g;
    }
    function cursor(cont, G, ev){                                  // línea vertical, puntos y cuadro con los valores de la hora más cercana
      const sv = cont.querySelector("svg"), vb = sv.viewBox.baseVal, rc = sv.getBoundingClientRect(), ml = +sv.dataset.ml, mr = +sv.dataset.mr, mt = +sv.dataset.mt, mb = +sv.dataset.mb, lo = +sv.dataset.lo, hi = +sv.dataset.hi;
      const px = (ev.clientX - rc.left) / rc.width * vb.width, q = Math.round((px - ml) / (vb.width - ml - mr) * (G.xs.length - 1));
      let tip = cont.querySelector(".vtip"); const gr = sv.querySelector(".vcurg");
      if (!gr) return;
      if (q < 0 || q >= G.xs.length){ gr.setAttribute("opacity", 0); if (tip) tip.hidden = true; return; }
      const xq = ml + (vb.width - ml - mr) * q / (G.xs.length - 1), Y = v => mt + (vb.height - mt - mb) * (1 - (v - lo) / (hi - lo));
      const ln = sv.querySelector(".vcur"); ln.setAttribute("x1", xq); ln.setAttribute("x2", xq); gr.setAttribute("opacity", 1);
      const filas = G.F.map((x, i) => [x, i, G.S[i][q]]).filter(([, i, v]) => !G.off.has(i) && v != null).sort((a, b) => b[2] - a[2]);
      sv.querySelector(".vpts").innerHTML = filas.map(([x, i, v]) => `<circle cx="${xq}" cy="${Y(v)}" r="${x.yo ? 4.5 : 3.5}" fill="${G.cols[i]}" stroke="var(--fondo,#0f1215)" stroke-width="1.5"/>`).join("");
      if (!tip){ tip = document.createElement("div"); tip.className = "vtip"; tip.style.cssText = "position:absolute;pointer-events:none;background:var(--panel,#171c21);border:1px solid var(--bd);border-radius:8px;padding:7px 10px;font-size:12px;line-height:1.55;box-shadow:0 8px 24px rgba(0,0,0,.45);z-index:5;white-space:nowrap"; cont.appendChild(tip); }
      tip.innerHTML = `<div style="color:var(--mu);margin-bottom:2px">${esc(G.etq(G.xs[q]))} UTC</div>` + filas.map(([x, i, v]) => `<div style="display:flex;gap:10px;justify-content:space-between"><span><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${G.cols[i]};margin-right:6px"></span>${x.yo ? "<b>" : ""}${esc(x.nombre)}${x.yo ? "</b>" : ""}</span><b>${v.toFixed(G.unidad === "%" ? 0 : 1)}</b></div>`).join("");
      tip.hidden = false; const crc = cont.getBoundingClientRect(), xpx = xq / vb.width * rc.width + (rc.left - crc.left);
      tip.style.left = (xpx > crc.width / 2 ? xpx - tip.offsetWidth - 16 : xpx + 16) + "px"; tip.style.top = Math.max(0, Math.min(ev.clientY - crc.top - 30, crc.height - tip.offsetHeight)) + "px";
    }
    function activar(raiz){
      raiz.querySelectorAll(".vgr").forEach(c => { const G = GR[+c.dataset.gi];
        c.onmousemove = ev => cursor(c, G, ev); c.onmouseleave = () => { const t = c.querySelector(".vtip"); if (t) t.hidden = true; const l = c.querySelector(".vcurg"); if (l) l.setAttribute("opacity", 0); };
        if (!c.dataset.grande) c.onclick = () => ampliar(+c.dataset.gi); });
      raiz.querySelectorAll(".vley [data-si]").forEach(b => b.onclick = () => { const k = +b.closest(".vley").dataset.gi, G = GR[k], i = +b.dataset.si;
        G.off.has(i) ? G.off.delete(i) : G.off.add(i); redibujar(k); });
    }
    function redibujar(k){
      document.querySelectorAll(`.vgr[data-gi="${k}"]`).forEach(c => { const g = !!c.dataset.grande; c.innerHTML = g ? svg(GR[k], 1600, 760, true) : svg(GR[k], 1200, 380, false); });
      document.querySelectorAll(`.vley[data-gi="${k}"]`).forEach(l => l.outerHTML = leyenda(k));
      activar(document);
    }
    function ampliar(k){
      const fondo = document.createElement("div");
      fondo.style.cssText = "position:fixed;inset:0;z-index:4000;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center";
      fondo.innerHTML = `<div style="background:var(--fondo,#0f1215);border:1px solid var(--bd);border-radius:12px;width:96vw;max-height:94vh;overflow:auto;padding:10px 18px 14px">
        <div style="display:flex;justify-content:flex-end;margin-bottom:4px"><button class="vcerrar" title="Cerrar (Esc)" style="background:var(--panel,#171c21);border:1px solid var(--bd);color:inherit;border-radius:7px;padding:4px 12px;cursor:pointer;font-size:13px">✕ Cerrar</button></div>
        <div class="vgr" data-gi="${k}" data-grande="1" style="position:relative">${svg(GR[k], 1600, 760, true)}</div>${leyenda(k)}
        <p style="color:var(--mu);font-size:12px;margin:8px 0 0 52px">Pase el mouse para ver los valores de cada hora. Clic en un nombre de la leyenda para ocultar o mostrar esa estación.</p></div>`;
      const cerrar = () => { fondo.remove(); removeEventListener("keydown", esc_); }, esc_ = ev => ev.key === "Escape" && cerrar();
      fondo.onclick = ev => { if (ev.target === fondo || ev.target.closest(".vcerrar")) cerrar(); };
      addEventListener("keydown", esc_); document.body.appendChild(fondo); activar(fondo);
    }
    function dibujar(){ GR.length = 0; dibujar_(); activar(el.querySelector("#cmOut")); }
    function dibujar_(){
      const out = el.querySelector("#cmOut"); if (!CUR) return; const {F, D} = CUR;
      const fila0 = x => `<tr${x.yo ? ' style="background:color-mix(in srgb,var(--oro) 14%,transparent)"' : ""}>`;
      const th = t => `<th style="padding:4px 6px;color:var(--mu);font-weight:600;text-align:right;border-bottom:1px solid var(--bd)">${t}</th>`;
      const sinDatos = F.every(x => !D[x.cod].fuente && !D[x.cod].sac);
      if (sinDatos){ out.innerHTML = `<p style="color:var(--mu)">No hay datos archivados para ${st.fecha}.</p>`; return; }
      if (st.vista === "hor"){
        const v = st.var, Fv = F.filter(x => x.t === "dmc" || v === "T"), H = [...Array(24).keys()];
        const M = H.map(h => med(Fv.map(x => n((D[x.cod].h[h] || {})[v]))));
        out.innerHTML = `<table style="border-collapse:collapse;font-size:12.5px"><tr>${th("Estación")}${H.map(h => th(String(h).padStart(2, "0"))).join("")}</tr>
          ${Fv.map(x => fila0(x) + nom(x) + H.map(h => { const y = n((D[x.cod].h[h] || {})[v]); return celda(y, M[h], UMB[v], y == null ? "—" : (v === "HR" || v === "dd10" ? Math.round(y) : y.toFixed(1))); }).join("") + "</tr>").join("")}</table>
          <p style="color:var(--mu);font-size:12px">Valor de cada hora en punto (HH:00 UTC; si falta ese minuto, el más cercano dentro de 15 min). ${v === "T" ? "Las externas entran con su valor horario." : "Las externas solo traen temperatura y lluvia."}</p>`
          + grafico(Fv, x => H.map(h => n((D[x.cod].h[h] || {})[v])), H, h => String(h).padStart(2, "0"), (VARS.find(z => z[0] === v) || [, ""])[1].split(" ").pop(), `${(VARS.find(z => z[0] === v) || [, v])[1].split(" ")[0]} hora a hora · ${st.fecha} (UTC)`);
      } else if (st.vista === "pp"){
        const horas = F.some(x => x.t === "dmc" && D[x.cod].fuente === "minutario") || st.fecha >= MINU0;
        const H = horas ? [...Array(24).keys()].map(i => i + 1) : [6, 12, 18, 24];
        const tot = x => { const a = H.map(h => D[x.cod].pp[h]); return a.some(y => y != null) ? a.reduce((s, y) => s + (y || 0), 0) : null; };
        const vec = F.filter(x => !x.yo).map(tot).filter(y => y != null), yo = tot(F[0]);
        const sola = yo != null && yo >= 0.5 && vec.length >= 2 && vec.every(y => y === 0), falta = yo === 0 && vec.length >= 2 && med(vec) >= 1;
        out.innerHTML = `<table style="border-collapse:collapse;font-size:12.5px"><tr>${th("Estación")}${H.map(h => th(horas ? String(h).padStart(2, "0") : `${String(h - 6).padStart(2, "0")}–${String(h).padStart(2, "0")}`)).join("")}${th("Total")}</tr>
          ${F.map(x => { const t = tot(x); return fila0(x) + nom(x) + H.map(h => { const y = D[x.cod].pp[h]; return `<td style="text-align:right;padding:4px 6px;border-bottom:1px solid var(--bd)${y > 0 ? `;background:rgba(56,139,253,${Math.min(.15 + y / 10, .7)})` : ""}">${y == null ? "—" : y.toFixed(1)}</td>`; }).join("")
            + `<td style="text-align:right;padding:4px 8px;border-bottom:1px solid var(--bd);font-weight:700${x.yo && (sola || falta) ? ";background:#f8514940" : ""}">${t == null ? "—" : t.toFixed(1)}</td></tr>`; }).join("")}</table>
          <p style="color:var(--mu);font-size:12px">${horas ? "Lluvia de cada hora que termina en HH UTC (24 = hasta las 00 del día siguiente)." : "Antes del 8-nov-2026 no hay lluvia por hora archivada: se muestran los acumulados de 6 h (RRR6) de la estación automática."}
          ${sola ? " <b style='color:#f85149'>La estación marcó lluvia y todas sus vecinas con dato quedaron en 0.</b>" : ""}${falta ? " <b style='color:#f85149'>La estación quedó en 0 y sus vecinas marcaron lluvia.</b>" : ""}</p>`
          + grafico(F, x => { let a = 0, alg = false; return [0, ...H].map(h => { if (h === 0) return 0; const y = D[x.cod].pp[h]; if (y != null){ a += y; alg = true; } return alg || y != null ? +a.toFixed(1) : null; }); }, [0, ...H], h => String(h).padStart(2, "0"), "mm", `Lluvia acumulada en el día · ${st.fecha} (UTC)`);
      } else {
        const TX = F.map(x => D[x.cod].ext ? D[x.cod].ext.tx : null), TN = F.map(x => D[x.cod].ext ? D[x.cod].ext.tn : null), mx = med(TX), mn = med(TN);
        out.innerHTML = `<table style="border-collapse:collapse;font-size:12.5px"><tr>${th("Estación")}${th("Tmáx °C")}${th("hora UTC")}${th("Tmín °C")}${th("hora UTC")}${th("SACLIM TxPM")}${th("SACLIM TnAM")}${th("Fuente")}</tr>
          ${F.map((x, i) => { const e = D[x.cod].ext, s = D[x.cod].sac; return fila0(x) + nom(x) + celda(TX[i], mx, 4, e ? e.tx.toFixed(1) : "—") + `<td style="padding:4px 6px;border-bottom:1px solid var(--bd)">${e ? e.htx : ""}</td>`
            + celda(TN[i], mn, 4, e ? e.tn.toFixed(1) : "—") + `<td style="padding:4px 6px;border-bottom:1px solid var(--bd)">${e ? e.htn : ""}</td>`
            + `<td style="text-align:right;padding:4px 6px;border-bottom:1px solid var(--bd)">${s && s.tx != null ? s.tx.toFixed(1) + ` <small style="color:var(--mu)">${esc(s.htx)}</small>` : "—"}</td><td style="text-align:right;padding:4px 6px;border-bottom:1px solid var(--bd)">${s && s.tn != null ? s.tn.toFixed(1) + ` <small style="color:var(--mu)">${esc(s.htn)}</small>` : "—"}</td>`
            + `<td style="padding:4px 6px;border-bottom:1px solid var(--bd);color:var(--mu)">${esc(D[x.cod].fuente)}</td></tr>`; }).join("")}</table>
          ${grafico(F, x => [...Array(24).keys()].map(h => n((D[x.cod].h[h] || {}).T)), [...Array(24).keys()], h => String(h).padStart(2, "0"), "°C", `Marcha de la temperatura · ${st.fecha} (UTC) · ▲ máxima y ▼ mínima del día en su hora`,
            x => { const e = D[x.cod].ext, hx = t => t ? Math.min(23, +t.slice(0, 2) + +t.slice(3, 5) / 60) : null; return e ? [{x: hx(e.htx), v: e.tx, max: true, h: e.htx}, {x: hx(e.htn), v: e.tn, max: false, h: e.htn}].filter(m => m.x != null) : []; })}
          <p style="color:var(--mu);font-size:12px">Tmáx y Tmín del día UTC (00 a 24) con los datos de cada estación. Las de SACLIM son las oficiales del observador (TxPM y TnAM en hora local), solo en estaciones con observador.</p>`;
      }
    }
    return {montar};
  })();

  return {init, pintar: () => el && el.dataset.listo && pintar()};
})();
