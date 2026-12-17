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
      el.innerHTML = `<div style="padding:14px 18px;max-width:1300px">
        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
          <b style="font-size:15px">Vecinas de una estación</b>
          <input id="veQ" list="veL" placeholder="Nombre o código de la estación" style="min-width:320px;padding:6px 10px;border-radius:7px;border:1px solid var(--bd);background:transparent;color:inherit">
          <datalist id="veL"></datalist>
          <small style="color:var(--mu)">Las mismas vecinas que usa el control: hasta 120 km y hasta 500 m de diferencia de altura, por distancia (máximo 12).</small>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:14px">
          <div id="veMapa" style="height:520px;border-radius:8px;border:1px solid var(--bd)"></div>
          <div id="veTab" style="overflow:auto;max-height:520px"></div>
        </div></div>`;
      mapa = L.map("veMapa", {zoomControl: true}).setView([-33.5, -71], 5);
      L.tileLayer(typeof capaMapa === "function" ? capaMapa() : "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {attribution: "© OpenStreetMap", maxZoom: 13}).addTo(mapa);
      capa = L.layerGroup().addTo(mapa);
      const q = el.querySelector("#veQ");
      const elegir = () => { const v = q.value.trim(); const E = est(); const m = v.match(/^(\d{6})/);
        const e = (m && E.find(x => x.codigo === m[1])) || E.find(x => x.nombre.toLowerCase() === v.toLowerCase()) || (v.length >= 3 && E.find(x => x.nombre.toLowerCase().includes(v.toLowerCase())));
        if (e){ cod = e.codigo; pintar(); } };
      q.addEventListener("change", elegir); q.addEventListener("input", () => /^\d{6} · /.test(q.value) && elegir()); q.addEventListener("keydown", ev => ev.key === "Enter" && elegir());
      el.addEventListener("click", ev => { const t = ev.target.closest("[data-ve]"); if (t){ cod = t.dataset.ve; q.value = ""; pintar(); } });
    }
    llenarLista(); pintar(); setTimeout(() => { mapa.invalidateSize(); if (!est().some(x => x.codigo === cod)) mapa.setView([-33.5, -71], 5); else pintar(); }, 80);
  }
  const est = () => ((getR() || {}).estaciones || []).map(e => ({...e, nombre: (e.nombre || e.codigo).trim()}));
  function llenarLista(){ const dl = el.querySelector("#veL"), E = est(); if (dl.options.length === E.length) return; dl.innerHTML = E.map(e => `<option value="${e.codigo} · ${esc(e.nombre)}">`).join(""); }

  function pintar(){
    llenarLista(); mapa.invalidateSize();
    const tab = el.querySelector("#veTab"); capa.clearLayers();
    const E = est(), e = E.find(x => x.codigo === cod);
    if (!e){ tab.innerHTML = `<p style="color:var(--mu)">Escriba el nombre o el código de una estación.</p>`; return; }
    if (e.lat == null){ tab.innerHTML = `<p><b>${esc(e.nombre)}</b> (${e.codigo}) no tiene coordenadas en el catálogo: no se le pueden buscar vecinas.</p>`; return; }
    const V = (e.vecinas || []).map(c => E.find(x => x.codigo === c)).filter(Boolean).map(x => ({...x, d: km(e, x), dz: (x.alt ?? 0) - (e.alt ?? 0)}));
    const pto = (x, r, col, borde) => L.circleMarker([x.lat, x.lon], {radius: r, color: borde, weight: 2, fillColor: col, fillOpacity: .9});
    V.forEach(x => { L.polyline([[e.lat, e.lon], [x.lat, x.lon]], {color: "#58a6ff", weight: 1.5, opacity: .7, dashArray: "4 4"}).addTo(capa);
      pto(x, 7, COLN[x.nivel] || COLN[3], "#1f6feb").bindTooltip(`${esc(x.nombre)} · ${Math.round(x.d)} km`).on("click", () => { cod = x.codigo; pintar(); }).addTo(capa); });
    pto(e, 10, COLN[e.nivel] || COLN[3], "#000").bindTooltip(esc(e.nombre), {permanent: true, direction: "top", offset: [0, -8]}).addTo(capa);
    mapa.fitBounds([[e.lat, e.lon], ...V.map(x => [x.lat, x.lon])], {padding: [30, 30], maxZoom: 9});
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
      <div id="veExt"><p style="color:var(--mu);font-size:12px">Buscando vecinas externas…</p></div>
      <p style="color:var(--mu);font-size:12px;margin-top:8px">Clic en una vecina DMC (tabla o mapa) para ver las suyas.</p>`;
    estilo(tab); externas(e);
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
    const ult = id => { const m = d.pp.get(id); if (!m || !m.size) return null; const t = Math.max(...m.keys()); return {mm: m.get(t), h: new Date(t).toISOString().slice(0, 16).replace("T", " ")}; };
    X.forEach(x => { L.polyline([[e.lat, e.lon], [x.lat, x.lon]], {color: "#a371f7", weight: 1.5, opacity: .7, dashArray: "2 5"}).addTo(capa);
      L.circleMarker([x.lat, x.lon], {radius: 6, color: "#a371f7", weight: 2, fillColor: "#a371f7", fillOpacity: .35}).bindTooltip(`${esc(x.nombre)} (${esc(x.inst)}) · ${Math.round(x.d)} km`).addTo(capa); });
    if (X.length){ const b = capa.getLayers().filter(l => l.getLatLng).map(l => l.getLatLng()); mapa.fitBounds(b, {padding: [30, 30], maxZoom: 9}); }
    box.innerHTML = `<div style="margin:14px 0 6px"><b>Vecinas externas</b> <span style="color:var(--mu);font-size:12px">· hasta 80 km y 400 m de diferencia de altura, las 4 más cercanas (así entran al control, con menor peso) · <span style="color:#a371f7">●</span> en el mapa</span></div>
      ${X.length ? `<table style="width:100%;border-collapse:collapse;font-size:13px" class="vetab"><tr style="color:var(--mu);text-align:left"><th>Estación</th><th>Institución</th><th style="text-align:right">km</th><th style="text-align:right">Altura m</th><th style="text-align:right">Lluvia última hora mm</th><th>Hora UTC</th></tr>
      ${X.map(x => { const u = ult(x.id); return `<tr><td>${esc(x.nombre)}<br><small style="color:var(--mu)">${esc(x.id)}</small></td><td>${esc(x.inst)}</td><td style="text-align:right">${Math.round(x.d)}</td><td style="text-align:right">${Math.round(x.alt)} <small style="color:var(--mu)">(${x.dz >= 0 ? "+" : ""}${Math.round(x.dz)})</small></td><td style="text-align:right">${u ? f1(u.mm) : "—"}</td><td>${u ? hora(u.h) : "—"}</td></tr>`; }).join("")}</table>`
        : `<p style="color:var(--mu);font-size:12px">Sin estaciones externas activas a menos de 80 km y 400 m de diferencia de altura.</p>`}`;
    estilo(box);
  }
  return {init, pintar: () => el && el.dataset.listo && pintar()};
})();
