import assert from "node:assert/strict";
import test from "node:test";
import { listarFamilias, listarNormas, obtenerNorma } from "./biblioteca.mjs";

test("el índice incluye el identificador interno y permite abrir la ficha por familia y código", async () => {
  const [familia] = await listarFamilias();
  assert.deepEqual(Object.keys(familia).sort(), ["descripcion", "id", "nombre"]);
  const normas = await listarNormas(familia.id);
  assert.equal(normas.length, 2);
  assert.equal(new Set(normas.map(({ id }) => id)).size, normas.length);
  for (const { id, ...resumen } of normas) {
    assert.ok(Number.isInteger(id) && id > 0);
    const ficha = await obtenerNorma(familia.id, resumen.codigo);
    const { codigo, codigo_oficial, titulo, titulo_resumido, grupo, edicion } = ficha;
    assert.deepEqual(resumen, { codigo, codigo_oficial, titulo, titulo_resumido, grupo, edicion });
    assert.equal(ficha.familia, familia.nombre);
  }
});

test("una familia existente sin normas devuelve un índice vacío", async () => {
  assert.deepEqual(await listarNormas(2), []);
});

test("una familia inexistente devuelve 404 en el índice y el detalle", async () => {
  const noExiste = { status: 404, detail: "La familia no existe." };
  await assert.rejects(listarNormas(999), noExiste);
  await assert.rejects(obtenerNorma(999, "29110-1-1"), noExiste);
});

test("un código inexistente o de otra familia devuelve 404", async () => {
  const noExiste = { status: 404, detail: "La norma no existe en esta familia." };
  await assert.rejects(obtenerNorma(1, "29110-9-9"), noExiste);
  await assert.rejects(obtenerNorma(2, "29110-1-1"), noExiste);
});

test("los parámetros inválidos devuelven 422", async () => {
  await assert.rejects(listarNormas(0), { status: 422 });
  await assert.rejects(obtenerNorma(1.5, "29110-1-1"), { status: 422 });
  await assert.rejects(obtenerNorma(1, ""), { status: 422 });
});
