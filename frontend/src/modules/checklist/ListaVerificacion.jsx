import React, { useCallback, useEffect, useRef, useState } from "react";
import { BarraConteos, Cifra } from "./componentes.jsx";
import { Evidencias } from "./Evidencias.jsx";
import { conItemActualizado, formatearFecha, formatearPorcentaje, itemsRespondidos, nombreNorma, totalDeItems, VALORES } from "./formato.mjs";

/**
 * Lista de verificación de una evaluación (M4, RF-06 a RF-08). Cada respuesta se guarda al elegirla y el
 * avance de arriba se actualiza con el resumen que entrega la API, sin recargar la página (CP-EVAL-13).
 */
export function ListaVerificacion({ api, evaluacionId, escribe, alActualizar, alVerTablero, alCerrar }) {
  const [resumen, cambiarResumen] = useState(null);
  const [errorGeneral, cambiarErrorGeneral] = useState("");
  const [errores, cambiarErrores] = useState({});
  const [soloPendientes, cambiarSoloPendientes] = useState(false);
  const titulo = useRef(null);
  const listaCargada = Boolean(resumen);
  const secuencia = useRef(0);
  const avisar = useRef(alActualizar);
  avisar.current = alActualizar;

  const refrescar = useCallback(async () => {
    const mia = ++secuencia.current;
    try {
      const datos = await api.resumenEvaluacion(evaluacionId);
      if (mia !== secuencia.current) return; // llegó una consulta más nueva
      cambiarResumen(datos);
      cambiarErrorGeneral("");
      avisar.current?.();
    } catch (error) {
      if (mia === secuencia.current) cambiarErrorGeneral(error.message);
    }
  }, [api, evaluacionId]);

  useEffect(() => {
    cambiarResumen(null);
    cambiarErrores({});
    refrescar();
    return () => { secuencia.current++; };
  }, [refrescar]);

  useEffect(() => {
    if (listaCargada) titulo.current?.focus();
  }, [listaCargada]);

  /** Guarda el valor (y, si se envían, los campos del detalle). Devuelve true si la API lo aceptó. */
  async function guardar(item, valor, campos = {}) {
    cambiarErrores((previos) => ({ ...previos, [item.id]: "" }));
    cambiarResumen((previo) => conItemActualizado(previo, item.id, { valor, ...campos }));
    let guardado = true;
    try {
      await api.responder(evaluacionId, item.id, valor, campos);
    } catch (error) {
      guardado = false;
      cambiarErrores((previos) => ({ ...previos, [item.id]: error.message }));
    }
    await refrescar(); // trae el porcentaje nuevo, o deshace el cambio si la API lo rechazó
    return guardado;
  }

  if (errorGeneral && !resumen) return <p className="error" role="alert">{errorGeneral}</p>;
  if (!resumen) return <p role="status">Cargando la lista de verificación…</p>;

  const { organizacion, norma, evaluacion, conteos } = resumen;
  const respondidos = itemsRespondidos(conteos);
  const total = totalDeItems(conteos);

  return (
    <section className="lista" aria-labelledby="titulo-lista">
      <div className="lista-resumen">
        <div>
          <h2 id="titulo-lista" ref={titulo} tabIndex={-1}>{nombreNorma(norma)}</h2>
          <p>{organizacion.nombre} · {formatearFecha(evaluacion.fecha)} · Evaluador: {evaluacion.evaluador}</p>
        </div>
        <div className="lista-avance" aria-live="polite">
          <Cifra etiqueta="Cumplimiento" porcentaje={resumen.porcentaje} estado={resumen.estado} />
          <p>
            <progress value={respondidos} max={total || 1} aria-label="Ítems respondidos" /> {respondidos} de {total} ítems respondidos
          </p>
        </div>
        <BarraConteos conteos={conteos} />
        <div className="acciones">
          <button type="button" aria-pressed={soloPendientes} onClick={() => cambiarSoloPendientes(!soloPendientes)}>
            Solo pendientes
          </button>
          <button type="button" onClick={alVerTablero}>Ver tablero</button>
          <button type="button" onClick={alCerrar}>Cerrar lista</button>
        </div>
      </div>

      {!escribe && (
        <p className="nota" role="note">Tu rol es de consulta: puedes ver las respuestas y las evidencias, pero no cambiarlas.</p>
      )}
      {errorGeneral && <p className="error" role="alert">{errorGeneral}</p>}

      {resumen.apartados.map((apartado) => {
        const visibles = soloPendientes ? apartado.items.filter((item) => item.valor === null) : apartado.items;
        return (
          <details className="apartado" key={apartado.codigo} open>
            <summary>
              <span className="codigo">{apartado.codigo}</span> {apartado.nombre}
              <span className="apartado-porcentaje">{formatearPorcentaje(apartado.porcentaje)}</span>
            </summary>
            {visibles.length === 0 ? (
              <p className="ayuda">No hay ítems pendientes en este apartado.</p>
            ) : (
              <ol className="items">
                {visibles.map((item) => (
                  <Item
                    key={item.id}
                    item={item}
                    api={api}
                    escribe={escribe}
                    error={errores[item.id]}
                    alGuardar={guardar}
                    alCambiarEvidencias={refrescar}
                  />
                ))}
              </ol>
            )}
          </details>
        );
      })}
    </section>
  );
}

function Item({ item, api, escribe, error, alGuardar, alCambiarEvidencias }) {
  const [abierto, cambiarAbierto] = useState(false);
  const nombre = `item-${item.id}`;
  return (
    <li className="item" id={nombre}>
      <div className="item-enunciado">
        <span className="codigo">{item.codigo}</span>
        <p>{item.enunciado}</p>
      </div>
      <fieldset className="respuesta" disabled={!escribe}>
        <legend className="solo-lectores">Respuesta del ítem {item.codigo}</legend>
        {VALORES.map(({ valor, etiqueta }) => (
          <label className="opcion" key={valor}>
            <input
              type="radio"
              name={nombre}
              value={valor}
              checked={item.valor === valor}
              onChange={() => alGuardar(item, valor)}
            />
            <span>{etiqueta}</span>
          </label>
        ))}
        {escribe && item.valor && (
          <button type="button" className="enlace" onClick={() => alGuardar(item, null)}>Quitar respuesta</button>
        )}
        {item.valor === null && <span className="sin-responder">Sin responder</span>}
      </fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      <details className="detalle" onToggle={(evento) => cambiarAbierto(evento.currentTarget.open)}>
        <summary>
          Detalle y evidencias ({item.evidencias} {item.evidencias === 1 ? "evidencia" : "evidencias"})
        </summary>
        {abierto && (
          <DetalleItem item={item} api={api} escribe={escribe} alGuardar={alGuardar} alCambiarEvidencias={alCambiarEvidencias} />
        )}
      </details>
    </li>
  );
}

function DetalleItem({ item, api, escribe, alGuardar, alCambiarEvidencias }) {
  const [campos, cambiarCampos] = useState({
    responsable: item.responsable,
    fecha: item.fecha ?? "",
    observacion: item.observacion,
    accion_mejora: item.accion_mejora,
  });
  const [mensaje, cambiarMensaje] = useState("");
  const respondido = item.valor !== null;
  const editable = escribe && respondido;
  const cambio = (campo) => (evento) => { cambiarCampos({ ...campos, [campo]: evento.target.value }); cambiarMensaje(""); };

  async function enviar(evento) {
    evento.preventDefault();
    const cuerpo = { responsable: campos.responsable, observacion: campos.observacion, accion_mejora: campos.accion_mejora };
    if (campos.fecha) cuerpo.fecha = campos.fecha; // una fecha vacía no se envía: la API no admite fechas nulas
    cambiarMensaje((await alGuardar(item, item.valor, cuerpo)) ? "Detalle guardado." : "");
  }

  const id = `item-${item.id}`;
  return (
    <div className="detalle-contenido">
      {!respondido && <p className="ayuda">Responde el ítem para registrar su detalle y sus evidencias.</p>}
      <form onSubmit={enviar} noValidate>
        <div className="campos">
          <label htmlFor={`${id}-responsable`}>Responsable
            <input id={`${id}-responsable`} value={campos.responsable} onChange={cambio("responsable")} disabled={!editable} maxLength={200} />
          </label>
          <label htmlFor={`${id}-fecha`}>Fecha
            <input id={`${id}-fecha`} type="date" value={campos.fecha} onChange={cambio("fecha")} disabled={!editable} />
          </label>
        </div>
        <label htmlFor={`${id}-observacion`}>Observación
          <textarea id={`${id}-observacion`} rows="2" value={campos.observacion} onChange={cambio("observacion")} disabled={!editable} />
        </label>
        <label htmlFor={`${id}-accion`}>
          Acción de mejora{item.valor === "P" || item.valor === "NC" ? " (aparece en las brechas del tablero)" : ""}
          <textarea id={`${id}-accion`} rows="2" value={campos.accion_mejora} onChange={cambio("accion_mejora")} disabled={!editable} />
        </label>
        {editable && <button type="submit">Guardar detalle</button>}
        {mensaje && <p className="exito" role="status">{mensaje}</p>}
      </form>
      {item.respuesta_id ? (
        <Evidencias api={api} respuestaId={item.respuesta_id} escribe={escribe} alCambiar={alCambiarEvidencias} />
      ) : (
        <p className="ayuda">Las evidencias se agregan después de responder el ítem.</p>
      )}
    </div>
  );
}
