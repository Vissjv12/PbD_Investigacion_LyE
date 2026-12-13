// Cliente de la API de M4 y M5 (organizaciones, evaluaciones, respuestas, evidencias, historial y resumen).
//
// No importa api.mjs (que usa import.meta.env de Vite) para poder probarse con `node --test`: recibe la
// función `solicitar` y la sesión. El token vive en la sesión de React y solo se envía al servidor configurado.

export const LIMITE_ARCHIVO = 10 * 1024 * 1024; // el backend responde 413 por encima de 10 MiB

function consulta(parametros) {
  const partes = Object.entries(parametros).filter(([, valor]) => valor !== undefined && valor !== null && valor !== "");
  return partes.length ? `?${new URLSearchParams(partes.map(([clave, valor]) => [clave, String(valor)]))}` : "";
}

export function crearCliente(solicitar, sesion) {
  const autorizacion = { Authorization: `Bearer ${sesion.access_token}` };
  const enviar = (ruta, metodo = "GET", cuerpo) =>
    solicitar(ruta, {
      method: metodo,
      headers: cuerpo instanceof FormData ? autorizacion : { ...autorizacion, "Content-Type": "application/json" },
      ...(cuerpo === undefined ? {} : { body: cuerpo instanceof FormData ? cuerpo : JSON.stringify(cuerpo) }),
    });

  return {
    listarOrganizaciones: () => enviar("/organizaciones"),
    crearOrganizacion: (datos) => enviar("/organizaciones", "POST", datos),
    resumenOrganizacion: (id, familiaId) => enviar(`/organizaciones/${id}/resumen${consulta({ familia_id: familiaId })}`),
    listarEvaluaciones: (filtros = {}) =>
      enviar(`/evaluaciones${consulta({ organizacion_id: filtros.organizacionId, norma_id: filtros.normaId })}`),
    crearEvaluacion: (organizacionId, normaId) =>
      enviar("/evaluaciones", "POST", { organizacion_id: organizacionId, norma_id: normaId }),
    resumenEvaluacion: (id) => enviar(`/evaluaciones/${id}/resumen`),
    // `valor` null deja el ítem sin responder. Los campos que no se envían conservan su valor anterior.
    responder: (evaluacionId, itemId, valor, campos = {}) =>
      enviar(`/evaluaciones/${evaluacionId}/respuestas/${itemId}`, "PUT", { valor, ...campos }),
    listarEvidencias: (respuestaId) => enviar(`/respuestas/${respuestaId}/evidencias`),
    agregarEnlace: (respuestaId, ruta, descripcion, categoriaPbd, retenerHasta) => {
      const cuerpo = { tipo: "enlace", ruta, descripcion };
      if (categoriaPbd) cuerpo.categoria_pbd = categoriaPbd;
      if (retenerHasta) cuerpo.retener_hasta = retenerHasta;
      return enviar(`/respuestas/${respuestaId}/evidencias`, "POST", cuerpo);
    },
    adjuntarArchivo: (respuestaId, archivo, descripcion = "", categoriaPbd, retenerHasta) => {
      const formulario = new FormData();
      formulario.append("archivo", archivo);
      formulario.append("descripcion", descripcion);
      if (categoriaPbd) formulario.append("categoria_pbd", categoriaPbd);
      if (retenerHasta) formulario.append("retener_hasta", retenerHasta);
      return enviar(`/respuestas/${respuestaId}/archivos`, "POST", formulario);
    },
    listarTratamientos: (orgId) => enviar(`/organizaciones/${orgId}/tratamientos`),
    crearTratamiento: (orgId, datos) => enviar(`/organizaciones/${orgId}/tratamientos`, "POST", datos),
    eliminarTratamiento: (orgId, id) => enviar(`/organizaciones/${orgId}/tratamientos/${id}`, "DELETE"),
    listarTerceros: (orgId) => enviar(`/organizaciones/${orgId}/terceros`),
    crearTercero: (orgId, datos) => enviar(`/organizaciones/${orgId}/terceros`, "POST", datos),
    eliminarTercero: (orgId, id) => enviar(`/organizaciones/${orgId}/terceros/${id}`, "DELETE"),
    listarAmenazas: (orgId) => enviar(`/organizaciones/${orgId}/amenazas-pets`),
    crearAmenaza: (orgId, datos) => enviar(`/organizaciones/${orgId}/amenazas-pets`, "POST", datos),
    eliminarAmenaza: (orgId, id) => enviar(`/organizaciones/${orgId}/amenazas-pets/${id}`, "DELETE"),
  };
}
