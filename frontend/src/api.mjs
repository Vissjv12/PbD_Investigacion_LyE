import * as mock from "./mocks/biblioteca.mjs";

const configurada = import.meta.env.VITE_API_URL?.trim();
const base = configurada?.replace(/\/+$/, "");
export const urlApi = configurada === "/" ? globalThis.location?.origin : base;
export const esDemostracion = !configurada;

export async function solicitar(ruta, opciones) {
  const respuesta = await fetch(base + ruta, opciones);
  const datos = await respuesta.json().catch(() => null);
  if (!respuesta.ok) {
    const detail = typeof datos?.detail === "string" ? datos.detail : "No se pudo completar la solicitud.";
    throw Object.assign(new Error(detail), { status: respuesta.status });
  }
  if (datos === null) throw new Error("La API no devolvió una respuesta JSON.");
  return datos;
}

export const biblioteca = esDemostracion ? mock : {
  listarFamilias: () => solicitar("/familias"),
  listarNormas: (id) => solicitar(`/familias/${id}/normas`),
  obtenerNorma: (id, codigo) => solicitar(`/familias/${id}/normas/${encodeURIComponent(codigo)}`),
};

export async function iniciarSesion(correo, password) {
  if (!esDemostracion) {
    return solicitar("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ correo, password }),
    });
  }
  if (correo !== "demo@example.com" || password !== "iso-demo") {
    throw new Error("Correo o contraseña de demostración incorrectos.");
  }
  return { usuario: { nombre: "Usuario de demostración", rol: "consultor" } };
}

// El token vive en la sesión de React y se envía solo al servidor configurado.
export function administracion(sesion) {
  const enviar = (ruta, method = "GET", datos, tipo = "application/json") => solicitar(ruta, {
    method,
    headers: { Authorization: `Bearer ${sesion.access_token}`, "Content-Type": tipo },
    ...(datos === undefined ? {} : { body: typeof datos === "string" ? datos : JSON.stringify(datos) }),
  });
  return {
    listarUsuarios: () => enviar("/admin/usuarios"),
    guardarUsuario: (datos, id) => enviar(`/admin/usuarios${id ? `/${id}` : ""}`, id ? "PUT" : "POST", datos),
    deshabilitarUsuario: (id) => enviar(`/admin/usuarios/${id}`, "DELETE"),
    crearFamilia: (datos) => enviar("/admin/familias", "POST", datos),
    editarFamilia: (id, datos) => enviar(`/admin/familias/${id}`, "PUT", datos),
    eliminarFamilia: (id) => enviar(`/admin/familias/${id}`, "DELETE"),
    eliminarContenido: (id, codigo, apartado, item) => enviar(`/admin/familias/${id}/normas/${encodeURIComponent(codigo)}${apartado ? `/apartados/${encodeURIComponent(apartado)}` : ""}${item ? `/items/${encodeURIComponent(item)}` : ""}`, "DELETE"),
    importar: (id, texto, tipo) => enviar(`/admin/familias/${id}/normas/importar`, "POST", texto, tipo),
    listarProyectos: () => enviar("/organizaciones"),
    listarMiembrosProyecto: (orgId) => enviar(`/admin/proyectos/${orgId}/miembros`),
    agregarMiembroProyecto: (orgId, usuarioId) => enviar(`/admin/proyectos/${orgId}/miembros`, "POST", { usuario_id: usuarioId }),
    quitarMiembroProyecto: (orgId, usuarioId) => enviar(`/admin/proyectos/${orgId}/miembros/${usuarioId}`, "DELETE"),
    listarAuditoria: (limite = 100) => enviar(`/admin/auditoria?limite=${limite}`),
    purgarRetencion: () => enviar("/admin/retencion/purgar", "POST"),
  };
}
