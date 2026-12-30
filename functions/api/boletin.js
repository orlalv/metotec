// GET /api/boletin?dia=AAAA-MM-DD[&tipo=ext] : revisión del boletín climatológico diario (solo con clave).
// tipo=ext: boletín extendido (estaciones DMC con observador que no salen en el informe; qc/boletin_ext.py).
// Sin «dia»: el último día disponible (hoy o, si aún no sale, los días anteriores hasta 7).
import { json } from "./_kv.js";
import { aplicar } from "./_boletin_marcas.js";
// primero el KV; si no está (p. ej. falló la subida), el archivo guardado en la rama «datos»
async function leer(env, dia, ext){
  const carpeta = ext ? "boletin_ext" : "boletin";
  const r = await env.DATOS.get(`qc/${carpeta}/` + dia, "json"); if (r) return r;
  try { const g = await fetch(`https://raw.githubusercontent.com/orlalv/metotec/datos/${carpeta}/${dia.replace(/-/g, "/")}.json`, { cf: { cacheTtl: 60 } });
    return g.ok ? await g.json() : null; } catch (e){ return null; }
}
export async function onRequestGet({ request, env }){
  if (!env.CLAVE_DOCENTE) return new Response("Falta configurar CLAVE_DOCENTE", { status: 500 });
  if (request.headers.get("x-clave") !== env.CLAVE_DOCENTE) return new Response("Clave incorrecta", { status: 401 });
  const u = new URL(request.url), pedido = u.searchParams.get("dia"), ext = u.searchParams.get("tipo") === "ext";
  if (pedido){
    if (!/^\d{4}-\d{2}-\d{2}$/.test(pedido)) return new Response("Fecha inválida", { status: 400 });
    const r = await leer(env, pedido, ext);
    return r ? json(await aplicar(env, r)) : json({ dia: pedido, vacio: true });
  }
  const hoy = new Date(Date.now() - 3 * 3600e3);
  for (let k = 0; k < 8; k++){
    const d = new Date(hoy - k * 864e5).toISOString().slice(0, 10), r = await leer(env, d, ext);
    if (r) return json(await aplicar(env, r));
  }
  return json({ dia: hoy.toISOString().slice(0, 10), vacio: true });
}
