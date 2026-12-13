# Contenido de normas

Un archivo JSON por norma que cumpla `../schema/norma.schema.json`. Cada autor edita **solo** sus archivos.

| Archivo | Autor |
| --- | --- |
| 29110-1-1.json | Julio |
| 29110-1-2.json | Julio |
| 29110-2-1.json | Julio |
| 29110-4-1.json | Julio |
| 29110-3-1.json | Jordy |
| 29110-3-2.json | Jordy |
| 29110-5-3.json | Jordy |
| 29110-5-4.json | Jordy |
| 29110-5-1-1.json | Andrés |
| 29110-5-1-2.json | Andrés |
| 29110-5-1-3.json | Ricardo |
| 29110-5-1-4.json | Ricardo |
| 29110-5-6-1.json | Ricardo |
| 29110-5-6-2.json | Ricardo |

Mínimo 5 ítems por norma; 29110-5-1-2 con todas las tareas de GP.1–GP.4 e IS.1–IS.6.

## Cómo se crea cada archivo (esquema v1.0, acuerdo 5 del E00)

1. Copia `docs/fuentes/_plantilla-ficha.md` como `docs/fuentes/29110-X-X.md` y llénala. Ejemplos: `29110-5-4.md`
   (guía: ítems por tareas) y `29110-3-2.md` (certificación: ítems «conoce y prepara»).
2. Genera el JSON: `python scripts/fichas/ficha_md_a_json.py docs/fuentes/29110-X-X.md`
3. Valida todas las normas antes del PR: `python scripts/fichas/ficha_md_a_json.py --validar`
   (requiere `pip install jsonschema`).

El JSON no se edita a mano: si algo cambia, se corrige la ficha `.md` y se vuelve a generar.

- Si la ficha tiene **errores** de validación, el conversor no escribe el JSON y conserva el anterior.
- Los textos `[PENDIENTE: ...]` solo generan un **aviso**: el JSON se escribe igual.
- Si el catálogo de ISO responde 403 a una consulta automática, se registra la fecha del intento y
  `Verificó: [PENDIENTE: captura manual]`. Antes de la entrega se abre el enlace en el navegador, se guarda la
  captura en `docs/fuentes/verificacion/` y se completa el nombre (sección 4.7; tarea T-J08 del E02, D9).
