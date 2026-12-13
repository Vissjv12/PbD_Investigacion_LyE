# Backend (FastAPI): capas de lógica de negocio y datos

Implementa el contrato [`docs/api/openapi.yaml`](../docs/api/openapi.yaml) con el diseño de
[E07a](../docs/diseno/arquitectura.md) y [E07b](../docs/diseno/modelo-er.md).

## Estructura

| Carpeta o archivo | Contenido | Dueño |
| --- | --- | --- |
| `app/main.py` | Aplicación, CORS, errores normalizados y arranque (tablas, contenido, administrador inicial) | Base común |
| `app/config.py`, `app/db.py`, `app/dependencias.py` | Variables de entorno, conexión SQLite y sesión por petición | Base común |
| `app/models/` | Entidades del E07b, con versiones de normas | Ricardo |
| `app/repositories/contenido.py` | Consultas de familias y normas | Ricardo |
| `app/auth/seguridad.py`, `app/api/auth.py` | bcrypt, JWT y permisos por rol | Ricardo |
| `app/api/biblioteca.py` | M1–M3: familias, índice y ficha | Julio |
| `app/api/admin.py`, `app/services/importacion.py` | M7: crear familia e importar fichas JSON/YAML | Ricardo |
| `app/services/cumplimiento.py` | Motor de cálculo (ADR 0002) | Andrés |
| `app/services/resumen.py` | Resumen de evaluación compartido por M5 y M6 | Andrés / Jordy |
| `app/api/organizaciones.py`, `app/api/evaluaciones.py`, `app/services/evaluaciones.py` | M4–M5: organizaciones, evaluaciones, respuestas, evidencias (enlaces y archivos de hasta 10 MiB), historial y resumen de evaluación y de organización | Andrés |
| `app/services/reportes.py`, `app/api/reportes.py` | M6: PDF de la evaluación | Jordy |

## Instalación y ejecución

Desde esta carpeta, con Python 3.11 o posterior:

```powershell
python -m venv .venv
.venv\Scripts\activate            # en Linux o macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

- API en `http://localhost:8000`; documentación interactiva en `http://localhost:8000/docs`.
- Al iniciar se crean las tablas en `backend/datos/iso-guia.db` y se cargan las fichas de
  `contenido/normas/`. Una ficha con errores se informa en `GET /salud` y no impide cargar las demás.
  Reiniciar no duplica contenido: solo se publica una versión nueva si la ficha cambió.
- Si no hay usuarios, se crea el administrador inicial con `ADMIN_CORREO` y `ADMIN_PASSWORD`
  (por defecto `admin@example.com` / `cambiar-esta-clave`; cámbielos fuera de desarrollo).

## Variables de entorno

| Variable | Valor por defecto | Uso |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///backend/datos/iso-guia.db` | Base de datos |
| `JWT_SECRET` | Aleatorio en cada arranque | Firma de los tokens. Defínalo para que las sesiones sobrevivan a un reinicio |
| `TOKEN_EXPIRE_MINUTES` | `480` | Duración de la sesión |
| `EVIDENCE_DIR` | `backend/datos/evidencias` | Archivos de evidencias (privados, fuera de Git) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Orígenes del frontend, separados por coma |
| `CONTENIDO_DIR` | `contenido/normas` | Fichas JSON que se cargan al iniciar |
| `CARGAR_CONTENIDO` | `1` | `0` para no cargar las fichas al iniciar |
| `ADMIN_CORREO`, `ADMIN_PASSWORD` | ver arriba | Administrador inicial |

## Pruebas

```powershell
python -m pytest
```

Cada prueba crea su propia base temporal. Los casos están en
[`docs/pruebas/casos.md`](../docs/pruebas/casos.md): CP-CALC (cálculo), CP-EVAL y CP-M5 (M4 y M5),
CP-M6 (reporte) y CP-BASE (backend base).

## Cómo agregar un módulo

1. Cree `app/api/<modulo>.py` con un `APIRouter` y regístrelo en `crear_app` (`app/main.py`).
2. Use `Depends(obtener_db)` para la sesión y `Depends(requerir_rol(...))` para los permisos
   (matriz de E07a §4: escribir exige `evaluador` o `admin`; leer resumen y reporte, cualquier sesión).
3. Lance `HTTPException(código, "texto")`: el backend devuelve siempre `{"detail": "texto"}`.
4. Agregue sus pruebas en `tests/`, usando las fixtures de `tests/conftest.py` (`cliente`, `db`,
   `cabecera_admin`, `crear_usuario`, `evaluacion_de_ejemplo`).

## M6: reportes PDF

`app.services.reportes.generar_reporte_pdf` recibe el resumen que entrega `app.services.resumen` (el mismo que
verá M5) y devuelve los bytes del PDF; no recalcula el porcentaje ni el estado. La ruta
`GET /evaluaciones/{id}/reporte` lo entrega con el nombre `reporte-<codigo-norma>-<AAAA-MM-DD>.pdf` (ADR 0003).
Un porcentaje nulo se muestra «—» y el estado «No aplica» (decisión del CL, ADR 0002 §6).


## M7: cuentas y pantalla de administración

`app/api/usuarios.py` expone GET/POST `/admin/usuarios` y PUT/DELETE `/admin/usuarios/{usuario_id}`.
Solo admin; DELETE deshabilita la cuenta y conserva su identidad. El rol/habilitación se comprueban desde
la BD en cada petición, incluso con tokens emitidos antes del cambio. No se puede retirar acceso propio.
La contraseña de alta es obligatoria; en edición se omite para conservarla (8 caracteres mínimo,
72 bytes UTF-8 máximo). Las respuestas no exponen contraseña ni hash.

Frontend: configurar VITE_API_URL=http://localhost:8000, usar el login real y abrir Administración.
La sesión permanece en memoria; cerrar sesión o recargar requiere ingresar de nuevo. El modo mock es
consultor y no simula administración. Crear familia e importar JSON/YAML usan las rutas de la base común.


## M7: cambios y carga semilla (2026-12-07)

La edición de familias publica versiones del contenido al renombrar; eliminar familia/norma/apartado/ítem
se rechaza con 409 si hay evaluaciones. Retirar ítems/apartados publica una versión y valida el mínimo
de cinco ítems. CargaSemilla registra huellas de los JSON de arranque: si no cambiaron, no revierte
ediciones ni repone borrados de Administración. Respalde la BD existente antes de actualizar.
Para ejecución con frontend en el mismo origen consulte docs/entrega/despliegue.md.
