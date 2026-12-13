import test from "node:test";
import assert from "node:assert/strict";
import {
  brechasConDetalle,
  conItemActualizado,
  cumpleSinEvidencia,
  BARRA_MINIMA,
  datosHistorial,
  datosPorApartado,
  datosPorNorma,
  filtrarBrechas,
  filtrosVigentes,
  formatearFecha,
  formatearPorcentaje,
  infoEstado,
  itemsRespondidos,
  opcionesDeFiltroBrechas,
  organizacionActiva,
  puedeEscribir,
  SIN_RESPONSABLE,
  totalDeItems,
  validarArchivo,
  validarEnlace,
} from "./formato.mjs";

const resumen = {
  apartados: [
    { codigo: "A1", nombre: "Planificación", porcentaje: 50.0, items: [
      { id: 1, codigo: "A1.1", enunciado: "Se define el plan", valor: "P", responsable: "Ana", evidencias: 0 },
      { id: 2, codigo: "A1.2", enunciado: "Se aprueba el plan", valor: "C", responsable: "", evidencias: 1 },
    ] },
    { codigo: "A2", nombre: "Cierre", porcentaje: null, items: [
      { id: 3, codigo: "A2.1", enunciado: "Se cierra el proyecto", valor: "NC", responsable: "Luis", evidencias: 0 },
    ] },
  ],
  brechas: [
    { item: "A2.1", valor: "NC", accion_mejora: "Cerrar" },
    { item: "A1.1", valor: "P", accion_mejora: "" },
  ],
};

test("CP-M5-11: el porcentaje se muestra tal como lo entrega la API, con un decimal y coma", () => {
  assert.equal(formatearPorcentaje(75), "75,0 %");
  assert.equal(formatearPorcentaje(39.9), "39,9 %"); // truncado por la API: no se vuelve a redondear
  assert.equal(formatearPorcentaje(99.9), "99,9 %");
  assert.equal(formatearPorcentaje(100), "100,0 %");
  assert.equal(formatearPorcentaje(0), "0,0 %");
});

test("CP-M5-03: un porcentaje nulo (No aplica) se muestra como «—», nunca como 0", () => {
  assert.equal(formatearPorcentaje(null), "—");
  assert.equal(formatearPorcentaje(undefined), "—");
  assert.notEqual(formatearPorcentaje(null), formatearPorcentaje(0));
});

test("CP-M5-11: cada estado tiene texto y un símbolo propio, no solo color", () => {
  const estados = ["No iniciado", "En inicio", "En progreso", "Casi conforme", "Conforme", "No aplica"];
  const simbolos = estados.map((estado) => infoEstado(estado).simbolo);
  assert.equal(new Set(simbolos).size, estados.length);
  assert.equal(infoEstado("Inventado").simbolo, "?");
});

test("CP-E2E-03: solo el administrador y el evaluador pueden escribir", () => {
  assert.equal(puedeEscribir("admin"), true);
  assert.equal(puedeEscribir("evaluador"), true);
  assert.equal(puedeEscribir("consultor"), false);
  assert.equal(puedeEscribir(undefined), false);
});

test("las fechas sin hora no se mueven de día por la zona horaria", () => {
  assert.equal(formatearFecha("2026-12-02"), "02/12/2026");
  assert.equal(formatearFecha(null), "—");
  assert.equal(formatearFecha("no es fecha"), "no es fecha");
});

test("CP-EVAL-09: el enlace de evidencia debe ser http o https y sin espacios", () => {
  assert.equal(validarEnlace("https://ejemplo.org/acta?id=7#final"), "");
  assert.equal(validarEnlace("http://ejemplo.org"), "");
  for (const malo of ["", "   ", "ftp://ejemplo.org", "javascript:alert(1)", "no es un enlace", "https://ejemplo .org"]) {
    assert.notEqual(validarEnlace(malo), "", malo);
  }
});

test("CP-EVAL-16: el archivo no puede estar vacío ni pasar de 10 MiB", () => {
  assert.equal(validarArchivo({ size: 10 * 1024 * 1024 }), "");
  assert.notEqual(validarArchivo({ size: 10 * 1024 * 1024 + 1 }), "");
  assert.notEqual(validarArchivo({ size: 0 }), "");
  assert.notEqual(validarArchivo(null), "");
});

test("los conteos dan el total de ítems y los respondidos", () => {
  const conteos = { c: 5, p: 2, nc: 1, na: 2, sin_responder: 3 };
  assert.equal(totalDeItems(conteos), 13);
  assert.equal(itemsRespondidos(conteos), 10);
});

test("CP-M5-04: las brechas completan enunciado, apartado y responsable y conservan el orden de la API", () => {
  const brechas = brechasConDetalle(resumen);
  assert.deepEqual(brechas.map((b) => b.item), ["A2.1", "A1.1"]); // primero las no conformes
  assert.equal(brechas[0].enunciado, "Se cierra el proyecto");
  assert.equal(brechas[0].apartado, "A2 · Cierre");
  assert.equal(brechas[0].responsable, "Luis");
  assert.equal(brechas[1].accion_mejora, "");
});

test("una brecha de un ítem desconocido no rompe la pantalla", () => {
  const [brecha] = brechasConDetalle({ ...resumen, brechas: [{ item: "X.9", valor: "NC", accion_mejora: "" }] });
  assert.equal(brecha.enunciado, "");
  assert.equal(brecha.apartado, "");
});

// SC-01 (RF-12): filtro de la lista de brechas por proceso (apartado) y por responsable.
const resumenFiltro = {
  apartados: [
    { codigo: "GP.1", nombre: "Planificación", items: [
      { codigo: "GP.1.1", enunciado: "Plan", valor: "NC", responsable: "Ana" },
      { codigo: "GP.1.2", enunciado: "Riesgos", valor: "P", responsable: "Luis" },
      { codigo: "GP.1.3", enunciado: "Cronograma", valor: "C", responsable: "Ana" },
    ] },
    { codigo: "GP.2", nombre: "Ejecución", items: [
      { codigo: "GP.2.1", enunciado: "Avance", valor: "P", responsable: "" },
      { codigo: "GP.2.2", enunciado: "Actas", valor: "NC", responsable: "   " },
    ] },
    { codigo: "IS.1", nombre: "Inicio", items: [
      { codigo: "IS.1.1", enunciado: "Entorno", valor: "NC", responsable: "Ana" },
      { codigo: "IS.1.2", enunciado: "Revisión", valor: "P", responsable: "Álvaro" },
      { codigo: "IS.1.3", enunciado: "Entrega", valor: "C", responsable: "Zoe" },
    ] },
  ],
  // Primero las no conformes, como las entrega la API.
  brechas: [
    { item: "GP.1.1", valor: "NC", accion_mejora: "" },
    { item: "GP.2.2", valor: "NC", accion_mejora: "" },
    { item: "IS.1.1", valor: "NC", accion_mejora: "" },
    { item: "GP.1.2", valor: "P", accion_mejora: "" },
    { item: "GP.2.1", valor: "P", accion_mejora: "" },
    { item: "IS.1.2", valor: "P", accion_mejora: "" },
  ],
};
const codigosDe = (brechas) => brechas.map((b) => b.item);

test("CP-M5-17: las opciones del filtro solo ofrecen procesos y responsables con brechas, con su cantidad", () => {
  const opciones = opcionesDeFiltroBrechas(brechasConDetalle(resumenFiltro));
  // Los apartados siguen el orden de la norma; el responsable «Zoe» solo tiene un ítem en C y no aparece.
  assert.deepEqual(opciones.apartados.map(({ valor, cantidad }) => [valor, cantidad]), [["GP.1", 2], ["GP.2", 2], ["IS.1", 2]]);
  assert.equal(opciones.apartados[0].texto, "GP.1 · Planificación");
  // Orden alfabético en español («Álvaro» antes que «Ana») y «Sin responsable» al final; los espacios no cuentan como nombre.
  assert.deepEqual(
    opciones.responsables.map(({ texto, cantidad }) => [texto, cantidad]),
    [["Álvaro", 1], ["Ana", 2], ["Luis", 1], ["Sin responsable", 2]],
  );
  assert.equal(opciones.responsables.at(-1).valor, SIN_RESPONSABLE);
});

test("CP-M5-17: filtrar por proceso deja solo las brechas de ese apartado y conserva el orden de la API", () => {
  const brechas = brechasConDetalle(resumenFiltro);
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { apartado: "GP.2" })), ["GP.2.2", "GP.2.1"]);
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { apartado: "IS.1" })), ["IS.1.1", "IS.1.2"]);
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { apartado: "GP.9" })), []);
});

test("CP-M5-17: filtrar por responsable, incluida la opción «Sin responsable»", () => {
  const brechas = brechasConDetalle(resumenFiltro);
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { responsable: "Ana" })), ["GP.1.1", "IS.1.1"]);
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { responsable: "Luis" })), ["GP.1.2"]);
  // «Zoe» tiene un ítem en C: no es brecha, así que no hay nada que mostrar para ese nombre.
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { responsable: "Zoe" })), []);
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { responsable: SIN_RESPONSABLE })), ["GP.2.2", "GP.2.1"]);
});

test("CP-M5-17: los dos filtros se combinan y «Todos» no excluye nada", () => {
  const brechas = brechasConDetalle(resumenFiltro);
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { apartado: "GP.1", responsable: "Ana" })), ["GP.1.1"]);
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { apartado: "GP.2", responsable: "Ana" })), []); // sin coincidencias
  assert.deepEqual(codigosDe(filtrarBrechas(brechas, { apartado: "", responsable: "" })), codigosDe(brechas));
  assert.deepEqual(codigosDe(filtrarBrechas(brechas)), codigosDe(brechas));
  assert.equal(brechas.length, 6); // el filtro no modifica la lista original
});

test("CP-M5-13: el aviso cuenta solo los ítems en Cumple sin ninguna evidencia", () => {
  const resumenEvidencias = {
    apartados: [
      { codigo: "A1", nombre: "Planificación", items: [
        { codigo: "A1.1", enunciado: "Plan", valor: "C", responsable: "Ana", evidencias: 0 }, // sin evidencia: avisa
        { codigo: "A1.2", enunciado: "Riesgos", valor: "C", responsable: "", evidencias: 2 }, // con evidencia
        { codigo: "A1.3", enunciado: "Cronograma", valor: "P", responsable: "Luis", evidencias: 0 }, // brecha, no es C
      ] },
      { codigo: "A2", nombre: "Cierre", items: [
        { codigo: "A2.1", enunciado: "Acta", valor: "NC", evidencias: 0 },
        { codigo: "A2.2", enunciado: "Entrega", valor: "NA", evidencias: 0 },
        { codigo: "A2.3", enunciado: "Revisión", valor: null, evidencias: 0 }, // sin responder
        { codigo: "A2.4", enunciado: "Informe", valor: "C", evidencias: 0 }, // sin responsable registrado
      ] },
    ],
  };
  const avisos = cumpleSinEvidencia(resumenEvidencias);
  assert.deepEqual(avisos.map((a) => a.item), ["A1.1", "A2.4"]);
  assert.equal(avisos[0].apartado, "A1 · Planificación");
  assert.equal(avisos[0].responsable, "Ana");
  assert.equal(avisos[1].responsable, ""); // sin responsable: no rompe
});

test("CP-M5-13: sin ítems en Cumple sin evidencia no hay aviso, y un ítem sin el dato `evidencias` cuenta como sin evidencia", () => {
  assert.deepEqual(cumpleSinEvidencia(resumen), []); // su único ítem en C (A1.2) tiene 1 evidencia
  const sinDato = { apartados: [{ codigo: "A1", nombre: "X", items: [{ codigo: "A1.1", enunciado: "Y", valor: "C" }] }] };
  assert.deepEqual(cumpleSinEvidencia(sinDato).map((a) => a.item), ["A1.1"]);
  assert.deepEqual(cumpleSinEvidencia({ apartados: [] }), []);
});

test("CP-M5-17: un filtro cuya opción desaparece tras «Actualizar» no se reactiva cuando la brecha vuelve", () => {
  // Secuencia de la revisión del #54: se filtra por «Sin responsable»; otra sesión pasa esos ítems a C; se pulsa «Actualizar»;
  // se restauran a NC y se pulsa «Actualizar» otra vez. Cada paso guarda lo que devuelve filtrosVigentes, como hace la pantalla.
  const conSinResponsable = brechasConDetalle(resumenFiltro);
  const sinBrechasSinResponsable = brechasConDetalle({ ...resumenFiltro, brechas: resumenFiltro.brechas.filter((b) => !["GP.2.1", "GP.2.2"].includes(b.item)) });
  const opcionesDe = (brechas) => opcionesDeFiltroBrechas(brechas);

  let elegido = { apartado: "GP.2", responsable: SIN_RESPONSABLE };
  elegido = filtrosVigentes(opcionesDe(conSinResponsable), elegido);
  assert.deepEqual(elegido, { apartado: "GP.2", responsable: SIN_RESPONSABLE }); // las opciones siguen: se conserva la selección

  elegido = filtrosVigentes(opcionesDe(sinBrechasSinResponsable), elegido);
  assert.deepEqual(elegido, { apartado: "", responsable: "" }); // desaparecieron: vuelve a «Todos»

  elegido = filtrosVigentes(opcionesDe(conSinResponsable), elegido);
  assert.deepEqual(elegido, { apartado: "", responsable: "" }); // reaparecieron, pero nadie las eligió otra vez
  assert.equal(filtrarBrechas(conSinResponsable, elegido).length, conSinResponsable.length);
});

test("CP-M5-17: filtrosVigentes limpia solo el filtro que ya no existe y acepta los valores vacíos", () => {
  const opciones = opcionesDeFiltroBrechas(brechasConDetalle(resumenFiltro));
  assert.deepEqual(filtrosVigentes(opciones, { apartado: "GP.1", responsable: "Zoe" }), { apartado: "GP.1", responsable: "" });
  assert.deepEqual(filtrosVigentes(opciones, { apartado: "GP.9", responsable: "Ana" }), { apartado: "", responsable: "Ana" });
  assert.deepEqual(filtrosVigentes(opciones, {}), { apartado: "", responsable: "" });
  assert.deepEqual(filtrosVigentes(opciones), { apartado: "", responsable: "" });
  assert.deepEqual(filtrosVigentes({ apartados: [], responsables: [] }, { apartado: "GP.1", responsable: "Ana" }), { apartado: "", responsable: "" });
});

test("CP-M5-17: una brecha de un ítem desconocido sin apartado ni responsable se filtra sin romper", () => {
  const brechas = brechasConDetalle({ ...resumenFiltro, brechas: [...resumenFiltro.brechas, { item: "X.9", valor: "NC", accion_mejora: "" }] });
  const opciones = opcionesDeFiltroBrechas(brechas);
  assert.equal(opciones.apartados.length, 3); // sin apartado conocido no hay opción de proceso
  assert.equal(opciones.responsables.find(({ valor }) => valor === SIN_RESPONSABLE).cantidad, 3);
  assert.equal(filtrarBrechas(brechas, { apartado: "GP.1" }).some((b) => b.item === "X.9"), false);
  assert.equal(filtrarBrechas(brechas).length, 7);
});

test("el gráfico por apartado dibuja «No aplica» con la barra mínima pero lo rotula «—»", () => {
  const [a1, a2] = datosPorApartado(resumen.apartados);
  assert.deepEqual([a1.barra, a1.etiqueta], [50, "50,0 %"]);
  assert.deepEqual([a2.barra, a2.porcentaje, a2.etiqueta], [BARRA_MINIMA, null, "—"]);
});

test("un 0,0 % real también tiene barra mínima, para que su rótulo se vea, y conserva su valor real", () => {
  const [dato] = datosHistorial([{ id: 1, fecha: "2026-12-01", porcentaje: 0, estado: "En inicio" }]);
  assert.equal(dato.barra, BARRA_MINIMA);
  assert.equal(dato.porcentaje, 0);
  assert.equal(dato.etiqueta, "0,0 %");
});

test("CP-M5-06: el gráfico por norma usa el código del índice de la biblioteca", () => {
  const filas = [
    { id: 10, norma_id: 7, porcentaje: 100, estado: "Conforme" },
    { id: 11, norma_id: 8, porcentaje: null, estado: "No aplica" },
    { id: 12, norma_id: 99, porcentaje: 40, estado: "En progreso" },
  ];
  const indice = [
    { id: 7, codigo: "29110-5-4", titulo_resumido: "Gestión" },
    { id: 8, codigo: "29110-3-1", titulo_resumido: "Evaluación" },
  ];
  const datos = datosPorNorma(filas, indice);
  assert.deepEqual(datos.map((d) => d.codigo), ["29110-5-4", "29110-3-1", "norma 99"]);
  assert.equal(datos[0].nombre, "29110-5-4 · Gestión");
  assert.deepEqual([datos[1].barra, datos[1].etiqueta], [BARRA_MINIMA, "—"]);
});

test("CP-M5-09: el historial se dibuja de la evaluación más antigua a la más reciente", () => {
  const api = [ // la API lo entrega de la más reciente a la más antigua
    { id: 3, fecha: "2026-12-05", porcentaje: 50, estado: "En progreso" },
    { id: 2, fecha: "2026-12-03", porcentaje: 25, estado: "En inicio" },
    { id: 1, fecha: "2026-12-01", porcentaje: null, estado: "No aplica" },
  ];
  const datos = datosHistorial(api);
  assert.deepEqual(datos.map((d) => d.evaluacionId), [1, 2, 3]);
  assert.deepEqual(datos.map((d) => d.fecha), ["01/12/2026", "03/12/2026", "05/12/2026"]);
  assert.deepEqual(api.map((e) => e.id), [3, 2, 1]); // no se altera el original
});

test("CP-EVAL-13: marcar un ítem cambia solo ese ítem y no modifica el resumen original", () => {
  const nuevo = conItemActualizado(resumen, 3, { valor: "C" });
  assert.equal(nuevo.apartados[1].items[0].valor, "C");
  assert.equal(nuevo.apartados[0].items[0].valor, "P");
  assert.equal(resumen.apartados[1].items[0].valor, "NC");
});

test("si solo existe una organización se elige sola; con varias hay que elegir", () => {
  const una = [{ id: 7, nombre: "SoftAndes S.A.S." }];
  const dos = [...una, { id: 8, nombre: "Otra S.A." }];
  assert.equal(organizacionActiva(una, null).id, 7);
  assert.equal(organizacionActiva(dos, null), undefined);
  assert.equal(organizacionActiva(dos, 8).id, 8);
  assert.equal(organizacionActiva(dos, 99), undefined); // un id que ya no existe no elige otra
  assert.equal(organizacionActiva([], null), undefined);
  assert.equal(organizacionActiva(undefined, null), undefined);
});
