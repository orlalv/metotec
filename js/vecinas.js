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
    const UMB = {T: 3, Td: 4, HR: 20, P_mar: 3, ff10: 10, fx10: 15};          // diferencia con la mediana de la hora que se marca
    const VARS = [["T", "Ts °C"], ["Td", "Td °C"], ["HR", "HR %"], ["P_est", "QFE hPa"], ["P_mar", "QFF hPa"], ["ff10", "Viento kt"], ["fx10", "Racha kt"], ["dd10", "Dirección °"]];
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
            const fx = n(o.fx10); if (fx != null){ if (hf >= 0 && hf <= 23){ d.fx = d.fx || {}; d.fx[hf] = Math.max(d.fx[hf] ?? -1, fx); }
              if (dia === f){ const e = d.rx = d.rx || {v: -1}; if (fx > e.v){ e.v = fx; e.h = m.slice(11, 16); } } }
            const ff = n(o.ff10); if (ff != null && dia === f){ const e = d.vx = d.vx || {v: -1}; if (ff > e.v){ e.v = ff; e.h = m.slice(11, 16); e.dd = n(o.dd10); } }
            const T = n(o.T); if (dia === f && T != null && !(hh === 0 && mm === 0 && tm < T0)){ d.ext = d.ext || {tx: -1e9, tn: 1e9}; if (T > d.ext.tx){ d.ext.tx = T; d.ext.htx = m.slice(11, 16); } if (T < d.ext.tn){ d.ext.tn = T; d.ext.htn = m.slice(11, 16); } }
            d.fuente = "minutario"; });
          dmc.forEach(c => { for (let h = 1; h <= 24; h++) if (D[c].fuente && D[c].pp[h] == null) D[c].pp[h] = 0; });
        } else {                                  // antes del minutario: cada 15 min (ema15) y RRR6 (lluvia15)
          const [y, mo] = [f.slice(0, 4), f.slice(5, 7)], s2 = sig(f);
          await Promise.all(dmc.map(async c => {
            const A = csv(await gz(`ema15/${c}/${y}/${mo}.csv.gz`), ";").filter(o => o.momento && o.momento.startsWith(f));
            A.forEach(o => { const hh = +o.momento.slice(11, 13), mm = +o.momento.slice(14, 16); if (mm === 0) D[c].h[hh] = o;
              const ff = n(o.ff10); if (ff != null){ const e = D[c].vx = D[c].vx || {v: -1}; if (ff > e.v){ e.v = ff; e.h = o.momento.slice(11, 16); e.dd = n(o.dd10); } }
              const fx = n(o.fx10); if (fx != null){ const e = D[c].rx = D[c].rx || {v: -1}; if (fx > e.v){ e.v = fx; e.h = o.momento.slice(11, 16); } const hf = mm === 0 ? hh : hh + 1; if (hf <= 23){ (D[c].fx = D[c].fx || {}); D[c].fx[hf] = Math.max(D[c].fx[hf] ?? -1, fx); } }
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
        if (SIG === undefined) SIG = await js("sigma/estado.json").catch(() => null);
        cache[k] = {F, D};
      }
      if (yo === (est0 && est0.codigo) && f === st.fecha) { CUR = cache[k]; dibujar(); }
    }
    let CUR = null, SIG;
    const med = a => { const b = a.filter(x => x != null).sort((x, y) => x - y); return b.length ? b[b.length >> 1] : null; };
    const celda = (v, m, u, txt) => { const malo = u && m != null && v != null && Math.abs(v - m) > u;
      return `<td style="text-align:right;padding:4px 6px;border-bottom:1px solid var(--bd)${malo ? ";background:#f8514940;font-weight:700" : ""}">${txt}</td>`; };
    const nom = x => `<td style="padding:4px 8px;border-bottom:1px solid var(--bd);white-space:nowrap${x.yo ? ";font-weight:700" : ""}">${x.t === "ext" ? '<span style="color:#a371f7">●</span> ' : ""}${esc(x.nombre)}${x.km != null ? ` <small style="color:var(--mu)">${Math.round(x.km)} km</small>` : ""}</td>`;
    const PAL = ["#58a6ff", "#3fb950", "#e3b341", "#f778ba", "#39c5cf", "#ff7b72", "#a5d6ff", "#7ee787", "#ffa657", "#db61a2", "#79c0ff", "#d29922"];
    const PEXT = ["#a371f7", "#2dd4bf", "#f0abfc", "#c4b5fd", "#fb923c", "#94a3b8"];
    const color = (x, i) => x.yo ? "#E8783A" : x.t === "ext" ? PEXT[i % PEXT.length] : PAL[i % PAL.length];
    const GR = [];                                                    // gráficos de la vista actual
    function grafico(F, serie, xs, etq, unidad, titulo, marcas){        // serie(x) → [valor por cada xs]; marcas(x) → [{x (posición en xs, con decimales), v, max, h}]
      const S = F.map(x => serie(x)), MK = F.map(x => marcas ? marcas(x) : []);
      if (![...S.flat(), ...MK.flat().map(m => m.v)].some(v => v != null)) return "";
      let ie = 0, id = 0; const cols = F.map(x => color(x, x.t === "ext" ? ie++ : id++));
      const k = GR.push({F, S, MK, xs, etq, unidad, titulo, cols, charts: [], modo: F.length > 6 ? "franja" : "lineas"}) - 1;
      return `<div style="margin-top:16px;border:1px solid var(--bd);border-radius:10px;padding:14px 16px 10px">
        <div style="display:flex;align-items:baseline;gap:10px;margin-bottom:6px"><b style="font-size:14px">${esc(titulo)}</b><span style="color:var(--mu);font-size:12px">${esc(unidad)}</span><span style="flex:1"></span>
        ${F.length > 2 ? `<span style="position:relative"><button class="vcx-sel" data-gi="${k}" style="background:none;border:1px solid var(--bd);color:var(--mu);border-radius:6px;padding:3px 10px;cursor:pointer;font-size:12px">☰ Seleccionar estaciones</button></span>` : ""}
        ${F.length > 2 ? `<button class="vmodo" data-gi="${k}" style="background:none;border:1px solid var(--bd);color:var(--mu);border-radius:6px;padding:3px 10px;cursor:pointer;font-size:12px">${GR[k].modo === "franja" ? "Ver todas las líneas" : "Ver franja de vecinas"}</button>` : ""}
        <button class="vamp" data-gi="${k}" style="background:none;border:1px solid var(--bd);color:var(--mu);border-radius:6px;padding:3px 10px;cursor:pointer;font-size:12px">⤢ Ampliar</button></div>
        <div class="vgr" data-gi="${k}" style="position:relative;width:100%;min-width:0;height:380px"><canvas></canvas></div></div>`;
    }
    const cssv = (n, d) => (getComputedStyle(document.documentElement).getPropertyValue(n) || "").trim() || d;
    const rgba = (hex, a) => { const h = hex.replace("#", ""); return `rgba(${parseInt(h.slice(0, 2), 16)},${parseInt(h.slice(2, 4), 16)},${parseInt(h.slice(4, 6), 16)},${a})`; };
    function crear(cont, G, grande){
      if (!window.Chart) return;
      const fz = grande ? 13 : 11.5, txt = cssv("--tx", "#c9d1d9"), mu = cssv("--mu", "#8b949e"), claro = document.documentElement.dataset.tema === "claro";
      const rej = claro ? "rgba(0,0,0,.07)" : "rgba(255,255,255,.06)", mm = G.unidad === "mm";
      const ds = [], franja = G.modo === "franja";
      if (franja){                                                   // vecinas resumidas: mín–máx, mitad central y mediana
        const vec = G.F.map((x, i) => i).filter(i => !G.F[i].yo), qn = (a, p) => { const b = a.filter(v => v != null).sort((x, y) => x - y); if (!b.length) return null; const t = (b.length - 1) * p, l = Math.floor(t); return b[l] + (b[Math.min(l + 1, b.length - 1)] - b[l]) * (t - l); };
        const serieQ = p => G.xs.map((_, q) => ({x: q, y: qn(vec.map(i => G.S[i][q]), p)}));
        const gris = claro ? "rgba(90,100,110," : "rgba(139,148,158,", base = {pointRadius: 0, pointHoverRadius: 0, borderWidth: 0, tension: mm ? 0 : .35, cubicInterpolationMode: mm ? "default" : "monotone", order: 5};
        ds.push({...base, label: `Vecinas: mínimo a máximo (${vec.length})`, data: serieQ(1), backgroundColor: gris + ".16)", borderColor: gris + ".16)", fill: "+1", _f: "max"});
        ds.push({...base, label: "min", data: serieQ(0), backgroundColor: gris + ".16)", fill: false, _f: "min", _oc: true});
        ds.push({...base, label: "Vecinas: mitad central", data: serieQ(.75), backgroundColor: gris + ".24)", borderColor: gris + ".24)", fill: "+1", order: 4, _f: "q3"});
        ds.push({...base, label: "q1", data: serieQ(.25), fill: false, order: 4, _f: "q1", _oc: true});
        ds.push({...base, label: "Mediana de las vecinas", data: serieQ(.5), borderColor: claro ? "#57606a" : "#c9d1d9", backgroundColor: claro ? "#57606a" : "#c9d1d9", borderWidth: grande ? 1.8 : 1.4, borderDash: [5, 4], pointHoverRadius: 3, order: 3, _f: "med"});
      }
      const elegida = i => G.F[i].yo || !G.sel || G.sel.has(i);
      G.F.forEach((x, i) => (franja ? x.yo : elegida(i)) && ds.push({label: x.nombre, data: G.S[i].map((v, q) => ({x: q, y: v})), borderColor: G.cols[i], backgroundColor: G.cols[i],
        borderWidth: x.yo ? (grande ? 3 : 2.5) : (grande ? 1.8 : 1.4), borderDash: x.t === "ext" ? [5, 4] : [], pointRadius: 0, pointHoverRadius: x.yo ? 5 : 4,
        pointHoverBorderColor: claro ? "#fff" : "#0f1215", pointHoverBorderWidth: 2, tension: mm ? 0 : .35, cubicInterpolationMode: mm ? "default" : "monotone", spanGaps: false,
        order: x.yo ? 0 : 2, _i: i, _yo: !!x.yo}));
      G.F.forEach((x, i) => G.MK[i].length && (franja ? x.yo : elegida(i)) && ds.push({label: x.nombre + " (extremas)", type: "scatter", data: G.MK[i].map(m => ({x: m.x, y: m.v, _m: m})),
        pointStyle: "triangle", rotation: G.MK[i].map(m => m.max ? 0 : 180), pointRadius: x.yo ? (grande ? 8 : 7) : (grande ? 6 : 5), pointHoverRadius: x.yo ? 8 : 6,
        backgroundColor: G.cols[i], borderColor: claro ? "#fff" : "#0f1215", borderWidth: 1, order: x.yo ? -1 : 1, _mk: true, _i: i, _yo: !!x.yo}));
      const etiquetas = {id: "vetq", afterDatasetsDraw(ch){            // valor de la máxima y la mínima de la estación elegida
        const c = ch.ctx; ch.data.datasets.forEach((d, n) => { if (!d._mk || !d._yo || !ch.isDatasetVisible(n)) return;
          ch.getDatasetMeta(n).data.forEach((p, q) => { const m = d.data[q]._m; c.save(); c.font = `700 ${fz + 1}px system-ui,sans-serif`; c.textAlign = "center";
            c.lineWidth = 4; c.strokeStyle = claro ? "#fff" : "#0f1215"; c.fillStyle = d.backgroundColor; const y = p.y + (m.max ? -14 : 22);
            c.strokeText(m.v.toFixed(1), p.x, y); c.fillText(m.v.toFixed(1), p.x, y); c.restore(); }); }); }};
      const ch = new Chart(cont.querySelector("canvas"), {type: "line", data: {datasets: ds}, plugins: [etiquetas],
        options: {responsive: true, maintainAspectRatio: false, animation: false, normalized: true, layout: {padding: {top: 18, right: 8}},
          interaction: {mode: "nearest", axis: "x", intersect: false},
          scales: {x: {type: "linear", min: 0, max: G.xs.length - 1, grid: {color: rej, drawTicks: false}, border: {display: false},
                       ticks: {color: mu, font: {size: fz}, stepSize: grande || G.xs.length <= 13 ? 1 : 2, autoSkip: false, maxRotation: 0, padding: 6, callback: v => Number.isInteger(v) && G.xs[v] != null ? G.etq(G.xs[v]) : ""}},
                   y: {beginAtZero: mm, grace: "6%", grid: {color: rej, drawTicks: false}, border: {display: false}, ticks: {color: mu, font: {size: fz}, padding: 8, maxTicksLimit: grande ? 10 : 8}}},
          plugins: {legend: {position: "bottom", labels: {color: txt, font: {size: fz}, usePointStyle: true, boxWidth: 26, padding: 14,
                         generateLabels: ch => Chart.defaults.plugins.legend.labels.generateLabels(ch).map(l => { const d = ds[l.datasetIndex], area = d._f === "max" || d._f === "q3";
                           l.pointStyle = area ? "rect" : "line"; if (area){ l.fillStyle = l.strokeStyle = (d.backgroundColor || "").replace(/,[.\d]+\)$/, ",.45)"); l.lineWidth = 0; } else { l.lineWidth = d._yo ? 3 : 2; } return l; }),
                         filter: it => !ds[it.datasetIndex]._mk && !ds[it.datasetIndex]._oc},
                       onHover: (e, it, lg) => { if (franja) return; const d0 = ds[it.datasetIndex]; ds.forEach(d => { if (d._i == null) return; const on = d._i === d0._i || d._yo; d.borderColor = d._mk ? d.borderColor : rgba(G.cols[d._i], on ? 1 : .12); if (d._mk) d.backgroundColor = rgba(G.cols[d._i], on ? 1 : .15); }); lg.chart.update("none"); },
                       onLeave: (e, it, lg) => { if (franja) return; ds.forEach(d => { if (d._i == null) return; if (d._mk) d.backgroundColor = G.cols[d._i]; else d.borderColor = G.cols[d._i]; }); lg.chart.update("none"); },
                       onClick: (e, it, lg) => { const c = lg.chart, d0 = ds[it.datasetIndex], ver = !c.isDatasetVisible(it.datasetIndex);
                         ds.forEach((d, n) => { if (d === d0 || (d0._i != null && d._i === d0._i) || (d0._f === "max" && d._f === "min") || (d0._f === "q3" && d._f === "q1")) c.setDatasetVisibility(n, ver); }); c.update(); }},
                    tooltip: {backgroundColor: claro ? "#fff" : "#171c21", titleColor: txt, bodyColor: txt, borderColor: claro ? "#d0d7de" : "#30363d", borderWidth: 1, padding: 10, boxPadding: 5,
                       usePointStyle: true, titleFont: {size: fz, weight: "600"}, bodyFont: {size: fz},
                       itemSort: (a, b) => (a.dataset._yo ? -1 : 0) - (b.dataset._yo ? -1 : 0) || (b.parsed.y ?? -1e9) - (a.parsed.y ?? -1e9),
                       callbacks: {title: it => { const p = it[0]; if (!p) return ""; const m = p.raw && p.raw._m; return m ? `${m.max ? "Máxima" : "Mínima"} a las ${m.h} UTC` : `${G.etq(G.xs[Math.round(p.parsed.x)])} UTC`; },
                                   label: p => { const d = p.dataset, dec = G.unidad === "%" ? 0 : 1;
                                     if (d._f === "max"){ const mn = ds.find(z => z._f === "min").data[p.dataIndex].y; return ` Vecinas: ${mn == null ? "—" : mn.toFixed(dec)} a ${p.parsed.y.toFixed(dec)} ${G.unidad}`; }
                                     if (d._f === "med") return ` Mediana de las vecinas: ${p.parsed.y.toFixed(dec)} ${G.unidad}`;
                                     const nom = d._mk ? G.F[d._i].nombre : d.label; return ` ${nom}: ${p.parsed.y.toFixed(dec)} ${G.unidad}`; },
                                   labelPointStyle: p => ({pointStyle: p.dataset._mk ? "triangle" : "circle", rotation: p.raw && p.raw._m && !p.raw._m.max ? 180 : 0})},
                       filter: (it, n, all) => { if (it.dataset._oc || it.dataset._f === "q3" || it.parsed.y == null) return false; const mk = all.some(a => a.dataset._mk); return mk ? it.dataset._mk : true; }}}}});
      G.charts.push(ch); requestAnimationFrame(() => ch.resize()); return ch;
    }
    function activar(raiz){
      raiz.querySelectorAll(".vgr").forEach(c => { if (c.dataset.listo) return; c.dataset.listo = 1; crear(c, GR[+c.dataset.gi], !!c.dataset.grande); });
      raiz.querySelectorAll(".vamp").forEach(b => b.onclick = () => ampliar(+b.dataset.gi));
      raiz.querySelectorAll(".vmodo").forEach(b => b.onclick = () => { const k = +b.dataset.gi, G = GR[k]; G.modo = G.modo === "franja" ? "lineas" : "franja"; if (G.modo === "lineas") G.sel = null; rehacer(k); });
      raiz.querySelectorAll(".vcx-sel").forEach(b => b.onclick = ev => { ev.stopPropagation(); selector(b, +b.dataset.gi); });
    }
    function rehacer(k){
      const G = GR[k];
      document.querySelectorAll(`.vmodo[data-gi="${k}"]`).forEach(x => x.textContent = G.modo === "franja" ? "Ver todas las líneas" : "Ver franja de vecinas");
      document.querySelectorAll(`.vcx-sel[data-gi="${k}"]`).forEach(x => x.textContent = G.sel && G.modo === "lineas" ? `☰ Seleccionar estaciones (${G.sel.size})` : "☰ Seleccionar estaciones");
      G.charts.forEach(c => c.destroy()); G.charts = [];
      document.querySelectorAll(`.vgr[data-gi="${k}"]`).forEach(c => { delete c.dataset.listo; c.innerHTML = "<canvas></canvas>"; }); activar(document);
    }
    function selector(btn, k){                                     // lista de vecinas con casillas: nombre, km y red
      const G = GR[k], viejo = document.querySelector(".vcx-pan"); if (viejo){ viejo.remove(); if (viejo.dataset.gi == k && viejo._btn === btn) return; }
      const idx = G.F.map((x, i) => i).filter(i => !G.F[i].yo).sort((a, b) => (G.F[a].km ?? 1e9) - (G.F[b].km ?? 1e9));
      const marc = i => G.modo === "lineas" && (!G.sel || G.sel.has(i));
      const p = document.createElement("div"); p.className = "vcx-pan"; p.dataset.gi = k; p._btn = btn;
      p.style.cssText = "position:absolute;right:0;top:calc(100% + 6px);z-index:4100;min-width:330px;max-height:360px;overflow:auto;background:var(--panel,#171c21);border:1px solid var(--bd);border-radius:9px;box-shadow:0 12px 32px rgba(0,0,0,.5);padding:8px 0;font-size:13px;text-align:left";
      p.innerHTML = `<div style="display:flex;gap:8px;padding:2px 12px 8px;border-bottom:1px solid var(--bd);margin-bottom:4px"><b style="flex:1">Vecinas a mostrar</b>
          <a href="#" data-t="1" style="color:var(--oro)">Todas</a><a href="#" data-t="0" style="color:var(--mu)">Ninguna</a></div>`
        + idx.map(i => { const x = G.F[i]; return `<label style="display:flex;align-items:center;gap:8px;padding:5px 12px;cursor:pointer">
          <input type="checkbox" data-i="${i}"${marc(i) ? " checked" : ""}><span style="display:inline-block;width:14px;border-top:2px ${x.t === "ext" ? "dashed" : "solid"} ${G.cols[i]}"></span>
          <span style="flex:1">${esc(x.nombre)}</span><span style="color:var(--mu);font-size:12px">${x.km != null ? Math.round(x.km) + " km" : ""}${x.t === "ext" ? " · externa" : ""}</span></label>`; }).join("");
      const aplicar = () => { const S = new Set([...p.querySelectorAll("input[data-i]:checked")].map(c => +c.dataset.i)); G.sel = S; G.modo = "lineas"; rehacer(k); };
      p.addEventListener("change", aplicar);
      p.addEventListener("click", ev => { ev.stopPropagation(); const a = ev.target.closest("[data-t]"); if (a){ ev.preventDefault(); p.querySelectorAll("input[data-i]").forEach(c => c.checked = a.dataset.t === "1"); aplicar(); } });
      btn.parentElement.appendChild(p);
      const fuera = ev => { if (!p.contains(ev.target) && ev.target !== btn){ p.remove(); document.removeEventListener("click", fuera, true); } };
      setTimeout(() => document.addEventListener("click", fuera, true), 0);
    }
    function ampliar(k){
      const fondo = document.createElement("div");
      fondo.style.cssText = "position:fixed;top:0;left:0;width:100vw;height:100vh;z-index:4000;background:rgba(0,0,0,.65);display:flex;align-items:center;justify-content:center;box-sizing:border-box";
      fondo.innerHTML = `<div style="background:var(--panel,#171c21);border:1px solid var(--bd);border-radius:12px;width:94vw;max-width:94vw;max-height:94vh;box-sizing:border-box;overflow:hidden;display:flex;flex-direction:column;padding:14px 20px 16px;box-shadow:0 20px 60px rgba(0,0,0,.5)">
        <div style="display:flex;align-items:baseline;gap:10px;margin-bottom:8px"><b style="font-size:16px">${esc(GR[k].titulo)}</b><span style="color:var(--mu)">${esc(GR[k].unidad)}</span><span style="flex:1"></span>
        ${GR[k].F.length > 2 ? `<span style="position:relative;margin-right:6px"><button class="vcx-sel" data-gi="${k}" style="background:none;border:1px solid var(--bd);color:var(--mu);border-radius:6px;padding:3px 10px;cursor:pointer;font-size:12px">☰ Seleccionar estaciones</button></span>` : ""}
        ${GR[k].F.length > 2 ? `<button class="vmodo" data-gi="${k}" style="background:none;border:1px solid var(--bd);color:var(--mu);border-radius:7px;padding:4px 12px;cursor:pointer;font-size:13px;margin-right:6px">${GR[k].modo === "franja" ? "Ver todas las líneas" : "Ver franja de vecinas"}</button>` : ""}
        <button class="vcerrar" title="Cerrar (Esc)" style="background:none;border:1px solid var(--bd);color:inherit;border-radius:7px;padding:4px 12px;cursor:pointer;font-size:13px">✕ Cerrar</button></div>
        <div class="vgr" data-gi="${k}" data-grande="1" style="position:relative;width:100%;min-width:0;height:min(74vh,calc(94vh - 70px))"><canvas></canvas></div></div>`;
      const cerrar = () => { fondo.remove(); removeEventListener("keydown", tecla); }, tecla = ev => ev.key === "Escape" && cerrar();
      fondo.addEventListener("click", ev => { if (ev.target === fondo || ev.target.closest(".vcerrar")) cerrar(); });
      addEventListener("keydown", tecla); document.body.appendChild(fondo); activar(fondo);
    }
    function dibujar(){ GR.forEach(g => g.charts.forEach(c => c.destroy())); GR.length = 0; dibujar_(); const o = el.querySelector("#cmOut"); if (CUR) o.insertAdjacentHTML("afterbegin", medidores()); activar(o); }

    // ------------------------------------------------ concordancia con las vecinas: ¿la estación se mueve al mismo ritmo que ellas?
    // Ritmo: en cada hora se compara el cambio de la estación (x[h] − x[h−1]) con la mediana del cambio de sus vecinas; calza si la
    // diferencia queda dentro de max(piso, 2,5 · 1,4826 · MAD de los cambios de las vecinas). Antes se descartan las vecinas que no
    // acompañan a las demás (ritmo < 60 % contra el resto) y la HR ≤ 5 % (sensor malo). Se exigen 3 vecinas sanas.
    // Nivel: diferencia mediana del día contra la mediana de las vecinas (Ts corregida por altura), frente a la diferencia habitual
    // de la estación que guarda el motor σ del control (datos/sigma/estado.json, ~30 días): «como siempre» si |z| < 3,5.
    const CVAR = [["T", "Ts", "°C", .7, .3, true, 8], ["Td", "Td", "°C", 1, .5, false, 10], ["HR", "HR", "%", 6, 3, false, 40], ["P_mar", "QFF", "hPa", .5, .3, false, 6], ["ff10", "Viento", "kt", 4, 1.5, false, 25]];
    const mad = (a, m) => med(a.map(x => Math.abs(x - m)));
    function ritmo(serie, refs, piso){                             // serie: [24]; refs: [[24], …] → {ok, n}
      let ok = 0, n = 0; const hora = Array(24).fill(null);
      for (let h = 1; h < 24; h++){
        const ds = serie[h] != null && serie[h - 1] != null ? serie[h] - serie[h - 1] : null; if (ds == null) continue;
        const dv = refs.map(r => r[h] != null && r[h - 1] != null ? r[h] - r[h - 1] : null).filter(x => x != null); if (dv.length < 3) continue;
        const m = med(dv), tol = Math.max(piso, 2.5 * 1.4826 * mad(dv, m)); n++; hora[h] = Math.abs(ds - m) <= tol; if (hora[h]) ok++;
      }
      return {ok, n, hora};
    }
    function medidores(){
      const {F, D} = CUR, yo = F[0], E = est(), alt = c => { const e = E.find(x => x.codigo === c); if (e) return e.alt; const x = EXTS.find(z => z.id === c); return x ? x.alt : null; };
      const serie = (x, v) => [...Array(24).keys()].map(h => { const y = n((D[x.cod].h[h] || {})[v]); return v === "HR" && y != null && y <= 5 ? null : y; });
      const caja = [];
      CVAR.forEach(([v, nom, un, piso, pisoN, corr, grueso]) => {
        const sy = serie(yo, v); if (sy.filter(y => y != null).length < 6){ caja.push({nom, gris: "sin datos de la estación"}); return; }
        let vec = F.slice(1).filter(x => x.t === "dmc" || v === "T").map(x => ({x, s: serie(x, v)})).filter(o => o.s.filter(y => y != null).length >= 6);
        const excl = vec.filter(o => { const r = ritmo(o.s, vec.filter(q => q !== o).map(q => q.s), piso); return r.n >= 6 && r.ok / r.n < .6; });
        vec.forEach(o => { if (excl.includes(o)) return;               // vecina con nivel absurdo frente a las demás (p. ej. QFF mal reducida)
          const d = [...Array(24).keys()].map(h => { const ot = vec.filter(q => q !== o && !excl.includes(q)).map(q => q.s[h]).filter(y => y != null); return o.s[h] != null && ot.length >= 3 ? o.s[h] - med(ot) : null; }).filter(y => y != null);
          if (d.length >= 6 && Math.abs(med(d)) > grueso * (corr ? 2 : 1)) excl.push(o); });
        vec = vec.filter(o => !excl.includes(o));
        if (vec.length < 3){ caja.push({nom, gris: `pocas vecinas confiables (${vec.length})`}); return; }
        const r = ritmo(sy, vec.map(o => o.s), piso); if (r.n < 6){ caja.push({nom, gris: "pocas horas para comparar"}); return; }
        const z0 = alt(yo.cod) ?? 0, difH = [...Array(24).keys()].map(h => { if (sy[h] == null) return null;
          const ref = vec.map(o => o.s[h] == null ? null : o.s[h] + (corr ? .0065 * ((alt(o.x.cod) ?? 0) - z0) : 0)).filter(y => y != null); return ref.length >= 3 ? sy[h] - med(ref) : null; });
        const dif = difH.filter(y => y != null), st = SIG && SIG.st && SIG.st[`${yo.cod}|${v}`], habit = st && st[0] >= 72 && Math.abs(st[1]) < grueso ? st[1] : 0;
        // una hora calza solo si sigue el ritmo Y su nivel no se aparta groseramente (más que el umbral de «erróneo» del control) de lo habitual
        let ok = 0, nh = 0, malas = 0; r.hora.forEach((b, h) => { if (b == null) return; nh++; const g = difH[h] != null && Math.abs(difH[h] - habit) > grueso; if (g) malas++; if (b && !g) ok++; });
        let nivel = null;
        if (dif.length >= 6){ const d = med(dif);
          if (Math.abs(d - habit) > grueso) nivel = {ok: false, grueso: true, d, m: habit};
          else if (st && st[0] >= 72){ const sd = Math.max(Math.sqrt(st[2]), pisoN), z = (d - st[1]) / sd; nivel = {ok: Math.abs(z) < 3.5, d, m: st[1], sd}; } }
        caja.push({nom, un, pct: Math.round(100 * ok / nh), n: nh, nv: vec.length, ex: excl.map(o => o.x.nombre), nivel, malas});
      });
      // lluvia: ¿llovió o no, igual que la mayoría? solo horas con lluvia en la estación o en al menos un tercio de las vecinas
      (() => { const H = [...Array(24).keys()].map(i => i + 1), si = (x, h) => { const y = D[x.cod].pp[h]; return y == null ? null : y >= .2; };
        if (st.fecha < MINU0){ caja.push({nom: "Lluvia", gris: "sin lluvia por hora antes del 8-nov-2026"}); return; }
        let ok = 0, nh = 0, nv = 0;
        H.forEach(h => { const a = si(yo, h); if (a == null) return; const L = F.slice(1).map(x => si(x, h)).filter(y => y != null); if (L.length < 3) return; nv = Math.max(nv, L.length);
          const f = L.filter(Boolean).length / L.length; if (!a && f < 1 / 3) return; if (f > 1 / 3 && f < 2 / 3) return; nh++; if (a === (f >= 2 / 3)) ok++; });
        caja.push(nh ? {nom: "Lluvia", un: "", pct: Math.round(100 * ok / nh), n: nh, nv, ex: [], lluvia: true} : {nom: "Lluvia", gris: "sin lluvia en la zona"}); })();
      const anillo = c => { const R = 34, L = 2 * Math.PI * R, col = c.gris ? "#6e7681" : c.pct >= 90 ? "#3fb950" : c.pct >= 70 ? "#d29922" : "#f85149";
        return `<svg viewBox="0 0 90 90" width="92" height="92" style="display:block;margin:0 auto"><circle cx="45" cy="45" r="${R}" fill="none" stroke="currentColor" stroke-opacity=".1" stroke-width="8"/>
          ${c.gris ? "" : `<circle cx="45" cy="45" r="${R}" fill="none" stroke="${col}" stroke-width="8" stroke-linecap="round" stroke-dasharray="${(L * c.pct / 100).toFixed(1)} ${L.toFixed(1)}" transform="rotate(-90 45 45)"/>`}
          <text x="45" y="${c.gris ? 50 : 52}" text-anchor="middle" fill="${c.gris ? "#8b949e" : "currentColor"}" style="font:700 ${c.gris ? 15 : 21}px system-ui">${c.gris ? "—" : c.pct + "%"}</text></svg>`; };
      const tit = "Concordancia con las vecinas: % de horas en que la estación sube y baja al mismo ritmo que la mediana de sus vecinas (no importa que marque distinto, sino que se mueva igual). Las vecinas que no acompañan al resto se excluyen.";
      return `<div style="display:flex;flex-wrap:wrap;gap:12px;margin:4px 0 16px;align-items:stretch">
        <div style="flex:0 0 190px;font-size:12.5px;color:var(--mu);padding-top:10px" title="${esc(tit)}"><b style="color:var(--tx);font-size:14px">Concordancia con vecinas</b><br>% de horas que siguen el ritmo de las vecinas sin un nivel absurdo. ${esc(st.fecha)}<br><span style="font-size:11.5px">verde ≥ 90 % · amarillo 70–90 % · rojo &lt; 70 %</span></div>
        ${caja.map(c => `<div style="flex:0 0 150px;border:1px solid var(--bd);border-radius:10px;padding:8px 8px 10px;text-align:center" title="${esc(c.gris || (c.lluvia ? `Coincide en ${c.pct} % de las ${c.n} horas con lluvia en la estación o en la zona (con ${c.nv} vecinas).` : `${c.pct} % de ${c.n} horas al mismo ritmo que ${c.nv} vecinas${c.ex.length ? "; excluidas: " + c.ex.join(", ") : ""}.`))}">
          <div style="font-weight:600;font-size:13px;margin-bottom:2px">${esc(c.nom)}</div>${anillo(c)}
          <div style="font-size:11.5px;color:var(--mu);margin-top:3px;line-height:1.35">${c.gris ? esc(c.gris) : `${c.n} h · ${c.nv} vecinas${c.ex.length ? ` · ${c.ex.length} excluida${c.ex.length > 1 ? "s" : ""}` : ""}`}</div>
          ${c.nivel ? (c.nivel.grueso ? `<div style="font-size:11.5px;margin-top:4px;color:#f85149;font-weight:600" title="Diferencia mediana de hoy con las vecinas: ${c.nivel.d >= 0 ? "+" : ""}${c.nivel.d.toFixed(1)} ${c.un}. Supera el umbral de dato erróneo del control: aunque siga el ritmo, el valor está mal.">nivel muy distinto: ${c.nivel.d >= 0 ? "+" : ""}${Math.abs(c.nivel.d) >= 100 ? Math.round(c.nivel.d) : c.nivel.d.toFixed(1)} ${esc(c.un)} ✗</div>`
            : `<div style="font-size:11.5px;margin-top:4px;color:${c.nivel.ok ? "#3fb950" : "#f85149"}" title="Diferencia de hoy con la mediana de las vecinas: ${c.nivel.d >= 0 ? "+" : ""}${c.nivel.d.toFixed(1)} ${c.un}; lo habitual en esta estación (últimos ~30 días): ${c.nivel.m >= 0 ? "+" : ""}${c.nivel.m.toFixed(1)} ± ${c.nivel.sd.toFixed(1)} ${c.un}">nivel ${c.nivel.ok ? "habitual ✓" : "distinto al habitual ✗"}</div>`) : ""}</div>`).join("")}</div>`;
    }
    function dibujar_(){
      const out = el.querySelector("#cmOut"); if (!CUR) return; const {F, D} = CUR;
      const fila0 = x => `<tr${x.yo ? ' style="background:color-mix(in srgb,var(--oro) 14%,transparent)"' : ""}>`;
      const th = t => `<th style="padding:4px 6px;color:var(--mu);font-weight:600;text-align:right;border-bottom:1px solid var(--bd)">${t}</th>`;
      const sinDatos = F.every(x => !D[x.cod].fuente && !D[x.cod].sac);
      if (sinDatos){ out.innerHTML = `<p style="color:var(--mu)">No hay datos archivados para ${st.fecha}.</p>`; return; }
      if (st.vista === "hor"){
        const v = st.var, Fv = F.filter(x => x.t === "dmc" || v === "T"), H = [...Array(24).keys()];
        const val = (x, h) => v === "fx10" ? ((D[x.cod].fx || {})[h] ?? null) : n((D[x.cod].h[h] || {})[v]);
        const M = H.map(h => med(Fv.map(x => val(x, h))));
        out.innerHTML = `<table style="border-collapse:collapse;font-size:12.5px"><tr>${th("Estación")}${H.map(h => th(String(h).padStart(2, "0"))).join("")}</tr>
          ${Fv.map(x => fila0(x) + nom(x) + H.map(h => { const y = val(x, h); return celda(y, M[h], UMB[v], y == null ? "—" : (v === "HR" || v === "dd10" ? Math.round(y) : y.toFixed(1))); }).join("") + "</tr>").join("")}</table>
          <p style="color:var(--mu);font-size:12px">${v === "fx10" ? "Racha máxima de la hora que termina en HH UTC." : "Valor de cada hora en punto (HH:00 UTC; si falta ese minuto, el más cercano dentro de 15 min)."} ${v === "T" ? "Las externas entran con su valor horario." : "Las externas solo traen temperatura y lluvia."}</p>`
          + grafico(Fv, x => H.map(h => val(x, h)), H, h => String(h).padStart(2, "0"), (VARS.find(z => z[0] === v) || [, ""])[1].split(" ").pop(), `${(VARS.find(z => z[0] === v) || [, v])[1].split(" ")[0]} hora a hora · ${st.fecha} (UTC)`);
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
        out.innerHTML = `<table style="border-collapse:collapse;font-size:12.5px"><tr>${th("Estación")}${th("Tmáx °C")}${th("hora UTC")}${th("Tmín °C")}${th("hora UTC")}${th("SACLIM TxPM")}${th("SACLIM TnAM")}${th("Viento máx kt")}${th("hora UTC")}${th("Racha máx kt")}${th("hora UTC")}${th("Fuente")}</tr>
          ${F.map((x, i) => { const e = D[x.cod].ext, s = D[x.cod].sac; return fila0(x) + nom(x) + celda(TX[i], mx, 4, e ? e.tx.toFixed(1) : "—") + `<td style="padding:4px 6px;border-bottom:1px solid var(--bd)">${e ? e.htx : ""}</td>`
            + celda(TN[i], mn, 4, e ? e.tn.toFixed(1) : "—") + `<td style="padding:4px 6px;border-bottom:1px solid var(--bd)">${e ? e.htn : ""}</td>`
            + `<td style="text-align:right;padding:4px 6px;border-bottom:1px solid var(--bd)">${s && s.tx != null ? s.tx.toFixed(1) + ` <small style="color:var(--mu)">${esc(s.htx)}</small>` : "—"}</td><td style="text-align:right;padding:4px 6px;border-bottom:1px solid var(--bd)">${s && s.tn != null ? s.tn.toFixed(1) + ` <small style="color:var(--mu)">${esc(s.htn)}</small>` : "—"}</td>`
            + (z => `<td style="text-align:right;padding:4px 6px;border-bottom:1px solid var(--bd)">${z ? Math.round(z.v) + (z.dd != null ? ` <small style="color:var(--mu)">${String(Math.round(z.dd)).padStart(3, "0")}°</small>` : "") : "—"}</td><td style="padding:4px 6px;border-bottom:1px solid var(--bd)">${z ? z.h : ""}</td>`)(D[x.cod].vx && D[x.cod].vx.v >= 0 ? D[x.cod].vx : null)
            + `<td style="text-align:right;padding:4px 6px;border-bottom:1px solid var(--bd)">${D[x.cod].rx && D[x.cod].rx.v >= 0 ? Math.round(D[x.cod].rx.v) : "—"}</td><td style="padding:4px 6px;border-bottom:1px solid var(--bd)">${D[x.cod].rx && D[x.cod].rx.v >= 0 ? D[x.cod].rx.h : ""}</td>`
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
