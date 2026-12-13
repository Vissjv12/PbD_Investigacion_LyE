# Simulación de lectura de la biblioteca

Propuesta de Julio para revisar en Fase 0. Los JSON de `datos/` usan el
[esquema compartido](../../../contenido/schema/norma.schema.json). Son ejemplos
de desarrollo con comprobaciones académicas. El contenido final se carga en
[`contenido/normas/`](../../../contenido/normas/README.md).

| Ruta prevista | Función asíncrona | Respuesta simulada |
| --- | --- | --- |
| `GET /familias` | `listarFamilias()` | Lista con `id` numérico, `nombre` y `descripcion`. |
| `GET /familias/{id}/normas` | `listarNormas(familiaId)` | Lista con ID interno de la norma, código, código oficial, título, título resumido, grupo y edición. Devuelve `[]` si la familia existe y está vacía, o un error 404 si no existe. |
| `GET /familias/{id}/normas/{codigo}` | `obtenerNorma(familiaId, codigo)` | Ficha completa con apartados e ítems. Error 404 si la familia no existe o el código no pertenece a ella. |

Desde la raíz del repositorio, con Node.js 22 o posterior:

```sh
node --test frontend/src/mocks/biblioteca.test.mjs
```

El mock sigue el [contrato del PR #35](https://github.com/Vissjv12/ISO-GUIA29110-Grupo_5/pull/35).
Las promesas se rechazan con un error que expone `status` y `detail`. Un
identificador de familia inválido se representa con 422. La familia de ejemplo
ISO/IEC 25010 permite probar la diferencia entre un índice vacío y un 404.
Andrés y Julio deben acordar el paso a M4 para verificar RNF-01.
