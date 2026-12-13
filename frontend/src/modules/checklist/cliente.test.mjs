import test from "node:test";
import assert from "node:assert/strict";
import { crearCliente } from "./cliente.mjs";

function cliente() {
  const llamadas = [];
  const solicitar = async (ruta, opciones) => {
    llamadas.push({ ruta, ...opciones });
    return { ok: true };
  };
  return { api: crearCliente(solicitar, { access_token: "token-de-prueba" }), llamadas };
}

test("toda petición lleva el token de la sesión", async () => {
  const { api, llamadas } = cliente();
  await api.listarOrganizaciones();
  await api.resumenEvaluacion(4);
  assert.ok(llamadas.every((llamada) => llamada.headers.Authorization === "Bearer token-de-prueba"));
});

test("CP-EVAL-01: registrar una organización envía los tres campos del contrato", async () => {
  const { api, llamadas } = cliente();
  await api.crearOrganizacion({ nombre: "SoftAndes S.A.S.", numero_personas: 4, perfil_objetivo: "Básico" });
  assert.equal(llamadas[0].ruta, "/organizaciones");
  assert.equal(llamadas[0].method, "POST");
  assert.deepEqual(JSON.parse(llamadas[0].body), { nombre: "SoftAndes S.A.S.", numero_personas: 4, perfil_objetivo: "Básico" });
});

test("CP-EVAL-03: la evaluación se crea con la organización y la norma, nada más", async () => {
  const { api, llamadas } = cliente();
  await api.crearEvaluacion(2, 9);
  assert.deepEqual(JSON.parse(llamadas[0].body), { organizacion_id: 2, norma_id: 9 });
});

test("CP-EVAL-04: responder usa PUT por ítem y null deja el ítem sin responder", async () => {
  const { api, llamadas } = cliente();
  await api.responder(5, 31, "NC", { responsable: "Ana" });
  await api.responder(5, 31, null);
  assert.equal(llamadas[0].ruta, "/evaluaciones/5/respuestas/31");
  assert.equal(llamadas[0].method, "PUT");
  assert.deepEqual(JSON.parse(llamadas[0].body), { valor: "NC", responsable: "Ana" });
  assert.deepEqual(JSON.parse(llamadas[1].body), { valor: null }); // los demás campos no se envían: se conservan
});

test("CP-M5-09: el historial filtra por organización y norma y omite los filtros vacíos", async () => {
  const { api, llamadas } = cliente();
  await api.listarEvaluaciones({ organizacionId: 3, normaId: 8 });
  await api.listarEvaluaciones({ organizacionId: 3 });
  await api.listarEvaluaciones();
  assert.deepEqual(llamadas.map((l) => l.ruta), [
    "/evaluaciones?organizacion_id=3&norma_id=8",
    "/evaluaciones?organizacion_id=3",
    "/evaluaciones",
  ]);
});

test("CP-M5-15: el resumen de la organización admite la familia como filtro", async () => {
  const { api, llamadas } = cliente();
  await api.resumenOrganizacion(3, 1);
  await api.resumenOrganizacion(3);
  assert.deepEqual(llamadas.map((l) => l.ruta), ["/organizaciones/3/resumen?familia_id=1", "/organizaciones/3/resumen"]);
});

test("CP-EVAL-08: el enlace de evidencia se envía como JSON con tipo enlace", async () => {
  const { api, llamadas } = cliente();
  await api.agregarEnlace(12, "https://ejemplo.org/acta", "Acta de arranque");
  assert.equal(llamadas[0].ruta, "/respuestas/12/evidencias");
  assert.deepEqual(JSON.parse(llamadas[0].body), { tipo: "enlace", ruta: "https://ejemplo.org/acta", descripcion: "Acta de arranque" });
  assert.equal(llamadas[0].headers["Content-Type"], "application/json");
});

test("CP-EVAL-16: el archivo se envía como formulario, sin forzar el Content-Type", async () => {
  const { api, llamadas } = cliente();
  const archivo = new Blob(["hola"], { type: "text/plain" });
  await api.adjuntarArchivo(12, archivo, "Captura");
  const [llamada] = llamadas;
  assert.equal(llamada.ruta, "/respuestas/12/archivos");
  assert.ok(llamada.body instanceof FormData);
  assert.equal(llamada.body.get("descripcion"), "Captura");
  assert.ok(llamada.body.get("archivo") instanceof Blob);
  // El navegador agrega solo el límite (boundary) del multipart: si se fijara a mano, el servidor no podría leerlo.
  assert.equal(llamada.headers["Content-Type"], undefined);
  assert.equal(llamada.headers.Authorization, "Bearer token-de-prueba");
});
