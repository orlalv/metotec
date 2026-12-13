// GET /api/clave: comprueba la clave del control de calidad (cabecera x-clave = CLAVE_DOCENTE). 204 si es correcta, 401 si no.
export async function onRequestGet({ request, env }){
  if (!env.CLAVE_DOCENTE) return new Response("Falta configurar CLAVE_DOCENTE", { status: 500 });
  return new Response(null, { status: request.headers.get("x-clave") === env.CLAVE_DOCENTE ? 204 : 401, headers: { "Cache-Control": "no-store" } });
}
