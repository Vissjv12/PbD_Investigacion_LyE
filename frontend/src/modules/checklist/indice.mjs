import { biblioteca } from "../../api.mjs";

/** Todas las familias y todas sus normas (con su familia), para rotular evaluaciones y elegir la norma a evaluar. */
export async function cargarIndiceNormas() {
  const familias = await biblioteca.listarFamilias();
  const listas = await Promise.all(familias.map((familia) => biblioteca.listarNormas(familia.id)));
  return {
    familias,
    normas: listas.flatMap((lista, posicion) => lista.map((norma) => ({ ...norma, familiaId: familias[posicion].id }))),
  };
}
