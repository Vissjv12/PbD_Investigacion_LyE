import visionGeneral from "./datos/_ejemplo-29110-1-1.json" with { type: "json" };
import especificacionPerfiles from "./datos/_ejemplo-29110-4-1.json" with { type: "json" };

const familias = [
  {
    id: 1,
    nombre: "ISO/IEC 29110",
    descripcion: "Perfiles de ciclo de vida para entidades muy pequeñas.",
    normas: [
      { id: 1, ficha: visionGeneral },
      { id: 2, ficha: especificacionPerfiles },
    ],
  },
  { id: 2, nombre: "ISO/IEC 25010", descripcion: "Familia de ejemplo sin fichas.", normas: [] },
];

class ErrorBiblioteca extends Error {
  constructor(status, detail) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

function buscarFamilia(familiaId) {
  if (!Number.isInteger(familiaId) || familiaId < 1) {
    throw new ErrorBiblioteca(422, "El identificador de familia debe ser un entero positivo.");
  }
  const familia = familias.find(({ id }) => id === familiaId);
  if (!familia) {
    throw new ErrorBiblioteca(404, "La familia no existe.");
  }
  return familia;
}

export async function listarFamilias() {
  return familias.map(({ id, nombre, descripcion }) => ({ id, nombre, descripcion }));
}

export async function listarNormas(familiaId) {
  const { normas } = buscarFamilia(familiaId);
  return normas.map(({ id, ficha }) => {
    const { codigo, codigo_oficial, titulo, titulo_resumido, grupo, edicion } = ficha;
    return { id, codigo, codigo_oficial, titulo, titulo_resumido, grupo, edicion };
  });
}

export async function obtenerNorma(familiaId, codigo) {
  if (typeof codigo !== "string" || codigo.length === 0) {
    throw new ErrorBiblioteca(422, "El código de la norma es obligatorio.");
  }
  const { normas } = buscarFamilia(familiaId);
  const norma = normas.find(({ ficha }) => ficha.codigo === codigo);
  if (!norma) {
    throw new ErrorBiblioteca(404, "La norma no existe en esta familia.");
  }
  return structuredClone(norma.ficha);
}
