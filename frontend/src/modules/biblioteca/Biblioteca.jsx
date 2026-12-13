import React, { useEffect, useRef, useState, useCallback } from "react";
import { biblioteca } from "../../api.mjs";
import { Ficha } from "../ficha/Ficha.jsx";

/**
 * Biblioteca de normas (M1 a M3, RF-01 a RF-04 y RF-16): catálogo de la familia activa con índice por grupos, mapa y
 * buscador, selector de familia y detalle de cada norma (componente `Ficha`) con el acceso a su documento oficial.
 */

function usarConsulta(cargar, clave) {
  const [consulta, cambiarConsulta] = useState({ clave: null });
  useEffect(() => {
    let activa = true;
    cargar(clave).then(
      (datos) => { if (activa) cambiarConsulta({ clave, datos }); },
      (error) => { if (activa) cambiarConsulta({ clave, error: error.message }); },
    );
    return () => { activa = false; };
  }, [cargar, clave]);
  return consulta.clave === clave ? consulta : {};
}

function normalizar(texto) {
  return texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

export function Biblioteca({ sesion = null, foco = null, alAbrirEvaluacion = null } = {}) {
  const { datos: familias, error } = usarConsulta(biblioteca.listarFamilias, "familias");
  const [familiaId, cambiarFamilia] = useState(null);
  const preferida = familias?.find(({ nombre }) => nombre.toLowerCase().includes("pbd")) ?? familias?.[0];
  const activa = familias?.find(({ id }) => id === familiaId) ?? preferida;

  return (
    <main className="biblioteca modulo">
      <div className="encabezado">
        <h1>Biblioteca de marcos y criterios PbD</h1>
        {activa && (
          <label>Colección / Familia
            <select value={activa.id} onChange={(evento) => cambiarFamilia(Number(evento.target.value))}>
              {familias.map(({ id, nombre }) => <option key={id} value={id}>{nombre}</option>)}
            </select>
          </label>
        )}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!familias && !error && <p role="status">Cargando familias…</p>}
      {familias?.length === 0 && <p role="status">Todavía no hay familias de normas.</p>}
      {activa && <Catalogo key={activa.id} familia={activa} sesion={sesion} foco={foco} alAbrirEvaluacion={alAbrirEvaluacion} />}
    </main>
  );
}

function Catalogo({ familia, sesion, foco, alAbrirEvaluacion }) {
  const { datos: normas, error } = usarConsulta(biblioteca.listarNormas, familia.id);
  const [busqueda, cambiarBusqueda] = useState("");
  const [causaFiltro, cambiarCausaFiltro] = useState("");
  const [aplicabilidadFiltro, cambiarAplicabilidadFiltro] = useState("");
  const [vista, cambiarVista] = useState("Índice");
  const [codigo, cambiarCodigo] = useState(null);
  const busquedaRef = useRef(null);
  const catalogoRef = useRef(null);
  const retornoCodigoRef = useRef(null);

  useEffect(() => {
    if (codigo !== null || retornoCodigoRef.current === null) return;
    const codigoObjetivo = retornoCodigoRef.current;
    retornoCodigoRef.current = null;
    const botonNorma = catalogoRef.current?.querySelector(`button.parte[data-codigo="${CSS.escape(codigoObjetivo)}"]`);
    if (botonNorma) {
      botonNorma.focus();
    } else {
      busquedaRef.current?.focus();
    }
  }, [codigo, normas, busqueda, vista]);

  function abrirDesdeCatalogo(parteCodigo) {
    retornoCodigoRef.current = parteCodigo;
    cambiarCodigo(parteCodigo);
  }

  const normaSeleccionada = (normas ?? []).find((norma) => norma.codigo === codigo);
  if (codigo) return (
    <Detalle
      key={codigo}
      familiaId={familia.id}
      normaId={normaSeleccionada?.id ?? null}
      codigo={codigo}
      sesion={sesion}
      foco={foco}
      alVolver={() => cambiarCodigo(null)}
      alAbrir={cambiarCodigo}
      alAbrirEvaluacion={alAbrirEvaluacion}
      codigosDisponibles={new Set((normas ?? []).map((norma) => norma.codigo))}
    />
  );
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!normas) return <p role="status">Cargando normas…</p>;
  if (normas.length === 0) return <p className="vacio" role="status">Esta familia todavía no tiene normas.</p>;

  const consulta = normalizar(busqueda.trim());
  const tieneMetadatosPbD = normas.some((n) => (n.causas_relacionadas?.length ?? 0) > 0);
  const visibles = normas.filter((norma) => {
    const coincideTexto = [norma.codigo, norma.codigo_oficial, norma.titulo, norma.titulo_resumido]
      .some((texto) => normalizar(texto).includes(consulta));
    const coincideCausa = !causaFiltro || (norma.causas_relacionadas ?? []).includes(causaFiltro);
    const coincideApp = !aplicabilidadFiltro || (norma.aplicabilidad_aapc ?? []).includes(aplicabilidadFiltro);
    return coincideTexto && coincideCausa && coincideApp;
  });
  const grupos = Map.groupBy(visibles, ({ grupo }) => grupo);

  return (
    <div ref={catalogoRef}>
      <div className="controles">
        <label htmlFor="busqueda">Buscar marco o criterio
          <input ref={busquedaRef} id="busqueda" type="search" value={busqueda} placeholder="Código, criterio o título" onChange={(e) => cambiarBusqueda(e.target.value)} />
        </label>
        {tieneMetadatosPbD && (
          <>
            <label>Causa (C1–C6)
              <select value={causaFiltro} onChange={(e) => cambiarCausaFiltro(e.target.value)}>
                <option value="">Todas</option>
                <option value="C1">C1 · Omisión de PbD</option>
                <option value="C2">C2 · Formación insuficiente</option>
                <option value="C3">C3 · Ambigüedad normativa</option>
                <option value="C4">C4 · SDKs no auditados</option>
                <option value="C5">C5 · Gestión de amenazas</option>
                <option value="C6">C6 · Métricas comerciales</option>
              </select>
            </label>
            <label>Aplicación
              <select value={aplicabilidadFiltro} onChange={(e) => cambiarAplicabilidadFiltro(e.target.value)}>
                <option value="">AA y PC</option>
                <option value="AA">Age Assurance (AA)</option>
                <option value="PC">Parental Control (PC)</option>
                <option value="Mixto">Mixto</option>
              </select>
            </label>
          </>
        )}
        {(busqueda || causaFiltro || aplicabilidadFiltro) && (
          <button type="button" onClick={() => { cambiarBusqueda(""); cambiarCausaFiltro(""); cambiarAplicabilidadFiltro(""); busquedaRef.current?.focus(); }}>
            Limpiar filtros
          </button>
        )}
        <div className="vistas" role="group" aria-label="Vista del catálogo">
          {["Índice", "Mapa"].map((opcion) => (
            <button type="button" key={opcion} aria-pressed={vista === opcion} onClick={() => cambiarVista(opcion)}>{opcion}</button>
          ))}
        </div>
      </div>
      <p className="contador" role="status">{visibles.length} de {normas.length} normas</p>
      {visibles.length === 0 ? <p className="vacio">No hay coincidencias.</p> : (
        <div className={vista === "Mapa" ? "mapa" : "indice"}>
          {vista === "Mapa" && <h2 className="raiz-mapa">{familia.nombre}</h2>}
          <div className="grupos">
            {[...grupos].map(([grupo, partes]) => (
              <section key={grupo}>
                {vista === "Mapa" ? <h3>{grupo}</h3> : <h2>{grupo}</h2>}
                <ul>
                  {partes.map((parte) => (
                    <li key={parte.id}>
                      <button className="parte" data-codigo={parte.codigo} type="button" onClick={() => abrirDesdeCatalogo(parte.codigo)}>
                        <span className="codigo">{parte.codigo}</span>
                        <strong>{parte.titulo_resumido}</strong>
                        <span className="edicion">
                          {parte.edicion}
                          {parte.causas_relacionadas?.length ? ` · ${parte.causas_relacionadas.join(", ")}` : ""}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function Detalle({ familiaId, normaId, codigo, sesion, foco, alVolver, alAbrir, alAbrirEvaluacion, codigosDisponibles }) {
  const cargar = useCallback((parte) => biblioteca.obtenerNorma(familiaId, parte), [familiaId]);
  const { datos, error } = usarConsulta(cargar, codigo);
  return (
    <>
      <button type="button" onClick={alVolver}>Volver al catálogo</button>
      {error && <p className="error" role="alert">{error}</p>}
      {!datos && !error && <p role="status">Cargando ficha…</p>}
      {datos && (
        <Ficha
          norma={datos}
          familiaId={familiaId}
          normaId={normaId}
          sesion={sesion}
          foco={foco}
          alAbrir={alAbrir}
          alAbrirEvaluacion={alAbrirEvaluacion}
          codigosDisponibles={codigosDisponibles}
        />
      )}
    </>
  );
}
