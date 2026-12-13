import React, { useCallback, useState } from "react";
import { validarArchivo, validarEnlace } from "./formato.mjs";
import { usarCarga } from "./usarCarga.mjs";

const esEnlaceWeb = (ruta) => /^https?:\/\//i.test(ruta);

const CATEGORIAS_PBD = [
  { valor: "inventario_datos", texto: "Inventario de datos / minimización (PBD-01)" },
  { valor: "acta_interesados", texto: "Acta de interesados / proporcionalidad (PBD-02)" },
  { valor: "prueba_defecto", texto: "Prueba de privacidad por defecto (PBD-03)" },
  { valor: "flujo_consentimiento", texto: "Flujo de consentimiento / retención (PBD-04)" },
  { valor: "inventario_sdk", texto: "Inventario / auditoría de SDKs (PBD-05)" },
  { valor: "modelo_amenazas", texto: "Modelado de amenazas / evaluación PET (PBD-06)" },
  { valor: "matriz_trazabilidad", texto: "Matriz de trazabilidad / revisión (PBD-07)" },
  { valor: "otro", texto: "Otra evidencia" },
];

const ETIQUETA_CATEGORIA = Object.fromEntries(CATEGORIAS_PBD.map(({ valor, texto }) => [valor, texto]));

/**
 * Evidencias de una respuesta (RF-06, M4): muestra metadatos PbD, plazo de retención y permite
 * agregar enlaces o archivos validados (hasta 10 MiB, validación MIME en servidor).
 */
export function Evidencias({ api, respuestaId, escribe, alCambiar }) {
  const cargar = useCallback(() => api.listarEvidencias(respuestaId), [api, respuestaId]);
  const { datos, error, recargar } = usarCarga(cargar);

  return (
    <div className="evidencias">
      <h4>Evidencias</h4>
      {error && <p className="error" role="alert">{error}</p>}
      {!datos && !error && <p role="status">Cargando evidencias…</p>}
      {datos?.length === 0 && <p className="ayuda">Este ítem todavía no tiene evidencias.</p>}
      {datos?.length > 0 && (
        <ul className="evidencias-lista">
          {datos.map((evidencia) => (
            <li key={evidencia.id}>
              {evidencia.tipo === "enlace" && esEnlaceWeb(evidencia.ruta) ? (
                <a href={evidencia.ruta} target="_blank" rel="noopener noreferrer">{evidencia.descripcion}</a>
              ) : (
                <span>{evidencia.descripcion}</span>
              )}{" "}
              <span className="etiqueta">{evidencia.tipo === "enlace" ? "enlace" : "archivo"}</span>{" "}
              {evidencia.categoria_pbd && evidencia.categoria_pbd !== "otro" && (
                <span className="etiqueta">{ETIQUETA_CATEGORIA[evidencia.categoria_pbd] || evidencia.categoria_pbd}</span>
              )}{" "}
              {evidencia.retener_hasta && (
                <span className="ayuda">Retener hasta: {evidencia.retener_hasta}</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {escribe && (
        <>
          <FormularioEnlace api={api} respuestaId={respuestaId} alGuardar={() => { recargar(); alCambiar(); }} />
          <FormularioArchivo api={api} respuestaId={respuestaId} alGuardar={() => { recargar(); alCambiar(); }} />
        </>
      )}
    </div>
  );
}

function FormularioEnlace({ api, respuestaId, alGuardar }) {
  const [campos, cambiarCampos] = useState({ ruta: "", descripcion: "", categoria_pbd: "otro", retener_hasta: "" });
  const [estado, cambiarEstado] = useState({ enviando: false, error: "" });

  async function enviar(evento) {
    evento.preventDefault();
    const problema = validarEnlace(campos.ruta) || (campos.descripcion.trim() ? "" : "Escribe una descripción.");
    if (problema) return cambiarEstado({ enviando: false, error: problema });
    cambiarEstado({ enviando: true, error: "" });
    try {
      await api.agregarEnlace(
        respuestaId,
        campos.ruta.trim(),
        campos.descripcion.trim(),
        campos.categoria_pbd,
        campos.retener_hasta || undefined,
      );
      cambiarCampos({ ruta: "", descripcion: "", categoria_pbd: "otro", retener_hasta: "" });
      cambiarEstado({ enviando: false, error: "" });
      alGuardar();
    } catch (error) {
      cambiarEstado({ enviando: false, error: error.message });
    }
  }

  return (
    <form className="evidencia-form" onSubmit={enviar} noValidate>
      <h5>Agregar un enlace</h5>
      <label>Enlace (http o https)
        <input type="url" value={campos.ruta} onChange={(e) => cambiarCampos({ ...campos, ruta: e.target.value })} placeholder="https://" />
      </label>
      <label>Descripción
        <input value={campos.descripcion} onChange={(e) => cambiarCampos({ ...campos, descripcion: e.target.value })} />
      </label>
      <label>Categoría PbD
        <select value={campos.categoria_pbd} onChange={(e) => cambiarCampos({ ...campos, categoria_pbd: e.target.value })}>
          {CATEGORIAS_PBD.map(({ valor, texto }) => <option key={valor} value={valor}>{texto}</option>)}
        </select>
      </label>
      <label>Retener hasta (opcional)
        <input type="date" value={campos.retener_hasta} onChange={(e) => cambiarCampos({ ...campos, retener_hasta: e.target.value })} />
      </label>
      {estado.error && <p className="error" role="alert">{estado.error}</p>}
      <button type="submit" disabled={estado.enviando}>{estado.enviando ? "Guardando…" : "Agregar enlace"}</button>
    </form>
  );
}

function FormularioArchivo({ api, respuestaId, alGuardar }) {
  const [descripcion, cambiarDescripcion] = useState("");
  const [categoriaPbd, cambiarCategoriaPbd] = useState("otro");
  const [retenerHasta, cambiarRetenerHasta] = useState("");
  const [archivo, cambiarArchivo] = useState(null);
  const [reinicio, cambiarReinicio] = useState(0);
  const [estado, cambiarEstado] = useState({ enviando: false, error: "" });

  async function enviar(evento) {
    evento.preventDefault();
    const problema = validarArchivo(archivo);
    if (problema) return cambiarEstado({ enviando: false, error: problema });
    cambiarEstado({ enviando: true, error: "" });
    try {
      await api.adjuntarArchivo(respuestaId, archivo, descripcion.trim(), categoriaPbd, retenerHasta || undefined);
      cambiarDescripcion("");
      cambiarCategoriaPbd("otro");
      cambiarRetenerHasta("");
      cambiarArchivo(null);
      cambiarReinicio((n) => n + 1);
      cambiarEstado({ enviando: false, error: "" });
      alGuardar();
    } catch (error) {
      cambiarEstado({ enviando: false, error: error.message });
    }
  }

  return (
    <form className="evidencia-form" onSubmit={enviar} noValidate>
      <h5>Adjuntar un archivo (máximo 10 MiB; PDF, imagen, DOCX, XLSX, CSV, JSON, YAML, BPMN, TXT)</h5>
      <label>Archivo
        <input key={reinicio} type="file" onChange={(e) => cambiarArchivo(e.target.files[0] ?? null)} />
      </label>
      <label>Descripción (opcional)
        <input value={descripcion} onChange={(e) => cambiarDescripcion(e.target.value)} />
      </label>
      <label>Categoría PbD
        <select value={categoriaPbd} onChange={(e) => cambiarCategoriaPbd(e.target.value)}>
          {CATEGORIAS_PBD.map(({ valor, texto }) => <option key={valor} value={valor}>{texto}</option>)}
        </select>
      </label>
      <label>Retener hasta (opcional)
        <input type="date" value={retenerHasta} onChange={(e) => cambiarRetenerHasta(e.target.value)} />
      </label>
      {estado.error && <p className="error" role="alert">{estado.error}</p>}
      <button type="submit" disabled={estado.enviando}>{estado.enviando ? "Subiendo…" : "Adjuntar archivo"}</button>
    </form>
  );
}
