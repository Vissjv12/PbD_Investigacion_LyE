// M6 (RF-09): descarga de reportes PDF, XLSX y CSV desde el backend.
// Sin dependencias de React ni de Vite para poder probarlo con node --test.

const NOMBRE_POR_DEFECTO = "reporte.pdf";

const TIPOS_ESPERADOS = {
  pdf: { prefijo: "application/pdf", error: "El servidor no devolvió un PDF.", defecto: "reporte.pdf" },
  xlsx: {
    prefijo: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    error: "El servidor no devolvió una hoja de cálculo XLSX.",
    defecto: "reporte.xlsx",
  },
  csv: { prefijo: "text/csv", error: "El servidor no devolvió un archivo CSV.", defecto: "reporte.csv" },
};

/** Extrae el nombre del archivo de la cabecera Content-Disposition; si no viene, usa uno genérico. */
export function nombreDesdeCabecera(cabecera, porDefecto = NOMBRE_POR_DEFECTO) {
  if (!cabecera) return porDefecto;
  const codificado = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(cabecera);
  if (codificado) {
    try { return limpiar(decodeURIComponent(codificado[1].trim()), porDefecto); } catch { /* se usa filename= */ }
  }
  const simple = /filename\s*=\s*"?([^";]+)"?/i.exec(cabecera);
  return simple ? limpiar(simple[1].trim(), porDefecto) : porDefecto;
}

function limpiar(nombre, porDefecto = NOMBRE_POR_DEFECTO) {
  const sinRuta = nombre.split(/[\/]/).pop();
  return sinRuta || porDefecto;
}

/**
 * Pide GET /evaluaciones/{id}/reporte (o ?formato=xlsx|csv) con el token de la sesión.
 * Devuelve { blob, nombre }; si falla, lanza un Error con el `detail` del backend y el `status`.
 */
export async function obtenerReporte({ base, token, evaluacionId, formato = "pdf", fetch: pedir = globalThis.fetch }) {
  if (!base) throw new Error("La descarga del reporte necesita la API real (configure VITE_API_URL).");
  if (!Number.isInteger(evaluacionId) || evaluacionId < 1) throw new Error("La evaluación no es válida.");
  const spec = TIPOS_ESPERADOS[formato] ?? TIPOS_ESPERADOS.pdf;
  const sufijo = formato === "pdf" ? "" : `?formato=${encodeURIComponent(formato)}`;
  const respuesta = await pedir(`${base}/evaluaciones/${evaluacionId}/reporte${sufijo}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!respuesta.ok) {
    const datos = await respuesta.json().catch(() => null);
    const detail = typeof datos?.detail === "string" ? datos.detail : "No se pudo generar el reporte.";
    throw Object.assign(new Error(detail), { status: respuesta.status });
  }
  const tipo = respuesta.headers.get("Content-Type") || "";
  if (!tipo.startsWith(spec.prefijo)) throw new Error(spec.error);
  return {
    blob: await respuesta.blob(),
    nombre: nombreDesdeCabecera(respuesta.headers.get("Content-Disposition"), spec.defecto),
  };
}
