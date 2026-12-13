import React, { useCallback, useState } from "react";
import { usarCarga } from "./usarCarga.mjs";

/**
 * Panel de contexto Privacy by Design de un proyecto AA/PC (PBD-01, PBD-04, PBD-05, PBD-06):
 * gestiona inventario de datos/retención/consentimiento, terceros/SDKs y modelado de amenazas/PETs.
 */
export function ContextoPbD({ api, organizacion, escribe }) {
  const [pestana, cambiarPestana] = useState("tratamientos");

  return (
    <section className="tarjeta" aria-labelledby="titulo-contexto-pbd">
      <h2 id="titulo-contexto-pbd">Contexto Privacy by Design de {organizacion.nombre}</h2>
      <p className="ayuda">
        Registra los datos procesados, SDKs de terceros y amenazas/PETs del proyecto AA/PC. Estos registros alimentan
        las alertas del tablero (M5) y los anexos auditables del reporte (M6).
      </p>
      <div className="vistas" role="tablist" aria-label="Registros PbD del proyecto">
        {[
          { id: "tratamientos", label: "Datos y consentimiento (PBD-01/04)" },
          { id: "terceros", label: "Terceros y SDKs (PBD-05)" },
          { id: "amenazas", label: "Amenazas y PETs (PBD-06)" },
        ].map(({ id, label }) => (
          <button key={id} type="button" role="tab" aria-selected={pestana === id} aria-pressed={pestana === id} onClick={() => cambiarPestana(id)}>
            {label}
          </button>
        ))}
      </div>

      {pestana === "tratamientos" && <SeccionTratamientos api={api} orgId={organizacion.id} escribe={escribe} />}
      {pestana === "terceros" && <SeccionTerceros api={api} orgId={organizacion.id} escribe={escribe} />}
      {pestana === "amenazas" && <SeccionAmenazas api={api} orgId={organizacion.id} escribe={escribe} />}
    </section>
  );
}

function SeccionTratamientos({ api, orgId, escribe }) {
  const cargar = useCallback(() => api.listarTratamientos(orgId), [api, orgId]);
  const { datos, error, recargar } = usarCarga(cargar);
  const [estado, setEstado] = useState({ enviando: false, error: "" });

  async function crear(e) {
    e.preventDefault();
    const form = e.currentTarget;
    const fd = new FormData(form);
    const plazoRaw = fd.get("plazo_retencion_dias");
    setEstado({ enviando: true, error: "" });
    try {
      await api.crearTratamiento(orgId, {
        categoria_dato: String(fd.get("categoria_dato") || "").trim(),
        finalidad: String(fd.get("finalidad") || "").trim(),
        atributo_minimo: fd.get("atributo_minimo") === "on",
        descripcion_atributo: String(fd.get("descripcion_atributo") || "").trim(),
        plazo_retencion_dias: plazoRaw === "" ? null : Number(plazoRaw),
        mecanismo_borrado: String(fd.get("mecanismo_borrado") || "").trim(),
        consentimiento_verificable: String(fd.get("consentimiento_verificable") || "pendiente"),
        privacidad_por_defecto: fd.get("privacidad_por_defecto") === "on",
      });
      form.reset();
      setEstado({ enviando: false, error: "" });
      recargar();
    } catch (err) {
      setEstado({ enviando: false, error: err.message });
    }
  }

  return (
    <div>
      {error && <p className="error" role="alert">{error}</p>}
      {datos?.length === 0 && <p className="ayuda">Sin tratamientos de datos registrados todavía.</p>}
      {datos?.length > 0 && (
        <div className="tabla-contenedor">
          <table className="tabla">
            <thead>
              <tr>
                <th>Dato</th><th>Finalidad</th><th>Atributo mínimo</th><th>Retención (días)</th><th>Consentimiento</th><th>Por defecto</th>
                {escribe && <th>Acción</th>}
              </tr>
            </thead>
            <tbody>
              {datos.map((t) => (
                <tr key={t.id}>
                  <th scope="row">{t.categoria_dato}</th>
                  <td>{t.finalidad}</td>
                  <td>{t.atributo_minimo ? "Sí" : "No"} {t.descripcion_atributo ? `(${t.descripcion_atributo})` : ""}</td>
                  <td>{t.plazo_retencion_dias ?? "Sin definir"}</td>
                  <td>{t.consentimiento_verificable}</td>
                  <td>{t.privacidad_por_defecto ? "Sí" : "No"}</td>
                  {escribe && (
                    <td><button type="button" onClick={() => api.eliminarTratamiento(orgId, t.id).then(recargar)}>Quitar</button></td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {escribe && (
        <form className="formulario" onSubmit={crear}>
          <h3>Registrar tratamiento de dato</h3>
          <div className="campos">
            <label>Categoría de dato<input name="categoria_dato" required placeholder="Ej. Umbral de edad / Ubicación" /></label>
            <label>Finalidad declarada<input name="finalidad" required placeholder="Ej. Verificar mayoría de edad" /></label>
            <label>Atributo mínimo usado<input name="descripcion_atributo" placeholder="Ej. Booleano >=18 (ZKP)" /></label>
            <label>Plazo retención (días)<input name="plazo_retencion_dias" type="number" min="0" placeholder="0 = efímero" /></label>
            <label>Mecanismo de borrado<input name="mecanismo_borrado" placeholder="Ej. Purga automática tras sesión" /></label>
            <label>Consentimiento
              <select name="consentimiento_verificable" defaultValue="verificable">
                <option value="verificable">Verificable</option>
                <option value="pendiente">Pendiente</option>
                <option value="no_aplica">No aplica</option>
              </select>
            </label>
          </div>
          <label><input type="checkbox" name="atributo_minimo" defaultChecked /> Cumple minimización al atributo mínimo</label>{" "}
          <label><input type="checkbox" name="privacidad_por_defecto" defaultChecked /> Privacidad por defecto activa</label>
          {estado.error && <p className="error" role="alert">{estado.error}</p>}
          <div className="acciones">
            <button type="submit" className="primario" disabled={estado.enviando}>Agregar tratamiento</button>
          </div>
        </form>
      )}
    </div>
  );
}

function SeccionTerceros({ api, orgId, escribe }) {
  const cargar = useCallback(() => api.listarTerceros(orgId), [api, orgId]);
  const { datos, error, recargar } = usarCarga(cargar);
  const [estado, setEstado] = useState({ enviando: false, error: "" });

  async function crear(e) {
    e.preventDefault();
    const form = e.currentTarget;
    const fd = new FormData(form);
    setEstado({ enviando: true, error: "" });
    try {
      await api.crearTercero(orgId, {
        nombre: String(fd.get("nombre") || "").trim(),
        tipo: String(fd.get("tipo") || "analitica"),
        proveedor: String(fd.get("proveedor") || "").trim(),
        datos_transferidos: String(fd.get("datos_transferidos") || "").trim(),
        base_autorizacion: String(fd.get("base_autorizacion") || "").trim(),
        auditado: fd.get("auditado") === "on",
        fecha_revision: fd.get("fecha_revision") || null,
      });
      form.reset();
      setEstado({ enviando: false, error: "" });
      recargar();
    } catch (err) {
      setEstado({ enviando: false, error: err.message });
    }
  }

  return (
    <div>
      {error && <p className="error" role="alert">{error}</p>}
      {datos?.length === 0 && <p className="ayuda">Sin terceros ni SDKs registrados todavía.</p>}
      {datos?.length > 0 && (
        <div className="tabla-contenedor">
          <table className="tabla">
            <thead>
              <tr>
                <th>SDK / Tercero</th><th>Tipo</th><th>Proveedor</th><th>Datos transferidos</th><th>Auditado</th>
                {escribe && <th>Acción</th>}
              </tr>
            </thead>
            <tbody>
              {datos.map((s) => (
                <tr key={s.id}>
                  <th scope="row">{s.nombre}</th>
                  <td>{s.tipo}</td>
                  <td>{s.proveedor || "—"}</td>
                  <td>{s.datos_transferidos || "—"}</td>
                  <td>{s.auditado ? "Sí" : "Pendiente"}</td>
                  {escribe && (
                    <td><button type="button" onClick={() => api.eliminarTercero(orgId, s.id).then(recargar)}>Quitar</button></td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {escribe && (
        <form className="formulario" onSubmit={crear}>
          <h3>Registrar tercero / SDK</h3>
          <div className="campos">
            <label>Nombre SDK / servicio<input name="nombre" required placeholder="Ej. Firebase Analytics / Proveedor AA" /></label>
            <label>Tipo
              <select name="tipo" defaultValue="analitica">
                <option value="analitica">Analítica</option>
                <option value="verificacion_edad">Verificación de edad</option>
                <option value="autenticacion">Autenticación</option>
                <option value="publicidad">Publicidad</option>
                <option value="cloud">Nube / Infraestructura</option>
              </select>
            </label>
            <label>Proveedor<input name="proveedor" placeholder="Nombre del proveedor" /></label>
            <label>Datos transferidos<input name="datos_transferidos" placeholder="Ej. ID de sesión, eventos técnicos" /></label>
            <label>Base de autorización<input name="base_autorizacion" placeholder="Ej. DPA + Consentimiento parental" /></label>
            <label>Fecha de revisión<input name="fecha_revision" type="date" /></label>
          </div>
          <label><input type="checkbox" name="auditado" /> SDK auditado (sin telemetría oculta)</label>
          {estado.error && <p className="error" role="alert">{estado.error}</p>}
          <div className="acciones">
            <button type="submit" className="primario" disabled={estado.enviando}>Agregar tercero/SDK</button>
          </div>
        </form>
      )}
    </div>
  );
}

function SeccionAmenazas({ api, orgId, escribe }) {
  const cargar = useCallback(() => api.listarAmenazas(orgId), [api, orgId]);
  const { datos, error, recargar } = usarCarga(cargar);
  const [estado, setEstado] = useState({ enviando: false, error: "" });

  async function crear(e) {
    e.preventDefault();
    const form = e.currentTarget;
    const fd = new FormData(form);
    setEstado({ enviando: true, error: "" });
    try {
      await api.crearAmenaza(orgId, {
        metodologia: String(fd.get("metodologia") || "LINDDUN"),
        descripcion_amenaza: String(fd.get("descripcion_amenaza") || "").trim(),
        severidad: String(fd.get("severidad") || "alta"),
        pet_evaluada: String(fd.get("pet_evaluada") || "").trim(),
        metricas_sesgo_umbral: String(fd.get("metricas_sesgo_umbral") || "").trim(),
        mitigacion: String(fd.get("mitigacion") || "").trim(),
        estado: String(fd.get("estado") || "abierta"),
      });
      form.reset();
      setEstado({ enviando: false, error: "" });
      recargar();
    } catch (err) {
      setEstado({ enviando: false, error: err.message });
    }
  }

  return (
    <div>
      {error && <p className="error" role="alert">{error}</p>}
      {datos?.length === 0 && <p className="ayuda">Sin amenazas ni PETs evaluadas todavía.</p>}
      {datos?.length > 0 && (
        <div className="tabla-contenedor">
          <table className="tabla">
            <thead>
              <tr>
                <th>Marco</th><th>Amenaza</th><th>Severidad</th><th>PET evaluada</th><th>Métricas / Sesgo</th><th>Estado</th>
                {escribe && <th>Acción</th>}
              </tr>
            </thead>
            <tbody>
              {datos.map((a) => (
                <tr key={a.id}>
                  <th scope="row">{a.metodologia}</th>
                  <td>{a.descripcion_amenaza}</td>
                  <td>{a.severidad}</td>
                  <td>{a.pet_evaluada || "—"}</td>
                  <td>{a.metricas_sesgo_umbral || "—"}</td>
                  <td>{a.estado}</td>
                  {escribe && (
                    <td><button type="button" onClick={() => api.eliminarAmenaza(orgId, a.id).then(recargar)}>Quitar</button></td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {escribe && (
        <form className="formulario" onSubmit={crear}>
          <h3>Registrar amenaza y evaluación de PET</h3>
          <div className="campos">
            <label>Metodología
              <select name="metodologia" defaultValue="LINDDUN">
                <option value="LINDDUN">LINDDUN</option>
                <option value="STRIDE">STRIDE</option>
                <option value="OWASP A04">OWASP A04</option>
              </select>
            </label>
            <label>Severidad
              <select name="severidad" defaultValue="alta">
                <option value="alta">Alta</option>
                <option value="media">Media</option>
                <option value="baja">Baja</option>
              </select>
            </label>
            <label>Estado
              <select name="estado" defaultValue="abierta">
                <option value="abierta">Abierta</option>
                <option value="mitigada">Mitigada</option>
                <option value="aceptada">Aceptada</option>
              </select>
            </label>
            <label>Descripción de amenaza<input name="descripcion_amenaza" required placeholder="Ej. Vinculabilidad de identidad del menor" /></label>
            <label>PET / Clasificador evaluado<input name="pet_evaluada" placeholder="Ej. DID/VC + ZKP o Clasificador de voz" /></label>
            <label>Métricas de precisión / sesgo en umbral<input name="metricas_sesgo_umbral" placeholder="Ej. Error ±1 año en umbral 18" /></label>
            <label>Mitigación<input name="mitigacion" placeholder="Ej. Emisión de token efímero no vinculable" /></label>
          </div>
          {estado.error && <p className="error" role="alert">{estado.error}</p>}
          <div className="acciones">
            <button type="submit" className="primario" disabled={estado.enviando}>Agregar amenaza/PET</button>
          </div>
        </form>
      )}
    </div>
  );
}
