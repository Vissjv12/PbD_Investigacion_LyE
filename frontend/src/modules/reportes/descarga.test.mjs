import assert from "node:assert/strict";
import test from "node:test";
import { nombreDesdeCabecera, obtenerReporte } from "./descarga.mjs";

const base = "http://api.local";

function respuestaFalsa(estado, cuerpo, cabeceras = {}) {
  return new Response(cuerpo, { status: estado, headers: cabeceras });
}

test("CP-M6-06: descarga el PDF con el token y el nombre que define el backend", async () => {
  let pedido;
  const fetch = async (url, opciones) => {
    pedido = { url, opciones };
    return respuestaFalsa(200, "%PDF-1.4", {
      "Content-Type": "application/pdf",
      "Content-Disposition": 'attachment; filename="reporte-29110-5-4-2026-12-07.pdf"',
    });
  };
  const { blob, nombre } = await obtenerReporte({ base, token: "abc", evaluacionId: 7, fetch });
  assert.equal(pedido.url, "http://api.local/evaluaciones/7/reporte");
  assert.equal(pedido.opciones.headers.Authorization, "Bearer abc");
  assert.equal(nombre, "reporte-29110-5-4-2026-12-07.pdf");
  assert.equal(await blob.text(), "%PDF-1.4");
});

test("CP-M6-07: un error del backend se muestra con su detail y conserva el código", async () => {
  const fetch = async () => respuestaFalsa(404, JSON.stringify({ detail: "La evaluación no existe." }), {
    "Content-Type": "application/json",
  });
  await assert.rejects(obtenerReporte({ base, token: "abc", evaluacionId: 99, fetch }),
    { status: 404, message: "La evaluación no existe." });
  const sinJson = async () => respuestaFalsa(500, "fallo");
  await assert.rejects(obtenerReporte({ base, token: "abc", evaluacionId: 1, fetch: sinJson }),
    { status: 500, message: "No se pudo generar el reporte." });
});

test("CP-M6-07: sin API, con id inválido o si la respuesta no es PDF, no descarga nada", async () => {
  let llamadas = 0;
  const fetch = async () => { llamadas += 1; return respuestaFalsa(200, "<html>", { "Content-Type": "text/html" }); };
  await assert.rejects(obtenerReporte({ base: "", token: "abc", evaluacionId: 1, fetch }), /VITE_API_URL/);
  await assert.rejects(obtenerReporte({ base, token: "abc", evaluacionId: 0, fetch }), /no es válida/);
  assert.equal(llamadas, 0);
  await assert.rejects(obtenerReporte({ base, token: "abc", evaluacionId: 1, fetch }), /no devolvió un PDF/);
});

test("el nombre del archivo se lee de filename* o filename y nunca incluye rutas", () => {
  assert.equal(nombreDesdeCabecera("attachment; filename*=UTF-8''reporte-%C3%B1.pdf"), "reporte-ñ.pdf");
  assert.equal(nombreDesdeCabecera("attachment; filename=reporte.pdf"), "reporte.pdf");
  assert.equal(nombreDesdeCabecera('attachment; filename="../../x/reporte.pdf"'), "reporte.pdf");
  assert.equal(nombreDesdeCabecera(null), "reporte.pdf");
});

test("M6 PbD: soporta descarga de hoja de cálculo XLSX y matriz CSV", async () => {
  let pedido;
  const fetchXlsx = async (url, opciones) => {
    pedido = { url, opciones };
    return respuestaFalsa(200, "PK\x03\x04", {
      "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "Content-Disposition": 'attachment; filename="reporte-pbd-aapc-base-2026-12-12.xlsx"',
    });
  };
  const r1 = await obtenerReporte({ base, token: "abc", evaluacionId: 3, formato: "xlsx", fetch: fetchXlsx });
  assert.equal(pedido.url, "http://api.local/evaluaciones/3/reporte?formato=xlsx");
  assert.equal(r1.nombre, "reporte-pbd-aapc-base-2026-12-12.xlsx");

  const fetchCsv = async (url) => {
    pedido = { url };
    return respuestaFalsa(200, "Fuente,Criterio\nGDPR,PBD-01", {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": 'attachment; filename="reporte-pbd-aapc-base-2026-12-12.csv"',
    });
  };
  const r2 = await obtenerReporte({ base, token: "abc", evaluacionId: 3, formato: "csv", fetch: fetchCsv });
  assert.equal(pedido.url, "http://api.local/evaluaciones/3/reporte?formato=csv");
  assert.equal(r2.nombre, "reporte-pbd-aapc-base-2026-12-12.csv");
});
