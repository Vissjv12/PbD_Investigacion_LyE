import React, { useEffect, useMemo, useRef, useState } from "react";
import { esDemostracion, solicitar } from "../../api.mjs";
import { crearCliente } from "../checklist/cliente.mjs";
import { puedeEscribir } from "../checklist/formato.mjs";

const accesos = { gratuito: "Gratuito", pago: "De pago", institucional: "Institucional" };

function analizarEnlace(valor) {
  const texto = typeof valor === "string" ? valor.trim() : "";
  if (!texto) return { valido: false, href: "" };
  try {
    const url = new URL(texto);
    if (url.protocol === "https:" || url.protocol === "http:") {
      return { valido: true, href: url.href };
    }
  } catch {
    // URL inválida o malformada: se conserva la ficha visible sin romper la vista.
  }
  return { valido: false, href: "" };
}

function Lista({ titulo, valores }) {
  if (!valores?.length) return null;
  return (
    <section>
      <h3>{titulo}</h3>
      <ul>{valores.map((valor, indice) => <li key={indice}>{valor}</li>)}</ul>
    </section>
  );
}

export function Ficha({ norma, familiaId = null, normaId = null, sesion = null, foco = null, codigosDisponibles, alAbrir, alAbrirEvaluacion = null }) {
  const titulo = useRef(null);
  useEffect(() => { titulo.current?.focus(); }, []);
  const enlace = analizarEnlace(norma.enlace_oficial);
  const habilitadoEvaluar = !esDemostracion && Boolean(sesion?.access_token) && puedeEscribir(sesion?.usuario?.rol) && Boolean(normaId) && Boolean(alAbrirEvaluacion);
  const api = useMemo(() => (habilitadoEvaluar ? crearCliente(solicitar, sesion) : null), [habilitadoEvaluar, sesion]);
  const [destino, cambiarDestino] = useState({ estado: "inactivo", organizacionId: null, evaluacionId: null, aviso: "", error: "" });
  const [intento, cambiarIntento] = useState(0);
  const consultando = destino.estado === "inactivo" || destino.estado === "cargando";

  useEffect(() => {
    if (!api || !normaId) return;
    let activa = true;
    cambiarDestino({ estado: "cargando", organizacionId: null, evaluacionId: null, aviso: "", error: "" });

    (async () => {
      try {
        const organizaciones = await api.listarOrganizaciones();
        if (!activa) return;
        const orgFoco = foco?.organizacionId && organizaciones.some((o) => o.id === foco.organizacionId) ? foco.organizacionId : null;
        const orgObjetivo = orgFoco ?? (organizaciones.length === 1 ? organizaciones[0].id : null);

        if (!orgObjetivo) {
          cambiarDestino({
            estado: "listo",
            organizacionId: null,
            evaluacionId: null,
            aviso: organizaciones.length === 0
              ? "Todavía no hay organizaciones registradas. Crea una organización y una evaluación para esta norma."
              : "Hay varias organizaciones posibles. Elige una para abrir o crear la evaluación de esta norma.",
            error: "",
          });
          return;
        }

        const evaluaciones = await api.listarEvaluaciones({ organizacionId: orgObjetivo, normaId });
        if (!activa) return;
        const masReciente = evaluaciones[0] ?? null;
        cambiarDestino({
          estado: "listo",
          organizacionId: orgObjetivo,
          evaluacionId: masReciente?.id ?? null,
          aviso: masReciente ? "" : "No hay evaluación abierta para esta norma. Créala para comenzar.",
          error: "",
        });
      } catch (error) {
        if (activa) cambiarDestino({ estado: "error", organizacionId: null, evaluacionId: null, aviso: "", error: error.message });
      }
    })();

    return () => { activa = false; };
  }, [api, normaId, foco?.organizacionId, intento]);

  function abrirLista() {
    if (destino.estado === "error") {
      cambiarDestino({ estado: "cargando", organizacionId: null, evaluacionId: null, aviso: "", error: "" });
      cambiarIntento((anterior) => anterior + 1);
      return;
    }
    if (!alAbrirEvaluacion || destino.estado !== "listo") return;
    alAbrirEvaluacion({
      organizacionId: destino.organizacionId,
      evaluacionId: destino.evaluacionId,
      familiaId,
      normaId,
      aviso: destino.aviso,
    });
  }

  return (
    <article className="ficha">
      <div className="ficha-portada">
        <p className="codigo">{norma.codigo_oficial}</p>
        <h2 ref={titulo} tabIndex={-1}>{norma.titulo_resumido}</h2>
        <p>{norma.titulo}</p>
        <p>{norma.grupo} · Edición {norma.edicion}
          {norma.causas_relacionadas?.length ? ` · Causas: ${norma.causas_relacionadas.join(", ")}` : ""}
          {norma.aplicabilidad_aapc?.length ? ` · Aplicabilidad: ${norma.aplicabilidad_aapc.join(" / ")}` : ""}
        </p>
        <div className="ficha-acciones">
          {enlace.valido ? (
            <a className="primario" href={enlace.href} target="_blank" rel="noreferrer">Consultar fuente oficial</a>
          ) : (
            <span className="aviso-enlace" role="status">Enlace oficial no disponible o no válido.</span>
          )}
          <span className="acceso">{accesos[norma.tipo_acceso]}</span>
          {habilitadoEvaluar && (
            <button type="button" onClick={abrirLista} disabled={consultando}>
              {consultando ? "Comprobando evaluaciones…"
                : destino.estado === "error" ? "Reintentar consulta" : "Evaluar este marco"}
            </button>
          )}
        </div>
        {destino.error && <p className="error" role="alert">{destino.error}</p>}
      </div>
      <div className="ficha-contenido">
        <section><h3>Propósito</h3><p>{norma.proposito}</p></section>
        <section><h3>Introducción</h3><p className="introduccion">{norma.introduccion}</p></section>
        <Lista titulo="Audiencia" valores={norma.audiencia} />
        <Lista titulo="Perfiles relacionados" valores={norma.perfiles_relacionados} />
        <Lista titulo="Contenido principal" valores={norma.contenido_principal} />
        {norma.glosario?.length > 0 && (
          <section>
            <h3>Glosario compartido jurídico-técnico (C2 / C3)</h3>
            <div className="tabla-contenedor">
              <table className="tabla">
                <thead>
                  <tr><th scope="col">Término</th><th scope="col">Enfoque técnico</th><th scope="col">Enfoque legal / normativo</th></tr>
                </thead>
                <tbody>
                  {norma.glosario.map((g, i) => (
                    <tr key={i}>
                      <th scope="row">{g.termino}</th>
                      <td>{g.definicion_tecnica}</td>
                      <td>{g.definicion_legal}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
        <section>
          <h3>Marcos y normas vinculadas</h3>
          <ul>{(norma.normas_vinculadas ?? []).map(({ codigo, relacion }) => (
            <li key={codigo}>
              {codigosDisponibles.has(codigo) ? (
                <button type="button" className="enlace" onClick={() => alAbrir(codigo)}>{codigo}</button>
              ) : <strong>{codigo}</strong>} · {relacion}
            </li>
          ))}</ul>
        </section>
        <Lista titulo="Fuentes" valores={(norma.fuentes ?? []).map(({ referencia_apa }) => referencia_apa)} />
      </div>
    </article>
  );
}
