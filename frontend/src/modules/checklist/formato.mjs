// Lógica pura de las pantallas de M4 y M5: etiquetas, formato de cifras y datos de los gráficos.
// No hay cálculo de cumplimiento aquí: el porcentaje y el estado vienen siempre de la API (ADR 0002).

import { LIMITE_ARCHIVO } from "./cliente.mjs";

export const VALORES = [
  { valor: "C", etiqueta: "Cumple" },
  { valor: "P", etiqueta: "Parcial" },
  { valor: "NC", etiqueta: "No cumple" },
  { valor: "NA", etiqueta: "No aplica" },
];

// El estado se muestra siempre con texto y con un símbolo, no solo con color (RNF-07).
export const ESTADOS = {
  "No iniciado": { clase: "no-iniciado", simbolo: "○" },
  "En inicio": { clase: "en-inicio", simbolo: "◔" },
  "En progreso": { clase: "en-progreso", simbolo: "◑" },
  "Casi conforme": { clase: "casi-conforme", simbolo: "◕" },
  "Conforme": { clase: "conforme", simbolo: "●" },
  "No aplica": { clase: "no-aplica", simbolo: "—" },
};

export function infoEstado(estado) {
  return ESTADOS[estado] ?? { clase: "no-iniciado", simbolo: "?" };
}

const unDecimal = new Intl.NumberFormat("es", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** Muestra el porcentaje tal como lo entrega la API (ya truncado a un decimal). Nulo es «—» (ADR 0002 §6). */
export function formatearPorcentaje(porcentaje) {
  return porcentaje === null || porcentaje === undefined ? "—" : `${unDecimal.format(porcentaje)} %`;
}

export function puedeEscribir(rol) {
  return rol === "admin" || rol === "evaluador";
}

/** «2026-12-02» pasa a «02/12/2026» sin pasar por Date, para que la zona horaria no mueva el día. */
export function formatearFecha(texto) {
  if (!texto) return "—";
  const dia = /^(\d{4})-(\d{2})-(\d{2})$/.exec(texto);
  if (dia) return `${dia[3]}/${dia[2]}/${dia[1]}`;
  const momento = new Date(texto);
  return Number.isNaN(momento.getTime()) ? texto : momento.toLocaleString("es-EC", { dateStyle: "short", timeStyle: "short" });
}

/** La organización elegida; si todavía no se eligió ninguna y solo existe una, esa misma. */
export function organizacionActiva(organizaciones, id) {
  if (!organizaciones) return undefined;
  return organizaciones.find((organizacion) => organizacion.id === id) ?? (organizaciones.length === 1 ? organizaciones[0] : undefined);
}

export function nombreNorma(norma) {
  return norma ? `${norma.codigo} · ${norma.titulo_resumido}` : "Norma";
}

/** Misma regla que el backend: solo http o https, sin espacios. Devuelve el mensaje de error o «». */
export function validarEnlace(texto) {
  const valor = (texto ?? "").trim();
  if (!valor) return "Escribe el enlace.";
  if (/\s/.test(valor)) return "El enlace no puede tener espacios.";
  try {
    const url = new URL(valor);
    return url.protocol === "http:" || url.protocol === "https:" ? "" : "El enlace debe empezar con http:// o https://.";
  } catch {
    return "El enlace no es válido.";
  }
}

export function validarArchivo(archivo) {
  if (!archivo) return "Elige un archivo.";
  if (archivo.size === 0) return "El archivo está vacío.";
  if (archivo.size > LIMITE_ARCHIVO) return "El archivo supera el máximo de 10 MiB.";
  return "";
}

export function totalDeItems(conteos) {
  return conteos.c + conteos.p + conteos.nc + conteos.na + conteos.sin_responder;
}

export function itemsRespondidos(conteos) {
  return totalDeItems(conteos) - conteos.sin_responder;
}

/**
 * Las brechas de la API traen código, valor y acción; el enunciado, el apartado y el responsable se leen de `apartados`.
 * `apartado_codigo` y `apartado_posicion` (orden del apartado en la norma) sirven para filtrar y ordenar las opciones (SC-01).
 */
export function brechasConDetalle(resumen) {
  const porCodigo = new Map();
  resumen.apartados.forEach((apartado, posicion) => {
    for (const item of apartado.items) porCodigo.set(item.codigo, { apartado, item, posicion });
  });
  return resumen.brechas.map((brecha) => {
    const origen = porCodigo.get(brecha.item);
    return {
      ...brecha,
      enunciado: origen?.item.enunciado ?? "",
      responsable: origen?.item.responsable ?? "",
      apartado: origen ? `${origen.apartado.codigo} · ${origen.apartado.nombre}` : "",
      apartado_codigo: origen?.apartado.codigo ?? "",
      apartado_posicion: origen?.posicion ?? -1,
    };
  });
}

/** Valor del filtro de responsable para las brechas cuyo ítem no tiene responsable registrado. */
export const SIN_RESPONSABLE = "__sin_responsable__";

const responsableDe = (brecha) => (brecha.responsable ?? "").trim() || SIN_RESPONSABLE;

/**
 * Opciones de los filtros de la lista de brechas (SC-01, RF-12): el proceso (apartado) y el responsable.
 * Solo se ofrecen valores que tienen al menos una brecha, cada uno con su cantidad. Los apartados siguen el orden de la
 * norma; los responsables van en orden alfabético y «Sin responsable» al final.
 */
export function opcionesDeFiltroBrechas(brechas) {
  const apartados = new Map();
  const responsables = new Map();
  for (const brecha of brechas) {
    if (brecha.apartado_codigo) {
      const actual = apartados.get(brecha.apartado_codigo)
        ?? { valor: brecha.apartado_codigo, texto: brecha.apartado, posicion: brecha.apartado_posicion, cantidad: 0 };
      actual.cantidad += 1;
      apartados.set(brecha.apartado_codigo, actual);
    }
    const quien = responsableDe(brecha);
    const actual = responsables.get(quien)
      ?? { valor: quien, texto: quien === SIN_RESPONSABLE ? "Sin responsable" : quien, cantidad: 0 };
    actual.cantidad += 1;
    responsables.set(quien, actual);
  }
  const porNombre = (a, b) => (a.valor === SIN_RESPONSABLE) - (b.valor === SIN_RESPONSABLE) || a.texto.localeCompare(b.texto, "es");
  return {
    apartados: [...apartados.values()].sort((a, b) => a.posicion - b.posicion),
    responsables: [...responsables.values()].sort(porNombre),
  };
}

/**
 * Filtros que siguen vigentes con las opciones actuales: un valor que ya no se ofrece (porque su última brecha se
 * resolvió tras «Actualizar») vuelve a «Todos». Quien guarda la selección debe sustituirla por este resultado; si solo la
 * oculta, la opción reaparece y el filtro se reactiva solo cuando vuelva a haber una brecha (SC-01, revisión del #54).
 */
export function filtrosVigentes(opciones, { apartado = "", responsable = "" } = {}) {
  const ofrece = (lista, valor) => lista.some((opcion) => opcion.valor === valor);
  return {
    apartado: ofrece(opciones.apartados, apartado) ? apartado : "",
    responsable: ofrece(opciones.responsables, responsable) ? responsable : "",
  };
}

/** Brechas que cumplen los filtros elegidos; un filtro vacío («Todos») no excluye nada. Conserva el orden de la API. */
export function filtrarBrechas(brechas, { apartado = "", responsable = "" } = {}) {
  return brechas.filter((brecha) =>
    (!apartado || brecha.apartado_codigo === apartado) && (!responsable || responsableDe(brecha) === responsable));
}

/**
 * Ítems en «Cumple» sin ninguna evidencia adjunta (CP-M5-13). Es solo un aviso: la fórmula de la guía (§4.5) no pide
 * evidencia, así que el porcentaje y el estado no cambian. Los datos salen del resumen, que ya trae `evidencias` por ítem.
 */
export function cumpleSinEvidencia(resumen) {
  return resumen.apartados.flatMap((apartado) =>
    apartado.items
      .filter((item) => item.valor === "C" && !item.evidencias)
      .map((item) => ({
        item: item.codigo,
        enunciado: item.enunciado,
        apartado: `${apartado.codigo} · ${apartado.nombre}`,
        responsable: item.responsable ?? "",
      })));
}

// Recharts no dibuja la barra ni su rótulo cuando el valor es 0. Se usa una barra mínima para que «0,0 %» y «—» se vean
// escritos; el rótulo y la tabla siempre muestran el valor real.
export const BARRA_MINIMA = 0.5;
export const barraDe = (porcentaje) => Math.max(porcentaje ?? 0, BARRA_MINIMA);

/** Datos del gráfico por apartado. Un apartado «No aplica» (porcentaje nulo) se dibuja con la barra mínima y se rotula «—». */
export function datosPorApartado(apartados) {
  return apartados.map(({ codigo, nombre, porcentaje }) => ({
    codigo,
    nombre,
    porcentaje,
    barra: barraDe(porcentaje),
    etiqueta: formatearPorcentaje(porcentaje),
  }));
}

/** Datos del gráfico por norma evaluada de una organización, rotuladas con el índice de la biblioteca. */
export function datosPorNorma(filas, indiceNormas) {
  const porId = new Map(indiceNormas.map((norma) => [norma.id, norma]));
  return filas.map((fila) => ({
    evaluacionId: fila.id,
    normaId: fila.norma_id,
    codigo: porId.get(fila.norma_id)?.codigo ?? `norma ${fila.norma_id}`,
    nombre: nombreNorma(porId.get(fila.norma_id)),
    porcentaje: fila.porcentaje,
    barra: barraDe(fila.porcentaje),
    estado: fila.estado,
    etiqueta: formatearPorcentaje(fila.porcentaje),
  }));
}

/** Historial de la más antigua a la más reciente, para que el gráfico se lea de izquierda a derecha. */
export function datosHistorial(evaluaciones) {
  return [...evaluaciones].reverse().map((evaluacion) => ({
    evaluacionId: evaluacion.id,
    fecha: formatearFecha(evaluacion.fecha),
    porcentaje: evaluacion.porcentaje,
    barra: barraDe(evaluacion.porcentaje),
    estado: evaluacion.estado,
    etiqueta: formatearPorcentaje(evaluacion.porcentaje),
  }));
}

/** Copia del resumen con la respuesta de un ítem cambiada, para mostrarla mientras llega la respuesta de la API. */
export function conItemActualizado(resumen, itemId, cambios) {
  return {
    ...resumen,
    apartados: resumen.apartados.map((apartado) => ({
      ...apartado,
      items: apartado.items.map((item) => (item.id === itemId ? { ...item, ...cambios } : item)),
    })),
  };
}
