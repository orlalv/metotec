// GET /api/metar: control de los METAR/SPECI de los aeródromos (solo con clave). Cabecera x-clave = CLAVE_DOCENTE.
// ?dia=AAAA-MM-DD devuelve además el registro de ese día (rama datos, metar/AAAA/MM/AAAA-MM-DD.json).
export async function onRequestGet({ request, env }){
  if (!env.CLAVE_DOCENTE) return new Response("Falta configurar CLAVE_DOCENTE", { status: 500 });
  if (request.headers.get("x-clave") !== env.CLAVE_DOCENTE) return new Response("Clave incorrecta", { status: 401 });
  const u = new URL(request.url), dia = u.searchParams.get("dia");
  if (dia){
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dia)) return new Response("Fecha inválida", { status: 400 });
    const r = await fetch(`https://raw.githubusercontent.com/orlalv/metotec/datos/metar/${dia.slice(0, 4)}/${dia.slice(5, 7)}/${dia}.json`, { cf: { cacheTtl: 120 } });
    return new Response(r.ok ? await r.text() : "{}", { headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
  }
  const a = await env.DATOS.get("qc/metar", "json");
  return new Response(JSON.stringify(a || { aerodromos: [], casos: [], generado: null }), { headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
}
