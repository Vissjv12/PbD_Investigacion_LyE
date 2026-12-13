# Frontend (React + Vite) — capa de presentación

## Ejecutar

Con Node.js 22.12 o posterior, desde esta carpeta:

```sh
npm ci
npm run dev
```

Sin `VITE_API_URL`, la app abre en modo demostración. Inicia sesión con
`demo@example.com` y `iso-demo`. El catálogo simula dos normas ISO/IEC 29110
y una segunda familia vacía. La sesión dura mientras la app permanece abierta.

Para usar el backend, define `VITE_API_URL` en `.env.local` con la URL base
(por ejemplo, `http://127.0.0.1:8000`), reinicia Vite y usa las credenciales
del backend. La API debe permitir el origen del frontend si se sirve aparte.
El cliente usa el contrato del [PR #35](https://github.com/Vissjv12/ISO-GUIA29110-Grupo_5/pull/35)
para `POST /auth/login` y las tres consultas de biblioteca.

**Evaluaciones y Tablero (M4 y M5)** necesitan el backend: en modo demostración muestran un aviso. Con `VITE_API_URL`
definida, el cliente (`src/modules/checklist/cliente.mjs`) usa el token de la sesión en cada petición y sigue el
contrato del [PR #35](https://github.com/Vissjv12/ISO-GUIA29110-Grupo_5/pull/35). La sesión vive en la memoria de la
página: al recargar hay que volver a iniciar sesión. Los gráficos usan Recharts (ADR 0001).

`npm test` ejecuta las pruebas de Node: el mock de la biblioteca, la lógica pura y el cliente de M4 y M5, y la descarga del reporte (M6). Las
pantallas se comprueban a mano (ver `docs/pruebas/resultados/2026-12-06-m4-m5-pantallas.md`). `npm run build` genera la compilación
de producción en `dist/`. Configura `VITE_API_URL` antes de compilar si la
versión publicada debe conectarse al backend.

| Carpeta | Dueño |
| --- | --- |
| src/modules/biblioteca, src/modules/ficha | Julio |
| src/modules/checklist, src/modules/tablero | Andrés |
| src/modules/reportes | Jordy |
| src/modules/admin | Ricardo |
| src/mocks | Julio y Andrés |

## M6: botón del reporte PDF

`src/modules/reportes/BotonReporte.jsx` descarga el PDF de `GET /evaluaciones/{id}/reporte` con el token de la sesión.
Está en el detalle de la norma del tablero, junto a «Abrir lista de verificación» (`src/modules/tablero/Tablero.jsx`):

```jsx
import { BotonReporte } from "../reportes/BotonReporte.jsx";

<BotonReporte sesion={sesion} evaluacionId={evaluacion.id} />
```

En modo demostración el botón queda deshabilitado, porque el PDF lo genera el backend.
La lógica sin React está en `descarga.mjs` y se prueba en `descarga.test.mjs` (CP-M6-06 y CP-M6-07).

## Administración (M7)

Con VITE_API_URL apuntando a la API real, inicia sesión como admin y abre Administración.
Permite gestionar cuentas, crear familias y publicar fichas JSON/YAML. El modo mock conserva rol consultor.
El token vive en memoria y se elimina al cerrar sesión; recargar requiere ingresar nuevamente.
